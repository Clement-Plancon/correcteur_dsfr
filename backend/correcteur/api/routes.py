"""Routes de l'API publique : correction, profils, dictionnaires, outils linguistiques."""

from __future__ import annotations

import csv
import io
import json
import re

from fastapi import APIRouter, Depends, HTTPException, Query, Request, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, Field, ValidationError

from ..engines.base import EngineUnavailable
from ..models import Category, CheckRequest, CheckResponse, DictionaryEntryIn
from ..orchestrator.profiles import PROFILES
from .deps import AppState, get_state, require_admin

router = APIRouter(prefix="/api/v1")


@router.get("/health", tags=["supervision"], summary="Vivacité du service")
async def health() -> dict:
    return {"status": "ok"}


@router.get("/config", tags=["instance"], summary="Configuration publique de l'instance")
async def public_config(state: AppState = Depends(get_state)) -> dict:  # noqa: B008
    s = state.settings
    eng = await state.orchestrator.health()
    from ..documents.convert import describe_legacy
    from ..documents.registry import IMAGE_IDS, supported_formats
    return {
        "instance_name": s.instance_name,
        "theme": s.theme,
        "limits": {"max_text_chars": s.max_text_chars, "max_upload_mb": s.max_upload_mb,
                   "relecture_ia_max_chars": s.ia_max_chars},
        "features": {"documents": True, "ocr": s.ocr_active, "lexique": state.lexique.available,
                     "relecture_ia": bool(s.ia_url),
                     "admin": bool(s.admin_token) or bool(s.auth.enabled and s.auth.admin_group)},
        "auth": {"mode": s.auth.mode if s.auth.enabled else "aucune"},
        "engines": {k: {"ok": v["ok"], "enabled": v["enabled"]} for k, v in eng.items()},
        "categories": [c.value for c in Category],
        "profiles": [p.as_dict() for p in PROFILES.values()],
        "formats": [f for f in supported_formats() if s.ocr_active or f["id"] not in IMAGE_IDS]
        + (describe_legacy() if s.converter_enabled else []),
    }


@router.post("/check", response_model=CheckResponse, tags=["correction"],
             summary="Analyser un texte",
             description="Analyse un texte avec tous les moteurs actifs et renvoie des suggestions normalisées. "
                         "Le texte n'est ni conservé ni journalisé.")
async def check(req: CheckRequest, state: AppState = Depends(get_state)) -> CheckResponse:  # noqa: B008
    if len(req.text) > state.settings.max_text_chars:
        raise HTTPException(413, f"Texte trop long (maximum {state.settings.max_text_chars} caractères).")
    return await state.orchestrator.check(req.text, req.options, state.instance_terms(req.options.profile))


@router.get("/profiles", tags=["correction"])
async def profiles() -> list[dict]:
    return [p.as_dict() for p in PROFILES.values()]


# ----------------------------------------------------------------- dictionnaires
_ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{1,48}$")


class DictionaryIn(BaseModel):
    id: str = Field(pattern=_ID_RE.pattern)
    label: str = Field(min_length=1, max_length=120)
    description: str = Field(default="", max_length=500)
    profiles: list[str] = Field(default_factory=list)


class DictionaryPatch(BaseModel):
    label: str | None = Field(default=None, max_length=120)
    description: str | None = Field(default=None, max_length=500)
    enabled: bool | None = None
    profiles: list[str] | None = None


@router.get("/dictionaries", tags=["dictionnaires"])
async def list_dictionaries(state: AppState = Depends(get_state)) -> list[dict]:  # noqa: B008
    return state.db.list_dictionaries()


@router.get("/dictionaries/{did}/entries", tags=["dictionnaires"])
async def list_entries(did: str, search: str = Query("", max_length=100), limit: int = Query(200, ge=1, le=2000),
                       offset: int = Query(0, ge=0), state: AppState = Depends(get_state)) -> dict:  # noqa: B008
    if not state.db.get_dictionary(did):
        raise HTTPException(404, "Dictionnaire introuvable.")
    items, total = state.db.entries(did, search, limit, offset)
    return {"items": items, "total": total}


