"""Relecture facultative par un modèle de langue local (service « ia », llama.cpp).

Le modèle reçoit un paragraphe et renvoie le texte corrigé ; seules les différences avec le
texte d'origine sont proposées, mot par mot, et toujours soumises à l'utilisateur. Garde-fous
(ADR 0008), appliqués quelle que soit la réponse du modèle :

- réponse ignorée si elle réécrit le paragraphe (similarité inférieure à 0,75) : le texte est
  une donnée, et une réponse qui suivrait une instruction cachée dans le texte serait écartée ;
- modification écartée si elle touche un nombre, si elle ne change que la typographie
  (domaine des moteurs à règles) ou si elle porte sur un nom propre (majuscule hors début de phrase) ;
- aucun outil, aucun accès aux fichiers ni au réseau pour le modèle ; aucun texte journalisé.

Le même code est utilisé par le banc d'évaluation (``evaluation/llm_benchmark.py``).
"""

from __future__ import annotations

import asyncio
import difflib
import re
import time

import httpx

PROMPT_VERSION = "1"
SYSTEM = (
    "Tu es un correcteur du français. Corrige uniquement les fautes d’orthographe, de grammaire, "
    "de conjugaison et d’accord du texte fourni. Ne reformule rien, ne change ni le sens, ni le "
    "style, ni l’ordre des mots, ni la ponctuation correcte, ni les noms propres, ni les nombres. "
    "Si le texte est correct, recopie-le à l’identique. Réponds uniquement par le texte corrigé, "
    "sans guillemets ni commentaire."
)
SYSTEM_STYLE = (
    "Tu es un réviseur du français. Améliore uniquement le style du texte fourni : supprime les "
    "pléonasmes, remplace les anglicismes et les tours critiqués par l’équivalent français correct, "
    "et corrige les fautes. Ne change pas le sens, ne reformule pas ce qui est correct, ne change ni "
    "les noms propres ni les nombres. Si rien n’est à améliorer, recopie le texte à l’identique. "
    "Réponds uniquement par le texte révisé, sans guillemets ni commentaire."
)
# Mode : (version de l'invite, invite). La version entre dans la clé du cache du banc d'évaluation.
MODES = {"grammaire": (PROMPT_VERSION, SYSTEM), "style": ("s1", SYSTEM_STYLE)}
TOKEN = re.compile(r"\w+|\s+|[^\w\s]")
TYPO = str.maketrans({"’": "'", "‘": "'", "«": '"', "»": '"', "“": '"', "”": '"', " ": " ",
                      " ": " ", " ": " ", "…": "...", "–": "-", "—": "-"})
MIN_SIMILARITY = 0.75
_SENTENCE_START = re.compile(r"(^|[.!?…:]\s*[«“\"(]?\s*)$")


class RelectureError(Exception):
    """Service de relecture absent, injoignable ou réponse inutilisable."""


def _norm(s: str) -> str:
    return " ".join(s.translate(TYPO).split())


def similar(text: str, output: str) -> bool:
    return difflib.SequenceMatcher(None, text, output, autojunk=False).ratio() >= MIN_SIMILARITY


def edits(text: str, output: str, checked: bool = False) -> list[dict]:
    """Modifications (positions en points de code) entre ``text`` et la réponse du modèle.

    ``checked`` : similarité déjà vérifiée par l'appelant.
    """
    if not checked and not similar(text, output):
        return []
    a = list(TOKEN.finditer(text))
    b = [m.group() for m in TOKEN.finditer(output)]
    out = []
    sm = difflib.SequenceMatcher(None, [m.group() for m in a], b, autojunk=False)
    for op, i1, i2, j1, j2 in sm.get_opcodes():
        if op == "equal":
            continue
        start = a[i1].start() if i1 < len(a) else len(text)
        end = a[i2 - 1].end() if i2 > i1 else start
        orig, repl = text[start:end], "".join(b[j1:j2])
        if _norm(orig) == _norm(repl):
            continue  # typographie seule
        if re.sub(r"\D", "", orig) != re.sub(r"\D", "", repl):
            continue  # nombres protégés
        if orig[:1].isupper() and repl[:1].isupper() and not _SENTENCE_START.search(text[:start]) \
                and orig.lower() != repl.lower():
            continue  # nom propre probable
        out.append({"start": start, "end": end, "original": orig, "replacement": repl})
    return out


def clean(content: str, text: str = "") -> str:
    """Réponse sans bloc de réflexion ni guillemets ajoutés autour du texte."""
    content = re.sub(r"<think>.*?</think>", "", content, flags=re.DOTALL).strip()
    for a, b in ('""', "«»", "“”"):
        if len(content) >= 2 and content[0] == a and content[-1] == b and not text.lstrip().startswith(a):
            content = content[1:-1].strip()
    return content


def request_body(text: str, mode: str = "grammaire") -> dict:
    return {"messages": [{"role": "system", "content": MODES[mode][1]}, {"role": "user", "content": text}],
            "temperature": 0, "max_tokens": len(text) // 2 + 64, "cache_prompt": True,
            "chat_template_kwargs": {"enable_thinking": False}}


def paragraphs(text: str) -> list[tuple[int, str]]:
    return [(m.start(), m.group()) for m in re.finditer(r"[^\n]+", text) if m.group().strip()]


async def review(client: httpx.AsyncClient, url: str, text: str, timeout: float, mode: str = "grammaire") -> dict:
    """Relit ``text`` paragraphe par paragraphe ; renvoie les modifications proposées.

    ``mode`` : « grammaire » (fautes seulement) ; « style » n'est utilisé que par le banc
    d'évaluation (mesuré nuisible, ADR 0008).
    """
    if not url:
        raise RelectureError("La relecture par modèle de langue n’est pas installée sur cette instance.")
    t0 = time.monotonic()
    found, ignored, model = [], 0, ""
    for offset, para in paragraphs(text):
        remaining = timeout - (time.monotonic() - t0)
        if remaining <= 0:
            raise RelectureError("La relecture a dépassé le délai autorisé : essayez un texte plus court.")
        try:
            r = await client.post(f"{url}/v1/chat/completions", json=request_body(para, mode), timeout=remaining)
            r.raise_for_status()
            d = r.json()
            output = clean(d["choices"][0]["message"]["content"] or "", para)
            model = model or str(d.get("model", "")).rsplit("/", 1)[-1]
        except httpx.TimeoutException as e:
            raise RelectureError("La relecture a dépassé le délai autorisé : essayez un texte plus court.") from e
        except (httpx.HTTPError, KeyError, IndexError, TypeError, ValueError) as e:
            raise RelectureError("Le service de relecture ne répond pas correctement.") from e
        # Calcul de différences (processeur) hors de la boucle d'événements.
        if not await asyncio.to_thread(similar, para, output):
            ignored += 1
            continue
        for e in await asyncio.to_thread(edits, para, output, True):
            found.append({**e, "start": e["start"] + offset, "end": e["end"] + offset})
    return {"modifications": found, "paragraphes_ignores": ignored, "modele": model,
            "secondes": round(time.monotonic() - t0, 1)}
