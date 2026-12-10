"""Orchestrateur multi-moteurs."""

from __future__ import annotations

import asyncio
import logging
import re
import time
from collections import Counter
from dataclasses import dataclass

from ..engines.base import Engine, EngineRequest, EngineUnavailable, RawMatch
from ..models import (
    Agreement,
    Category,
    CheckOptions,
    CheckResponse,
    CheckStats,
    Conflict,
    DictionaryEntryIn,
    EngineStatus,
    Kind,
    Severity,
    Source,
    Suggestion,
)
from ..textutil import Utf16Mapper, chunk_text
from .categories import EXPLANATIONS, Classification, classify_grammalecte, classify_languagetool
from .filters import inside, is_technical_token, protected_spans
from .merge import Candidate, ignore_key, merge_candidates, stable_id
from .profiles import Profile, get_profile

LOG = logging.getLogger(__name__)


@dataclass
class Term:
    term: str
    status: str
    replacement: str
    note: str
    dictionary: str


def _norm_apos(s: str) -> str:
    return s.replace("’", "'")


class TermIndex:
    """Index des termes autorisés et déconseillés (dictionnaires d'instance et personnels)."""

    def __init__(self, entries: list[Term]) -> None:
        self.allowed_exact: set[str] = set()
        self.allowed_ci: set[str] = set()
        self.discouraged: list[tuple[re.Pattern[str], Term]] = []
        self.allowed_multi: list[re.Pattern[str]] = []
        for e in entries:
            t = e.term.strip()
            if not t:
                continue
            if e.status == "deconseille":
                pat = re.compile(r"(?<![\w-])" + re.escape(_norm_apos(t)).replace("'", "['’]") + r"(?![\w-])",
                                 re.IGNORECASE)
                self.discouraged.append((pat, e))
            elif " " in t or "/" in t:
                self.allowed_multi.append(re.compile(
                    r"(?<![\w-])" + re.escape(_norm_apos(t)).replace("'", "['’]") + r"(?![\w-])",
                    0 if any(ch.isupper() for ch in t) else re.IGNORECASE))
            else:
                # Un terme comportant des majuscules (sigle, nom propre) n'est accepté que sous cette forme.
                if any(ch.isupper() for ch in t):
                    self.allowed_exact.add(_norm_apos(t))
                else:
                    self.allowed_ci.add(_norm_apos(t).lower())

    def is_allowed(self, word: str) -> bool:
        w = _norm_apos(word)
        return w in self.allowed_exact or w.lower() in self.allowed_ci

    def allowed_spans(self, text: str) -> list[tuple[int, int]]:
        return [(m.start(), m.end()) for p in self.allowed_multi for m in p.finditer(text)]

    def scan(self, text: str) -> list[Candidate]:
        out = []
        for pat, e in self.discouraged:
            for m in pat.finditer(text):
                cls = Classification(Category.TERMINOLOGIE, "Termes déconseillés", Kind.SUGGESTION,
                                     Severity.AVERTISSEMENT)
                msg = f"Terme déconseillé ({e.dictionary})."
                if e.replacement:
                    msg += f" Préférez « {e.replacement} »."
                if e.note:
                    msg += f" {e.note}"
                out.append(Candidate(
                    start=m.start(), end=m.end(), original=m.group(0),
                    replacements=[_match_case(m.group(0), e.replacement)] if e.replacement else [],
                    cls=cls, message=msg,
                    sources=[Source(engine="dictionnaires", rule_id=f"terme:{e.term}", engine_category=e.dictionary,
                                    message=msg)],
                    rule_id="dictionnaires:terme",
                ))
        return out


def _match_case(src: str, repl: str) -> str:
    if src[:1].isupper() and repl[:1].islower():
        return repl[:1].upper() + repl[1:]
    return repl


