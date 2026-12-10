"""Connexion et déconnexion (authentification facultative, voir ``correcteur.auth``)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import RedirectResponse, Response
from pydantic import BaseModel, Field

from ..auth import (
    FLOW_COOKIE,
    FLOW_TTL,
    SESSION_COOKIE,
    AuthError,
    LoginThrottle,
    Oidc,
    compte_id,
    ldap_login,
    session_id_hash,
    session_token,
)
from .deps import AppState, get_state

router = APIRouter(prefix="/api/v1/auth", tags=["authentification"])
_throttle = LoginThrottle()  # par adresse : 10 tentatives par 5 minutes
_throttle_id = LoginThrottle(limit=20)  # par identifiant, quelle que soit l'adresse
_oidc: dict[int, Oidc] = {}


def _cfg(state: AppState, mode: str):
    cfg = state.settings.auth
    if cfg.mode != mode:
        raise HTTPException(404, "Ce mode de connexion n’est pas activé sur cette instance.")
    return cfg


def _set_session(resp: Response, state: AppState, user) -> None:
    import secrets
    import time

    cfg = state.settings.auth
    compte = compte_id(user.sub, cfg)
    if state.db.compte_bloque(compte):
        raise AuthError("Ce compte a été désactivé par l’administrateur de l’instance.")
    sid = secrets.token_urlsafe(24)
    state.db.session_ouvrir(session_id_hash(sid), compte, int(time.time()) + cfg.session_hours * 3600, cfg.mode)
    resp.set_cookie(SESSION_COOKIE, session_token(user, cfg, sid), max_age=cfg.session_hours * 3600, httponly=True,
                    secure=cfg.cookie_secure, samesite="lax", path="/")


def _utilisateur(request: Request, state: AppState):
    user = getattr(request.state, "user", None)
    if not state.settings.auth.enabled:
        raise HTTPException(404, "Fonction disponible seulement avec l’authentification activée.")
    if user is None:
        raise HTTPException(401, "Connexion requise.")
    return user, compte_id(user.sub, state.settings.auth)


@router.get("/session", summary="Utilisateur connecté")
async def session(request: Request, state: AppState = Depends(get_state)) -> dict:  # noqa: B008
    cfg = state.settings.auth
    user = getattr(request.state, "user", None)
    return {"mode": cfg.mode if cfg.enabled else "aucune", "connecte": user is not None or not cfg.enabled,
            "nom": user.name if user else None, "admin": bool(user and user.admin)}


class LdapLogin(BaseModel):
    identifiant: str = Field(min_length=1, max_length=128)
    mot_de_passe: str = Field(min_length=1, max_length=512)


@router.post("/ldap", summary="Connexion par l’annuaire LDAP")
async def login_ldap(body: LdapLogin, request: Request, response: Response,
                     state: AppState = Depends(get_state)) -> dict:  # noqa: B008
    import asyncio

    cfg = _cfg(state, "ldap")
    if not (_throttle.allow(request.client.host if request.client else "?")
            and _throttle_id.allow(body.identifiant.strip().lower())):
        raise HTTPException(429, "Trop de tentatives : réessayez dans quelques minutes.")
    try:
        user = await asyncio.to_thread(ldap_login, body.identifiant, body.mot_de_passe, cfg)
        _set_session(response, state, user)
    except AuthError as exc:
        raise HTTPException(401, str(exc)) from exc
    return {"connecte": True, "nom": user.name, "admin": user.admin}


def _oidc_client(state: AppState) -> Oidc:
    cfg = _cfg(state, "oidc")
    return _oidc.setdefault(id(cfg), Oidc(cfg))


@router.get("/oidc", summary="Connexion par le fournisseur d’identité (redirection)")
async def login_oidc(state: AppState = Depends(get_state)) -> Response:  # noqa: B008
    client = _oidc_client(state)
    try:
        url, flow = await client.start()
    except Exception as exc:
        raise HTTPException(503, "Le fournisseur d’identité n’est pas joignable.") from exc
    resp = RedirectResponse(url, status_code=302)
    resp.set_cookie(FLOW_COOKIE, flow, max_age=FLOW_TTL, httponly=True, secure=state.settings.auth.cookie_secure,
                    samesite="lax", path="/api/v1/auth/")
    return resp


@router.get("/retour", summary="Retour du fournisseur d’identité")
async def oidc_callback(request: Request, state: AppState = Depends(get_state), code: str = "",  # noqa: B008
                        etat: str = "", error: str = "") -> Response:
    client = _oidc_client(state)
    state_param = request.query_params.get("state", etat)
    if error or not code:
        return RedirectResponse("/?connexion=refusee", status_code=302)
    try:
        user = await client.finish(code, state_param, request.cookies.get(FLOW_COOKIE))
    except AuthError:
        return RedirectResponse("/?connexion=refusee", status_code=302)
    except Exception:  # noqa: BLE001
        return RedirectResponse("/?connexion=indisponible", status_code=302)
    resp = RedirectResponse("/", status_code=302)
    resp.delete_cookie(FLOW_COOKIE, path="/api/v1/auth/")
    try:
        _set_session(resp, state, user)
    except AuthError:
        return RedirectResponse("/?connexion=refusee", status_code=302)
    return resp


@router.post("/deconnexion", summary="Se déconnecter")
async def logout(request: Request, response: Response, state: AppState = Depends(get_state)) -> dict:  # noqa: B008
    user = getattr(request.state, "user", None)
    if user is not None and user.sid:
        state.db.session_revoquer(compte_id(user.sub, state.settings.auth), session_id_hash(user.sid))
    response.delete_cookie(SESSION_COOKIE, path="/")
    end = None
    if state.settings.auth.mode == "oidc":
        end = await _oidc_client(state).logout_url()
    return {"connecte": False, "fin_de_session": end}


# --------------------------------------------------------------------------- sessions de l'utilisateur
@router.get("/sessions", summary="Mes sessions ouvertes")
async def mes_sessions(request: Request, state: AppState = Depends(get_state)) -> dict:  # noqa: B008
    user, compte = _utilisateur(request, state)
    courante = session_id_hash(user.sid)
    return {"sessions": [{"id": r["id"][:16], "cree": r["cree"], "vu": r["vu"], "expire": r["expire"],
                          "courante": r["id"] == courante} for r in state.db.sessions_du_compte(compte)]}


@router.delete("/sessions/{sid}", summary="Fermer une de mes sessions")
async def fermer_session(sid: str, request: Request, state: AppState = Depends(get_state)) -> dict:  # noqa: B008
    _, compte = _utilisateur(request, state)
    if not state.db.session_revoquer(compte, sid):
        raise HTTPException(404, "Session inconnue.")
    return {"fermees": 1}


@router.post("/sessions/fermer-autres", summary="Fermer toutes mes autres sessions")
async def fermer_autres(request: Request, state: AppState = Depends(get_state)) -> dict:  # noqa: B008
    user, compte = _utilisateur(request, state)
    return {"fermees": state.db.sessions_revoquer_compte(compte, sauf=session_id_hash(user.sid))}


# --------------------------------------------------------------------------- préférences synchronisées
PREFS_MAX_OCTETS = 512 * 1024


@router.get("/preferences", summary="Mes préférences synchronisées (si la synchronisation est activée)")
async def lire_preferences(request: Request, state: AppState = Depends(get_state)) -> dict:  # noqa: B008
    _, compte = _utilisateur(request, state)
    lu = state.db.preferences_lire(compte)
    return {"synchronise": lu is not None, "donnees": lu[0] if lu else None, "maj": lu[1] if lu else None}


@router.put("/preferences", summary="Enregistrer mes préférences (active la synchronisation)")
async def ecrire_preferences(request: Request, state: AppState = Depends(get_state)) -> dict:  # noqa: B008
    import json

    _, compte = _utilisateur(request, state)
    brut = await request.body()
    if len(brut) > PREFS_MAX_OCTETS:
        raise HTTPException(413, "Préférences trop volumineuses (512 Kio au plus).")
    try:
        donnees = json.loads(brut)
    except ValueError as exc:
        raise HTTPException(400, "Préférences illisibles (JSON attendu).") from exc
    if not isinstance(donnees, dict) or len(donnees) > 64 or not all(isinstance(k, str) for k in donnees):
        raise HTTPException(400, "Préférences invalides : objet JSON de 64 clés au plus attendu.")
    return {"synchronise": True, "maj": state.db.preferences_ecrire(compte, donnees)}


@router.delete("/preferences", summary="Supprimer mes préférences du serveur (désactive la synchronisation)")
async def supprimer_preferences(request: Request, state: AppState = Depends(get_state)) -> dict:  # noqa: B008
    _, compte = _utilisateur(request, state)
    return {"synchronise": False, "supprime": state.db.preferences_supprimer(compte)}