@router.get("/dictionaries/{did}/export", tags=["dictionnaires"])
async def export_dictionary(did: str, fmt: str = Query("csv", pattern="^(csv|json|txt)$"),
                            state: AppState = Depends(get_state)) -> Response:  # noqa: B008
    d = state.db.get_dictionary(did)
    if not d:
        raise HTTPException(404, "Dictionnaire introuvable.")
    items, _ = state.db.entries(did, "", 1_000_000, 0)
    if fmt == "json":
        body = json.dumps({**d, "entries": [{k: e[k] for k in ("term", "status", "replacement", "note")}
                                            for e in items]}, ensure_ascii=False, indent=1)
        media = "application/json"
    elif fmt == "txt":
        body = "\n".join(e["term"] for e in items) + "\n"
        media = "text/plain"
    else:
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow(["terme", "statut", "remplacement", "note"])
        for e in items:
            w.writerow([e["term"], e["status"], e["replacement"], e["note"]])
        body = buf.getvalue()
        media = "text/csv"
    return Response(body.encode("utf-8"), media_type=f"{media}; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="{did}.{fmt}"'})


def parse_dictionary_file(raw: bytes, filename: str) -> list[DictionaryEntryIn]:
    """Lit un fichier de dictionnaire (TXT : un terme par ligne ; CSV ; JSON)."""
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise HTTPException(400, "Le fichier doit être encodé en UTF-8.") from exc
    out: list[DictionaryEntryIn] = []
    name = filename.lower()
    try:
        if name.endswith(".json"):
            data = json.loads(text)
            items = data["entries"] if isinstance(data, dict) else data
            for e in items:
                out.append(DictionaryEntryIn(**e) if isinstance(e, dict) else DictionaryEntryIn(term=str(e)))
        elif name.endswith(".csv"):
            rows = list(csv.reader(io.StringIO(text)))
            if rows and rows[0] and rows[0][0].strip().lower() in {"terme", "term", "mot"}:
                rows = rows[1:]
            for r in rows:
                if not r or not r[0].strip():
                    continue
                status = (r[1].strip() if len(r) > 1 and r[1].strip() else "autorise")
                out.append(DictionaryEntryIn(term=r[0].strip(), status=status,
                                             replacement=r[2].strip() if len(r) > 2 else "",
                                             note=r[3].strip() if len(r) > 3 else ""))
        else:
            for line in text.splitlines():
                line = line.strip()
                if line and not line.startswith("#"):
                    out.append(DictionaryEntryIn(term=line))
    except ValidationError as exc:
        # Ni la valeur reçue ni le message complet de validation : ils reprennent le contenu du fichier.
        fields = sorted({str(e["loc"][0]) for e in exc.errors() if e.get("loc")})
        raise HTTPException(400, f"Fichier de dictionnaire invalide : entrée n° {len(out) + 1}, "
                                 f"champ(s) {', '.join(fields) or 'inconnu'} incorrect(s).") from exc
    except (ValueError, KeyError, TypeError) as exc:
        raise HTTPException(400, "Fichier de dictionnaire invalide : structure non reconnue "
                                 "(voir le format attendu dans la documentation).") from exc
    if len(out) > 100_000:
        raise HTTPException(413, "Trop d’entrées (maximum 100 000).")
    return out


@router.post("/dictionaries/parse", tags=["dictionnaires"],
             summary="Lire un fichier de dictionnaire personnel sans le conserver")
async def parse_personal(file: UploadFile) -> list[DictionaryEntryIn]:
    raw = await file.read(5 * 1024 * 1024 + 1)
    if len(raw) > 5 * 1024 * 1024:
        raise HTTPException(413, "Fichier trop volumineux (5 Mo maximum).")
    return parse_dictionary_file(raw, file.filename or "dictionnaire.txt")


admin = APIRouter(prefix="/api/v1/admin", dependencies=[Depends(require_admin)], tags=["administration"])


@admin.post("/dictionaries", status_code=201)
async def create_dictionary(body: DictionaryIn, state: AppState = Depends(get_state)) -> dict:  # noqa: B008
    if state.db.get_dictionary(body.id):
        raise HTTPException(409, "Un dictionnaire porte déjà cet identifiant.")
    state.db.create_dictionary(body.id, body.label, body.description, body.profiles)
    return state.db.get_dictionary(body.id)


@admin.patch("/dictionaries/{did}")
async def patch_dictionary(did: str, body: DictionaryPatch, state: AppState = Depends(get_state)) -> dict:  # noqa: B008
    if not state.db.get_dictionary(did):
        raise HTTPException(404, "Dictionnaire introuvable.")
    state.db.update_dictionary(did, **body.model_dump())
    return state.db.get_dictionary(did)


@admin.delete("/dictionaries/{did}", status_code=204)
async def delete_dictionary(did: str, state: AppState = Depends(get_state)) -> Response:  # noqa: B008
    d = state.db.get_dictionary(did)
    if not d:
        raise HTTPException(404, "Dictionnaire introuvable.")
    if d["builtin"]:
        raise HTTPException(400, "Un dictionnaire fourni avec le logiciel ne peut pas être supprimé ; "
                                 "il peut être désactivé.")
    state.db.delete_dictionary(did)
    return Response(status_code=204)


@admin.post("/dictionaries/{did}/entries")
async def add_entries(did: str, items: list[DictionaryEntryIn], state: AppState = Depends(get_state)) -> dict:  # noqa: B008
    if not state.db.get_dictionary(did):
        raise HTTPException(404, "Dictionnaire introuvable.")
    n = state.db.upsert_entries(did, [i.model_dump() for i in items])
    return {"added": n}


@admin.post("/dictionaries/{did}/import")
async def import_entries(did: str, file: UploadFile, state: AppState = Depends(get_state)) -> dict:  # noqa: B008
    if not state.db.get_dictionary(did):
        raise HTTPException(404, "Dictionnaire introuvable.")
    raw = await file.read(5 * 1024 * 1024 + 1)
    if len(raw) > 5 * 1024 * 1024:
        raise HTTPException(413, "Fichier trop volumineux (5 Mo maximum).")
    items = parse_dictionary_file(raw, file.filename or "import.txt")
    n = state.db.upsert_entries(did, [i.model_dump() for i in items])
    return {"added": n}


@admin.delete("/dictionaries/{did}/entries/{entry_id}", status_code=204)
async def delete_entry(did: str, entry_id: int, state: AppState = Depends(get_state)) -> Response:  # noqa: B008
    state.db.delete_entry(did, entry_id)
    return Response(status_code=204)


# ---------------------------------------------------------- outils linguistiques
tools = APIRouter(prefix="/api/v1/tools", tags=["outils linguistiques"])

_WORD = Query(..., min_length=1, max_length=60)


def _grammalecte(state: AppState):
    eng = state.orchestrator.engines.get("grammalecte")
    if eng is None or "grammalecte" in state.orchestrator.disabled:
        raise HTTPException(503, "Le moteur Grammalecte, nécessaire à cet outil, est désactivé.")
    return eng


async def _call(coro):
    try:
        return await coro
    except EngineUnavailable as exc:
        raise HTTPException(503, "Le moteur Grammalecte ne répond pas.") from exc


@tools.post("/conjugate", summary="Conjuguer un verbe")
async def conjugate(body: dict, state: AppState = Depends(get_state)) -> dict:  # noqa: B008
    verb = str(body.get("verb", "")).strip()[:60]
    if not verb:
        raise HTTPException(400, "Indiquez un verbe à l’infinitif.")
    flags = {k: bool(body.get(k, False)) for k in ("pronominal", "negative", "compound", "interrogative",
                                                   "feminine")}
    res = await _call(_grammalecte(state).conjugate(verb, **flags))
    if not res:
        raise HTTPException(404, "Ce mot n’est pas reconnu comme un verbe à l’infinitif.")
    return res


@tools.post("/synonyms", summary="Synonymes (thésaurus libre)")
async def synonyms(body: dict, state: AppState = Depends(get_state)) -> dict:  # noqa: B008
    word = str(body.get("word", "")).strip()[:60]
    return await _call(_grammalecte(state).synonyms(word))


def _lexique(state: AppState, body: dict) -> tuple[str, object]:
    word = str(body.get("word", "")).strip()[:80]
    if not word:
        raise HTTPException(400, "Indiquez un mot.")
    if not state.lexique.available:
        raise HTTPException(404, "Les définitions et antonymes ne sont pas installés sur cette instance.")
    return word, state.lexique


@tools.post("/definitions", summary="Définitions (Wiktionnaire, CC BY-SA 4.0 ; lexique facultatif)")
async def definitions(body: dict, state: AppState = Depends(get_state)) -> dict:  # noqa: B008
    word, lex = _lexique(state, body)
    res = lex.lookup(word)
    return {**res, "entrees": [{k: e[k] for k in ("mot", "nature", "sens")} for e in res["entrees"] if e["sens"]]}


@tools.post("/antonyms", summary="Antonymes (Wiktionnaire, CC BY-SA 4.0 ; lexique facultatif)")
async def antonyms(body: dict, state: AppState = Depends(get_state)) -> dict:  # noqa: B008
    word, lex = _lexique(state, body)
    res = lex.lookup(word)
    groups = [{"mot": e["mot"], "nature": e["nature"], "antonymes": e["antonymes"]}
              for e in res["entrees"] if e["antonymes"]]
    return {"mot": word, "groupes": groups, "lemmes": res["lemmes"], "source": res["source"]}


@tools.post("/analyze", summary="Informations grammaticales sur un mot")
async def analyze(body: dict, state: AppState = Depends(get_state)) -> dict:  # noqa: B008
    word = str(body.get("word", "")).strip()[:60]
    return await _call(_grammalecte(state).analyze(word))


@tools.post("/suggest", summary="Suggestions orthographiques pour un mot")
async def suggest(body: dict, state: AppState = Depends(get_state)) -> dict:  # noqa: B008
    word = str(body.get("word", "")).strip()[:60]
    variant = str(body.get("variant", "toutes"))
    return await _call(_grammalecte(state).suggest(word, variant))


@router.post("/relecture", tags=["correction"], summary="Relecture par modèle de langue local (facultative)",
             description="Propose des corrections complémentaires calculées par un modèle de langue local "
             "(service « ia »), fautes seulement (orthographe, grammaire, accords). Positions en unités UTF-16. Chaque proposition doit être validée par "
             "l'utilisateur ; voir docs/adr/0008-ia-locale.md pour les garde-fous et la mesure de qualité.")
async def relecture_ia(body: dict, request: Request, state: AppState = Depends(get_state)) -> dict:  # noqa: B008
    import asyncio

    from ..relecture import RelectureError, review
    from ..textutil import Utf16Mapper

    s = state.settings
    text = body.get("text")
    if not isinstance(text, str) or not text.strip():
        raise HTTPException(400, "Indiquez un texte.")
    # Seul le mode « grammaire » est servi : le mode « style » dégrade les textes corrects avec les
    # modèles évalués (ADR 0008) et n'existe que dans le banc d'évaluation.
    mode = body.get("mode", "grammaire")
    if mode != "grammaire":
        raise HTTPException(400, "Mode de relecture non proposé (seul « grammaire » est disponible).")
    if not s.ia_url:
        raise HTTPException(404, "La relecture par modèle de langue n’est pas installée sur cette instance.")
    if len(text) > s.ia_max_chars:
        raise HTTPException(413, f"La relecture est limitée à {s.ia_max_chars} caractères : sélectionnez un "
                                 "passage plus court.")
    if state.relecture_verrou is None:
        state.relecture_verrou = asyncio.Semaphore(1)
    lock = state.relecture_verrou
    if lock.locked():
        raise HTTPException(429, "Une relecture est déjà en cours sur cette instance : réessayez dans un instant.")
    async with lock:
        # La relecture est abandonnée (et le verrou libéré) si le client se déconnecte ou interrompt.
        # (``request.is_disconnected`` ne voit pas la déconnexion derrière le middleware HTTP :
        # le message « http.disconnect » est attendu directement.)
        async def disconnected() -> None:
            while (await request.receive())["type"] != "http.disconnect":
                pass

        task = asyncio.ensure_future(review(state.client, s.ia_url, text, s.ia_timeout_s, mode))
        watch = asyncio.ensure_future(disconnected())
        try:
            await asyncio.wait({task, watch}, return_when=asyncio.FIRST_COMPLETED)
            if not task.done():
                raise HTTPException(499, "Relecture interrompue.")
            res = task.result()
        except RelectureError as e:
            raise HTTPException(503, str(e)) from e
        finally:
            for t in (task, watch):
                if not t.done():
                    t.cancel()
    m = Utf16Mapper(text)
    for e in res["modifications"]:
        e["start"], e["end"] = m.to_utf16(e["start"]), m.to_utf16(e["end"])
    return res