class Orchestrator:
    def __init__(self, engines: list[Engine], chunk_chars: int = 20000, max_parallel: int = 4) -> None:
        self.engines = {e.name: e for e in engines}
        self.disabled: set[str] = set()
        self.chunk_chars = chunk_chars
        self._sem = asyncio.Semaphore(max_parallel)

    # ------------------------------------------------------------------ moteurs
    def _engine_request(self, text: str, profile: Profile, opts: CheckOptions) -> EngineRequest:
        variant = opts.spelling_variant or profile.spelling_variant
        lt_disabled = list(profile.lt_disabled_rules) + [
            r.split(":", 1)[1] for r in opts.disabled_rules if r.startswith("languagetool:")
        ]
        return EngineRequest(
            text=text,
            spelling_variant=variant,
            picky=profile.picky,
            lt_disabled_rules=lt_disabled,
            lt_enabled_rules=list(profile.lt_enabled_rules),
            lt_disabled_categories=list(profile.lt_disabled_categories),
            gl_options=dict(profile.gl_options),
        )

    async def _run_engine(self, engine: Engine, text: str, base: EngineRequest) -> tuple[list[RawMatch], float]:
        t0 = time.monotonic()
        chunks = chunk_text(text, self.chunk_chars)

        async def one(ch):
            async with self._sem:
                req = EngineRequest(**{**base.__dict__, "text": ch.text})
                res = await engine.check(req)
            for m in res:
                m.start += ch.start
                m.end += ch.start
            return res

        results = await asyncio.gather(*(one(c) for c in chunks))
        return [m for r in results for m in r], time.monotonic() - t0

    # ------------------------------------------------------------ normalisation
    @staticmethod
    def _classify(m: RawMatch) -> Classification:
        if m.engine == "languagetool":
            return classify_languagetool(m.engine_category, m.engine_type, m.rule_id)
        return classify_grammalecte(m.engine_category, m.rule_id)

    def _to_candidate(self, text: str, m: RawMatch) -> Candidate | None:
        if not (0 <= m.start <= m.end <= len(text)):
            return None
        cls = self._classify(m)
        original = text[m.start:m.end]
        repl = [r for r in m.replacements if r != original]
        return Candidate(
            start=m.start, end=m.end, original=original, replacements=repl, cls=cls,
            message=m.message,
            sources=[Source(engine=m.engine, rule_id=m.rule_id, engine_category=m.engine_category,
                            message=m.message, replacements=m.replacements[:5])],
            rule_id=f"{m.engine}:{m.rule_id}",
        )

    def _keep(self, text: str, c: Candidate, profile: Profile, opts: CheckOptions, terms: TermIndex,
              protected: list[tuple[int, int]], ignored_words: set[str], disabled_rules: set[str]) -> bool:
        cat = c.cls.category
        if cat not in profile.categories and cat != Category.TERMINOLOGIE:
            return False
        if cat in opts.disabled_categories:
            return False
        if cat == Category.STYLE and profile.style_subcategories is not None \
                and c.cls.subcategory not in profile.style_subcategories:
            return False
        if c.rule_id in disabled_rules:
            return False
        is_spelling = c.cls.subcategory == "Mot inconnu"
        if cat == Category.ORTHOGRAPHE and inside(protected, c.start, c.end):
            return False
        if is_spelling or cat == Category.ORTHOGRAPHE and c.cls.subcategory == "Majuscules et minuscules":
            word = c.original
            if terms.is_allowed(word) or _norm_apos(word).lower() in ignored_words:
                return False
            if profile.technical_filter and is_technical_token(word):
                return False
        return True

    # ------------------------------------------------------------------- entrée
    async def check(self, text: str, opts: CheckOptions, instance_terms: list[Term] | None = None,
                    location=None) -> CheckResponse:
        t0 = time.monotonic()
        profile = get_profile(opts.profile)
        base = self._engine_request(text, profile, opts)
        wanted = [n for n in self.engines if (opts.engines is None or n in opts.engines)]
        statuses: list[EngineStatus] = []
        tasks = {}
        for name, eng in self.engines.items():
            if name not in wanted:
                continue
            if name in self.disabled:
                statuses.append(EngineStatus(name=name, label=eng.label, status="desactive"))
                continue
            tasks[name] = asyncio.create_task(self._run_engine(eng, text, base))
        raw: list[RawMatch] = []
        for name, task in tasks.items():
            eng = self.engines[name]
            try:
                matches, dur = await task
                raw.extend(matches)
                statuses.append(EngineStatus(name=name, label=eng.label, status="ok",
                                             duration_ms=int(dur * 1000),
                                             version=getattr(eng, "_version", "")))
            except EngineUnavailable as exc:
                LOG.warning("moteur %s indisponible : %s", name, exc)
                statuses.append(EngineStatus(name=name, label=eng.label, status="indisponible",
                                             detail="Le moteur ne répond pas."))
            except Exception:  # pragma: no cover - robustesse
                LOG.exception("erreur du moteur %s", name)
                statuses.append(EngineStatus(name=name, label=eng.label, status="erreur",
                                             detail="Erreur interne du moteur."))

        all_terms = list(instance_terms or []) + [
            Term(e.term, e.status, e.replacement, e.note, "dictionnaire personnel") for e in opts.personal_dictionary
        ]
        terms = TermIndex(all_terms)
        protected = protected_spans(text, profile.technical_filter) + terms.allowed_spans(text)
        ignored_words = {_norm_apos(w).lower() for w in opts.ignored_words}
        disabled_rules = set(opts.disabled_rules)

        cands = [c for m in raw if (c := self._to_candidate(text, m)) is not None]
        if opts.engines is None or "dictionnaires" in opts.engines:
            cands += terms.scan(text)
        if opts.merge_strategy == "optimisee":
            from . import regles
            cands += regles.scan(text)
            if opts.engines is None or "propre" in opts.engines:
                from ..linguistique import moteur
                t_propre = time.monotonic()
                cands += await asyncio.to_thread(moteur.scan, text)
                statuses.append(EngineStatus(name=moteur.ENGINE, label=moteur.LABEL, status="ok",
                                             duration_ms=int((time.monotonic() - t_propre) * 1000),
                                             version=moteur.VERSION))
        cands = [c for c in cands if self._keep(text, c, profile, opts, terms, protected, ignored_words,
                                                    disabled_rules)]
        # Un terme déconseillé par un dictionnaire remplace le signalement « mot inconnu » au même endroit.
        term_spans = [(c.start, c.end) for c in cands if c.cls.category == Category.TERMINOLOGIE]
        if term_spans:
            cands = [c for c in cands if not (c.cls.subcategory == "Mot inconnu" and inside(term_spans, c.start, c.end))]
            # Le glossaire de l'organisation prime sur les règles de style génériques du moteur
            # propre (anglicismes, etc.) pour le même passage : ses propositions ne sont pas diluées.
            cands = [c for c in cands if not (c.engines == {"propre"} and c.cls.category == Category.STYLE
                                              and inside(term_spans, c.start, c.end))]
        if opts.merge_strategy == "brute":
            merged = sorted(cands, key=lambda c: (c.start, c.end))
        else:
            merged = merge_candidates(text, cands)
            if opts.merge_strategy == "optimisee":
                from .policy import apply_policy
                merged = apply_policy(text, merged, active_engines={s.name for s in statuses if s.status == "ok"})

        ignored = set(opts.ignored_keys)
        mapper = Utf16Mapper(text)
        suggestions: list[Suggestion] = []
        ids: list[str] = []
        keep_idx: list[int] = []
        for idx, c in enumerate(merged):
            ik = ignore_key(text, c)
            if ik in ignored:
                continue
            keep_idx.append(idx)
            ids.append(stable_id(c))
        id_of = {idx: ids[k] for k, idx in enumerate(keep_idx)}
        for k, idx in enumerate(keep_idx):
            c = merged[idx]
            conflicts = [Conflict(id=id_of[j], type=t) for j, t in c.conflicts if j in id_of]
            if c.agreement == Agreement.DIVERGENT:
                conflicts.append(Conflict(id=ids[k], type="divergence"))
            suggestions.append(Suggestion(
                id=ids[k],
                ignore_key=ignore_key(text, c),
                category=c.cls.category,
                subcategory=c.cls.subcategory,
                kind=c.cls.kind,
                severity=c.cls.severity,
                original=c.original,
                start=c.start, end=c.end,
                start_utf16=mapper.to_utf16(c.start), end_utf16=mapper.to_utf16(c.end),
                replacements=c.replacements,
                message=c.message,
                explanation=EXPLANATIONS.get(c.cls.subcategory, ""),
                rule_id=c.rule_id,
                sources=c.sources,
                agreement=c.agreement,
                unambiguous=(len(c.replacements) == 1 and not conflicts and c.agreement != Agreement.DIVERGENT),
                conflicts=conflicts,
                location=location,
            ))
        counts = Counter(s.category for s in suggestions)
        return CheckResponse(
            text_length=len(text),
            degraded=any(s.status in {"indisponible", "erreur"} for s in statuses),
            engines=statuses,
            suggestions=suggestions,
            stats=CheckStats(
                by_category=dict(counts),
                errors=sum(1 for s in suggestions if s.kind == Kind.ERREUR),
                suggestions=sum(1 for s in suggestions if s.kind == Kind.SUGGESTION),
            ),
            duration_ms=int((time.monotonic() - t0) * 1000),
        )

    async def health(self) -> dict[str, dict]:
        out = {}
        for name, e in self.engines.items():
            out[name] = await e.health()
            out[name]["enabled"] = name not in self.disabled
        return out


__all__ = ["DictionaryEntryIn", "Orchestrator", "Term", "TermIndex"]
