"""Dépendances partagées des routes (état applicatif, authentification d'administration)."""

from __future__ import annotations

import hmac
from dataclasses import dataclass, field

from fastapi import Depends, HTTPException, Request, status

from ..config import Settings
from ..orchestrator.orchestrator import Orchestrator, Term
from ..storage.db import Database


@dataclass
class AppState:
    settings: Settings
    db: Database
    orchestrator: Orchestrator
    _terms_cache: dict[str, tuple[int, list[Term]]] = field(default_factory=dict)
    jobs: object | None = None
    _lexique: object | None = None
    client: object | None = None  # httpx.AsyncClient partagé (services internes)
    relecture_verrou: object | None = None

    @property
    def lexique(self):
        if self._lexique is None:
            from ..lexique import Lexique

            self._lexique = Lexique(self.settings.lexique_path)
        return self._lexique

    def instance_terms(self, profile_id: str) -> list[Term]:
        cached = self._terms_cache.get(profile_id)
        if cached and cached[0] == self.db.version:
            return cached[1]
        terms = [Term(r["term"], r["status"], r["replacement"], r["note"], r["dictionary"])
                 for r in self.db.active_terms(profile_id)]
        self._terms_cache[profile_id] = (self.db.version, terms)
        return terms


def get_state(request: Request) -> AppState:
    return request.app.state.app


def require_admin(request: Request, state: AppState = Depends(get_state)) -> None:  # noqa: B008
    user = getattr(request.state, "user", None)
    if user is not None and user.admin:
        return  # membre du groupe d'administration (authentification OIDC ou LDAP)
    token = state.settings.admin_token
    if not token:
        raise HTTPException(status.HTTP_403_FORBIDDEN,
                            "L’administration est désactivée : aucun jeton ADMIN_TOKEN n’est configuré.")
    auth = request.headers.get("Authorization", "")
    given = auth[7:] if auth.startswith("Bearer ") else ""
    if not given or not hmac.compare_digest(given.encode(), token.encode()):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Jeton d’administration invalide.",
                            headers={"WWW-Authenticate": "Bearer"})
