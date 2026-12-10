"""Point d'entrée de l'API (FastAPI)."""

from __future__ import annotations

import logging
import tempfile
import time
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import urlsplit

import httpx
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from . import __version__
from .api import admin as admin_api
from .api import routes
from .api.deps import AppState
from .config import Settings, get_settings
from .engines.grammalecte import GrammalecteEngine
from .engines.languagetool import LanguageToolEngine
from .orchestrator.orchestrator import Orchestrator
from .storage.db import Database

LOG = logging.getLogger("correcteur")

SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Cross-Origin-Opener-Policy": "same-origin",
    "Cross-Origin-Resource-Policy": "same-origin",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=(), interest-cohort=()",
    "Content-Security-Policy": "default-src 'none'; frame-ancestors 'none'",
    "Cache-Control": "no-store",
}


def build_state(settings: Settings, client: httpx.AsyncClient) -> AppState:
    engines = []
    if settings.languagetool_enabled:
        engines.append(LanguageToolEngine(settings.languagetool_url, client, settings.engine_timeout_s))
    if settings.grammalecte_enabled:
        engines.append(GrammalecteEngine(settings.grammalecte_url, client, settings.engine_timeout_s))
    db = Database(settings.data_dir / "correcteur.sqlite3")
    db.seed_builtin()
    orch = Orchestrator(engines, chunk_chars=settings.chunk_chars)
    orch.disabled = set(db.get_setting("disabled_engines", [])) & set(orch.engines)
    return AppState(settings=settings, db=db, orchestrator=orch, client=client)


# Accessibles sans session lorsque l'authentification est activée.
PUBLIC_PATHS = ("/api/v1/health", "/api/v1/config", "/api/v1/auth/")


