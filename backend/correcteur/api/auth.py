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
    ldap_login,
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
    cfg = state.settings.auth
    resp.set_cookie(SESSION_COOKIE, session_token(user, cfg), max_age=cfg.session_hours * 3600, httponly=True,
                    secure=cfg.cookie_secure, samesite="lax", path="/")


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
    except AuthError as exc:
        raise HTTPException(401, str(exc)) from exc
    _set_session(response, state, user)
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
    _set_session(resp, state, user)
    return resp


@router.post("/deconnexion", summary="Se déconnecter")
async def logout(response: Response, state: AppState = Depends(get_state)) -> dict:  # noqa: B008
    response.delete_cookie(SESSION_COOKIE, path="/")
    end = None
    if state.settings.auth.mode == "oidc":
        end = await _oidc_client(state).logout_url()
    return {"connecte": False, "fin_de_session": end}
