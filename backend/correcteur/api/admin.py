"""Routes d'administration de l'instance (protégées par jeton)."""

from __future__ import annotations

import platform
import shutil

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from .. import __version__
from .deps import AppState, get_state, require_admin

router = APIRouter(prefix="/api/v1/admin", dependencies=[Depends(require_admin)], tags=["administration"])


class EngineToggle(BaseModel):
    enabled: bool


@router.get("/status", summary="État de l'instance (aucun contenu utilisateur)")
async def status(state: AppState = Depends(get_state)) -> dict:  # noqa: B008
    s = state.settings
    try:
        du = shutil.disk_usage(s.work_dir)
        disk = {"total": du.total, "free": du.free}
    except OSError:
        disk = None
    jobs = state.jobs.stats() if state.jobs is not None else None
    return {
        "version": __version__,
        "python": platform.python_version(),
        "engines": await state.orchestrator.health(),
        "limits": {
            "max_text_chars": s.max_text_chars, "max_upload_mb": s.max_upload_mb,
            "max_concurrent_jobs": s.max_concurrent_jobs, "job_retention_minutes": s.job_retention_minutes,
            "job_timeout_s": s.job_timeout_s,
        },
        "features": {"ocr": s.ocr_active},
        "sandbox": _sandbox_state(s.sandbox_confinement),
        "work_disk": disk,
        "jobs": jobs,
    }


@router.put("/engines/{name}", summary="Activer ou désactiver un moteur")
async def toggle_engine(name: str, body: EngineToggle, state: AppState = Depends(get_state)) -> dict:  # noqa: B008
    orch = state.orchestrator
    if name not in orch.engines:
        raise HTTPException(404, "Moteur inconnu.")
    if body.enabled:
        orch.disabled.discard(name)
    else:
        if len(orch.disabled | {name}) >= len(orch.engines):
            raise HTTPException(400, "Au moins un moteur doit rester actif.")
        orch.disabled.add(name)
    state.db.set_setting("disabled_engines", sorted(orch.disabled))
    return {"name": name, "enabled": body.enabled}


def _sandbox_state(mode: str) -> dict:
    """Confinement du sous-processus documentaire tel qu'il sera appliqué sur ce serveur."""
    from ..documents.confinement import abi_version

    abi = 0 if mode == "desactive" else abi_version()
    return {"mode": mode, "landlock_abi": abi, "files": abi >= 1, "network": abi >= 4, "signals": abi >= 6}


# --------------------------------------------------------------------------- sessions et comptes
class Identifiant(BaseModel):
    identifiant: str


def _compte(state: AppState, identifiant: str) -> str:
    from ..auth import compte_id, identifiant_canonique

    cfg = state.settings.auth
    if not cfg.enabled:
        raise HTTPException(404, "L’authentification n’est pas activée sur cette instance.")
    ident = identifiant_canonique(identifiant, cfg)
    if not ident or len(ident) > 256:
        raise HTTPException(400, "Identifiant invalide.")
    return compte_id(ident, cfg)


@router.get("/sessions", summary="Sessions ouvertes (nombres seulement, aucune identité)")
async def sessions(state: AppState = Depends(get_state)) -> dict:  # noqa: B008
    return {"authentification": state.settings.auth.enabled, **state.db.sessions_statistiques()}


@router.post("/sessions/fermer-toutes", summary="Fermer toutes les sessions (reconnexion de tous les utilisateurs)")
async def fermer_toutes(state: AppState = Depends(get_state)) -> dict:  # noqa: B008
    return {"fermees": state.db.sessions_revoquer_toutes()}


@router.post("/comptes/desactiver", summary="Désactiver un compte (ferme ses sessions, refuse ses connexions)")
async def desactiver(body: Identifiant, state: AppState = Depends(get_state)) -> dict:  # noqa: B008
    state.db.compte_bloquer(_compte(state, body.identifiant))
    return {"desactive": True}


@router.post("/comptes/reactiver", summary="Réactiver un compte désactivé")
async def reactiver(body: Identifiant, state: AppState = Depends(get_state)) -> dict:  # noqa: B008
    return {"reactive": state.db.compte_debloquer(_compte(state, body.identifiant))}