def _repertoire_des_envois(work_dir: Path) -> None:
    """Fichiers déposés mis en attente sur le volume de travail, et non dans /tmp.

    Starlette écrit chaque fichier d'un envoi multipart dans un fichier temporaire avant que la
    route ne s'exécute. Dans l'image, /tmp est un tmpfs de taille réduite compté dans la mémoire
    du conteneur : quelques envois simultanés de 50 Mo le rempliraient (erreur 500). Le répertoire
    est vidé au démarrage (restes d'un arrêt brutal) ; il n'est jamais journalisé.
    """
    d = work_dir / "envois"
    try:
        d.mkdir(parents=True, exist_ok=True, mode=0o700)
        d.chmod(0o700)
        for f in d.iterdir():
            if f.is_file():
                f.unlink(missing_ok=True)
    except OSError:
        LOG.warning("répertoire des envois indisponible : fichiers temporaires dans /tmp")
        return
    tempfile.tempdir = str(d)


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    if problems := settings.auth.problems():
        raise RuntimeError("Authentification mal configurée : " + " ; ".join(problems))

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        # trust_env=False : aucun proxy système n'est utilisé, les moteurs sont internes.
        async with httpx.AsyncClient(trust_env=False, limits=httpx.Limits(max_connections=50)) as client:
            state = build_state(settings, client)
            app.state.app = state
            tempdir_precedent = tempfile.tempdir
            _repertoire_des_envois(settings.work_dir)
            from .jobs.manager import JobManager
            state.jobs = JobManager(state)
            await state.jobs.start()
            try:
                await state.orchestrator.health()  # récupère les versions des moteurs
            except Exception:  # noqa: BLE001
                LOG.warning("moteurs non joignables au démarrage : mode dégradé possible")
            from .documents.confinement import abi_version

            if settings.sandbox_confinement == "auto" and abi_version() < 1:
                # Sans Landlock, un défaut d'un analyseur de documents donnerait accès aux autres
                # fichiers du conteneur : l'administrateur doit le savoir (voir docs/SECURITY.md).
                LOG.warning("confinement Landlock indisponible sur ce noyau : traitements documentaires "
                            "non confinés (SANDBOX_CONFINEMENT=requis pour les refuser)")
            LOG.info("API prête (version %s)", __version__)
            try:
                yield
            finally:
                await state.jobs.stop()
                tempfile.tempdir = tempdir_precedent

    app = FastAPI(
        title="Correcteur — API",
        version=__version__,
        description="API du correcteur linguistique français souverain. Aucun texte n'est conservé.",
        lifespan=lifespan,
        # La documentation interactive est servie localement par le frontend (/api-docs/) :
        # l'interface intégrée de FastAPI chargerait Swagger UI depuis un CDN.
        docs_url=None,
        redoc_url=None,
        openapi_url="/api/openapi.json",
    )

    @app.middleware("http")
    async def secure(request: Request, call_next):
        t0 = time.monotonic()
        response = await _gate(request, call_next)
        for k, v in SECURITY_HEADERS.items():
            response.headers.setdefault(k, v)
        # Journal technique : méthode, chemin sans paramètres, statut, durée. Jamais de contenu.
        LOG.info("%s %s %s %dms", request.method, request.url.path, response.status_code,
                 int((time.monotonic() - t0) * 1000))
        return response

    async def _gate(request: Request, call_next):
        """Authentification facultative : session exigée pour l'API (sauf chemins publics)."""
        from .auth import SESSION_COOKIE, compte_id, read_session, session_id_hash

        cfg = settings.auth
        user = read_session(request.cookies.get(SESSION_COOKIE), cfg) if cfg.enabled else None
        if user is not None and not (user.sid and request.app.state.app.db.session_valide(
                session_id_hash(user.sid), compte_id(user.sub, cfg))):
            user = None  # session révoquée, expirée côté serveur ou compte désactivé
        request.state.user = user
        path = request.url.path
        # Le jeton d'administration reste accepté pour l'administration (scripts d'exploitation).
        admin_token = path.startswith("/api/v1/admin") and request.headers.get("Authorization", "").startswith("Bearer ")
        if (cfg.enabled and request.state.user is None and path.startswith("/api/")
                and not path.startswith(PUBLIC_PATHS) and path != "/api/openapi.json" and not admin_token):
            return JSONResponse({"detail": "Connexion requise."}, status_code=401)
        if request.state.user is not None and request.method not in ("GET", "HEAD", "OPTIONS") \
                and not _same_origin(request):
            # Requête modifiante authentifiée par cookie mais émise par un autre site (CSRF).
            return JSONResponse({"detail": "Requête d’une autre origine refusée."}, status_code=403)
        return await call_next(request)

    def _same_origin(request: Request) -> bool:
        site = request.headers.get("Sec-Fetch-Site")
        if site is not None:
            return site in ("same-origin", "none")
        origin = request.headers.get("Origin")
        if origin is None:
            return True  # client hors navigateur (pas d'en-tête d'origine) : pas de risque CSRF
        # Nom d'hôte seul : le mandataire transmet « Host » sans le port publié.
        return urlsplit(origin).hostname == urlsplit("//" + request.headers.get("Host", "")).hostname

    @app.exception_handler(RequestValidationError)
    async def validation_handler(request: Request, exc: RequestValidationError):
        # Ne renvoie pas les valeurs reçues (qui peuvent contenir du texte utilisateur).
        errors = [{"loc": e.get("loc"), "msg": e.get("msg"), "type": e.get("type")} for e in exc.errors()]
        return JSONResponse({"detail": "Requête invalide.", "errors": errors}, status_code=422)

    app.include_router(routes.router)
    from .api import auth as auth_api
    app.include_router(auth_api.router)
    app.include_router(routes.admin)
    app.include_router(routes.tools)
    app.include_router(admin_api.router)
    from .api import documents as documents_api
    app.include_router(documents_api.router)
    return app


def run() -> None:
    import os

    import uvicorn
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    uvicorn.run(create_app(), host=os.environ.get("API_HOST", "0.0.0.0"), port=int(os.environ.get("API_PORT", "8000")),
                access_log=False, proxy_headers=True, forwarded_allow_ips="*", log_config=None)


if __name__ == "__main__":
    run()
