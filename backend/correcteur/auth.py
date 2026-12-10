"""Authentification facultative des utilisateurs : OpenID Connect ou annuaire LDAP (ADR 0014).

``AUTH_MODE`` : ``aucune`` (défaut : application ouverte sur le réseau interne), ``oidc`` ou
``ldap``. Une fois connecté, l'utilisateur reçoit un cookie de session signé (HMAC-SHA256,
``HttpOnly``, ``SameSite=Lax``, ``Secure`` par défaut), sans état côté serveur. Les membres du
groupe ``AUTH_GROUPE_ADMIN`` ont accès à l'administration (en plus du jeton ``ADMIN_TOKEN``).

OIDC : flux « code d'autorisation » avec PKCE, client confidentiel. Le jeton d'identité est reçu
directement du point de terminaison de jetons du fournisseur, en TLS : conformément à OpenID
Connect Core 1.0 (§ 3.1.3.7, point 6), la validation TLS du serveur tient lieu de vérification de
signature ; émetteur, audience, expiration et ``nonce`` sont contrôlés.

Sessions : chaque connexion est aussi enregistrée côté serveur (table ``sessions``) sous un
identifiant aléatoire dont seule l'empreinte est conservée ; le compte y est désigné par une
empreinte HMAC de son identifiant (jamais l'identifiant lui-même). Une session peut ainsi être
révoquée (par l'utilisateur ou l'administrateur) et un compte désactivé avant l'expiration du cookie.

LDAP : liaison (« bind ») avec l'identifiant et le mot de passe de l'utilisateur, soit sur un DN
calculé (``LDAP_MODELE_DN``), soit après recherche du DN avec un compte de service ; groupes lus
dans l'attribut ``memberOf``. Le mot de passe n'est ni conservé ni journalisé.

Aucune identité n'est écrite dans les journaux.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import secrets
import time
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlencode

SESSION_COOKIE = "correcteur_session"
FLOW_COOKIE = "correcteur_oidc"
FLOW_TTL = 600


def _secret(name: str) -> str:
    path = os.environ.get(f"{name}_FILE")
    if path and Path(path).is_file():
        return Path(path).read_text(encoding="utf-8").strip()
    return os.environ.get(name, "").strip()


def _bool(name: str, default: bool) -> bool:
    v = os.environ.get(name)
    return default if v is None else v.strip().lower() in ("1", "true", "oui", "yes")


@dataclass(frozen=True)
class AuthSettings:
    mode: str = field(default_factory=lambda: os.environ.get("AUTH_MODE", "aucune").strip().lower())
    session_secret: str = field(default_factory=lambda: _secret("SESSION_SECRET"))
    session_hours: int = field(default_factory=lambda: int(os.environ.get("SESSION_HEURES", "10")))
    cookie_secure: bool = field(default_factory=lambda: _bool("COOKIE_SECURE", True))
    admin_group: str = field(default_factory=lambda: os.environ.get("AUTH_GROUPE_ADMIN", "").strip())
    allowed_group: str = field(default_factory=lambda: os.environ.get("AUTH_GROUPE_AUTORISE", "").strip())
    # OIDC
    oidc_issuer: str = field(default_factory=lambda: os.environ.get("OIDC_EMETTEUR", "").rstrip("/"))
    oidc_client_id: str = field(default_factory=lambda: os.environ.get("OIDC_CLIENT_ID", ""))
    oidc_client_secret: str = field(default_factory=lambda: _secret("OIDC_CLIENT_SECRET"))
    oidc_redirect_uri: str = field(default_factory=lambda: os.environ.get("OIDC_URL_RETOUR", ""))
    oidc_scopes: str = field(default_factory=lambda: os.environ.get("OIDC_PORTEES", "openid profile email"))
    oidc_groups_claim: str = field(default_factory=lambda: os.environ.get("OIDC_ATTRIBUT_GROUPES", "groups"))
    oidc_ca_file: str = field(default_factory=lambda: os.environ.get("OIDC_CA_FILE", ""))
    # LDAP
    ldap_url: str = field(default_factory=lambda: os.environ.get("LDAP_URL", ""))
    ldap_dn_template: str = field(default_factory=lambda: os.environ.get("LDAP_MODELE_DN", ""))
    ldap_bind_dn: str = field(default_factory=lambda: os.environ.get("LDAP_COMPTE_SERVICE", ""))
    ldap_bind_password: str = field(default_factory=lambda: _secret("LDAP_MOT_DE_PASSE_SERVICE"))
    ldap_search_base: str = field(default_factory=lambda: os.environ.get("LDAP_BASE", ""))
    ldap_search_filter: str = field(default_factory=lambda: os.environ.get("LDAP_FILTRE", "(uid={identifiant})"))
    ldap_name_attr: str = field(default_factory=lambda: os.environ.get("LDAP_ATTRIBUT_NOM", "displayName"))
    ldap_starttls: bool = field(default_factory=lambda: _bool("LDAP_STARTTLS", False))
    ldap_ca_file: str = field(default_factory=lambda: os.environ.get("LDAP_CA_FILE", ""))

    @property
    def enabled(self) -> bool:
        return self.mode in ("oidc", "ldap")

    def problems(self) -> list[str]:
        """Réglages manquants ou dangereux (l'API refuse de démarrer s'il y en a)."""
        out = []
        if self.mode not in ("aucune", "oidc", "ldap"):
            out.append("AUTH_MODE doit valoir aucune, oidc ou ldap")
        if self.enabled and len(self.session_secret) < 32:
            out.append("SESSION_SECRET (32 caractères au moins) est requis")
        if self.mode == "oidc":
            for name, v in (("OIDC_EMETTEUR", self.oidc_issuer), ("OIDC_CLIENT_ID", self.oidc_client_id),
                            ("OIDC_CLIENT_SECRET", self.oidc_client_secret), ("OIDC_URL_RETOUR", self.oidc_redirect_uri)):
                if not v:
                    out.append(f"{name} est requis")
            if self.oidc_issuer and not self.oidc_issuer.startswith("https://"):
                out.append("OIDC_EMETTEUR doit être une adresse https://")
        if self.mode == "ldap":
            if not self.ldap_url:
                out.append("LDAP_URL est requis")
            elif not (self.ldap_url.startswith("ldaps://") or self.ldap_starttls):
                out.append("LDAP_URL doit utiliser ldaps:// (ou LDAP_STARTTLS=true) : mots de passe en clair refusés")
            if not self.ldap_dn_template and not (self.ldap_bind_dn and self.ldap_search_base):
                out.append("LDAP_MODELE_DN, ou LDAP_COMPTE_SERVICE et LDAP_BASE, sont requis")
        return out


@dataclass
class User:
    sub: str
    name: str
    groups: list[str]
    admin: bool
    sid: str = ""  # identifiant de session (porté par le cookie signé)


def identifiant_canonique(ident: str, cfg: AuthSettings) -> str:
    """Forme canonique d'un identifiant de compte.

    Les annuaires LDAP comparent les identifiants sans tenir compte de la casse : « Alice » et
    « alice » désignent le même compte, qui doit avoir une seule empreinte (blocage, sessions,
    préférences). Les sujets OIDC sont des valeurs opaques comparées à l'identique.
    """
    ident = ident.strip()
    if cfg.mode == "ldap":
        return unicodedata.normalize("NFC", ident).casefold()
    return ident


def compte_id(sub: str, cfg: AuthSettings) -> str:
    """Empreinte pseudonyme du compte (HMAC de l'identifiant) : seule forme conservée en base."""
    return hmac.new(cfg.session_secret.encode(), b"compte:" + sub.encode(), hashlib.sha256).hexdigest()[:40]


def session_id_hash(sid: str) -> str:
    return hashlib.sha256(b"session:" + sid.encode()).hexdigest()


class AuthError(Exception):
    """Échec d'authentification (message sûr, affichable)."""


# --------------------------------------------------------------------------- jetons signés
def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode().rstrip("=")


def _unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def sign(payload: dict, secret: str) -> str:
    body = _b64(json.dumps(payload, separators=(",", ":"), ensure_ascii=False).encode())
    mac = _b64(hmac.new(secret.encode(), body.encode(), hashlib.sha256).digest())
    return f"{body}.{mac}"


def unsign(token: str, secret: str) -> dict | None:
    try:
        body, mac = token.split(".", 1)
        expected = _b64(hmac.new(secret.encode(), body.encode(), hashlib.sha256).digest())
        if not hmac.compare_digest(mac, expected):
            return None
        payload = json.loads(_unb64(body))
    except (ValueError, TypeError):
        return None
    if not isinstance(payload, dict) or payload.get("exp", 0) < time.time():
        return None
    return payload


def make_user(sub: str, name: str, groups: list[str], cfg: AuthSettings) -> User:
    if cfg.allowed_group and cfg.allowed_group not in groups:
        raise AuthError("Votre compte n’est pas autorisé à utiliser cette application.")
    # Nom borné : il est porté par le cookie de session (4 Ko au plus dans les navigateurs).
    return User(sub=sub[:256], name=(name or sub)[:120], groups=groups, admin=bool(cfg.admin_group and cfg.admin_group in groups))


def session_token(user: User, cfg: AuthSettings, sid: str = "") -> str:
    return sign({"typ": "session", "sub": user.sub, "name": user.name, "admin": user.admin, "sid": sid,
                 "exp": int(time.time()) + cfg.session_hours * 3600}, cfg.session_secret)


def read_session(token: str | None, cfg: AuthSettings) -> User | None:
    if not token or not cfg.enabled:
        return None
    p = unsign(token, cfg.session_secret)
    if p is None or p.get("typ") != "session" or "sub" not in p:
        return None
    return User(sub=p["sub"], name=p.get("name", ""), groups=[], admin=bool(p.get("admin")), sid=str(p.get("sid", "")))


# --------------------------------------------------------------------------- OIDC
class Oidc:
    def __init__(self, cfg: AuthSettings):
        self.cfg = cfg
        self._discovery: dict | None = None
        self._fetched = 0.0

    def _client(self):
        import httpx

        return httpx.AsyncClient(timeout=15, trust_env=False, verify=self.cfg.oidc_ca_file or True)

    async def discovery(self) -> dict:
        if self._discovery is None or time.time() - self._fetched > 3600:
            async with self._client() as c:
                r = await c.get(f"{self.cfg.oidc_issuer}/.well-known/openid-configuration")
                r.raise_for_status()
                d = r.json()
            if d.get("issuer", "").rstrip("/") != self.cfg.oidc_issuer:
                raise AuthError("Le fournisseur d’identité annonce un autre émetteur que celui configuré.")
            self._discovery, self._fetched = d, time.time()
        return self._discovery

    async def start(self) -> tuple[str, str]:
        """Adresse de redirection vers le fournisseur et cookie de flux signé (état, nonce, PKCE)."""
        d = await self.discovery()
        state, nonce, verifier = secrets.token_urlsafe(24), secrets.token_urlsafe(24), secrets.token_urlsafe(48)
        challenge = _b64(hashlib.sha256(verifier.encode()).digest())
        url = d["authorization_endpoint"] + "?" + urlencode({
            "response_type": "code", "client_id": self.cfg.oidc_client_id, "redirect_uri": self.cfg.oidc_redirect_uri,
            "scope": self.cfg.oidc_scopes, "state": state, "nonce": nonce,
            "code_challenge": challenge, "code_challenge_method": "S256"})
        flow = sign({"typ": "oidc", "state": state, "nonce": nonce, "verifier": verifier, "exp": int(time.time()) + FLOW_TTL},
                    self.cfg.session_secret)
        return url, flow

    async def finish(self, code: str, state: str, flow_cookie: str | None) -> User:
        flow = unsign(flow_cookie or "", self.cfg.session_secret)
        if flow is None or flow.get("typ") != "oidc" or not hmac.compare_digest(str(flow.get("state", "")), state or ""):
            raise AuthError("La connexion a expiré ou n’a pas été demandée par ce navigateur. Recommencez.")
        d = await self.discovery()
        async with self._client() as c:
            r = await c.post(d["token_endpoint"], data={
                "grant_type": "authorization_code", "code": code, "redirect_uri": self.cfg.oidc_redirect_uri,
                "code_verifier": flow["verifier"]}, auth=(self.cfg.oidc_client_id, self.cfg.oidc_client_secret))
            if r.status_code != 200:
                raise AuthError("Le fournisseur d’identité a refusé la connexion.")
            tokens = r.json()
            claims = self._claims(tokens.get("id_token", ""), flow["nonce"])
            groups = claims.get(self.cfg.oidc_groups_claim)
            if groups is None and d.get("userinfo_endpoint") and tokens.get("access_token"):
                u = await c.get(d["userinfo_endpoint"], headers={"Authorization": f"Bearer {tokens['access_token']}"})
                if u.status_code == 200 and u.json().get("sub") == claims["sub"]:
                    claims = {**u.json(), **claims}
                    groups = u.json().get(self.cfg.oidc_groups_claim)
        groups = [str(g) for g in groups] if isinstance(groups, list) else ([str(groups)] if groups else [])
        name = claims.get("name") or " ".join(filter(None, (claims.get("given_name"), claims.get("family_name"))))
        return make_user(str(claims["sub"]), name or claims.get("preferred_username", ""), groups, self.cfg)

    def _claims(self, id_token: str, nonce: str) -> dict:
        try:
            claims = json.loads(_unb64(id_token.split(".")[1]))
        except (IndexError, ValueError) as exc:
            raise AuthError("Réponse du fournisseur d’identité illisible.") from exc
        aud = claims.get("aud")
        auds = aud if isinstance(aud, list) else [aud]
        now = time.time()
        if (str(claims.get("iss", "")).rstrip("/") != self.cfg.oidc_issuer or self.cfg.oidc_client_id not in auds
                or claims.get("exp", 0) < now - 60 or not claims.get("sub")
                or not hmac.compare_digest(str(claims.get("nonce", "")), nonce)
                or (len(auds) > 1 and claims.get("azp") != self.cfg.oidc_client_id)):
            raise AuthError("Jeton d’identité invalide (émetteur, audience, expiration ou nonce).")
        return claims

    async def logout_url(self) -> str | None:
        try:
            return (await self.discovery()).get("end_session_endpoint")
        except Exception:  # noqa: BLE001 - déconnexion locale suffisante
            return None


# --------------------------------------------------------------------------- LDAP
def _escape_filter(value: str) -> str:
    from ldap3.utils.conv import escape_filter_chars

    return escape_filter_chars(value)


def _escape_dn(value: str) -> str:
    from ldap3.utils.dn import escape_rdn

    return escape_rdn(value)


def ldap_login(username: str, password: str, cfg: AuthSettings, server=None) -> User:
    """Vérifie l'identifiant et le mot de passe auprès de l'annuaire ; ``server`` : serveur de test."""
    import ssl

    import ldap3
    from ldap3.core.exceptions import LDAPException

    username = username.strip()
    if not username or not password or len(username) > 128 or len(password) > 512:
        raise AuthError("Identifiant ou mot de passe incorrect.")
    if server is None:
        tls = ldap3.Tls(validate=ssl.CERT_REQUIRED, ca_certs_file=cfg.ldap_ca_file or None)
        server = ldap3.Server(cfg.ldap_url, use_ssl=cfg.ldap_url.startswith("ldaps://"), tls=tls,
                              get_info=ldap3.NONE, connect_timeout=10)
    attrs = [cfg.ldap_name_attr, "memberOf"]
    strategy = getattr(server, "_test_strategy", ldap3.SYNC)
    opened: list = []  # connexions à fermer quoi qu'il arrive (échec de liaison compris)
    try:
        if cfg.ldap_dn_template:
            dn = cfg.ldap_dn_template.replace("{identifiant}", _escape_dn(username))
        else:
            svc = ldap3.Connection(server, cfg.ldap_bind_dn, cfg.ldap_bind_password, client_strategy=strategy,
                                   raise_exceptions=False, receive_timeout=10)
            opened.append(svc)
            if cfg.ldap_starttls:
                svc.start_tls()
            if not svc.bind():
                raise AuthError("L’annuaire n’est pas joignable pour le moment.")
            svc.search(cfg.ldap_search_base, cfg.ldap_search_filter.replace("{identifiant}", _escape_filter(username)),
                       attributes=["cn"], size_limit=2)
            found = list(svc.entries)
            if len(found) != 1:
                raise AuthError("Identifiant ou mot de passe incorrect.")
            dn = found[0].entry_dn
        conn = ldap3.Connection(server, dn, password, client_strategy=strategy, raise_exceptions=False,
                                receive_timeout=10)
        opened.append(conn)
        if cfg.ldap_starttls:
            conn.start_tls()
        if not conn.bind():
            raise AuthError("Identifiant ou mot de passe incorrect.")
        conn.search(dn, "(objectClass=*)", search_scope=ldap3.BASE, attributes=attrs)
        entry = conn.entries[0] if conn.entries else None
        name = str(entry[cfg.ldap_name_attr].value) if entry is not None and cfg.ldap_name_attr in entry \
            and entry[cfg.ldap_name_attr].value else username
        groups: list[str] = []
        if entry is not None and "memberOf" in entry and entry["memberOf"].value:
            v = entry["memberOf"].value
            groups = [str(g) for g in (v if isinstance(v, list) else [v])]
    except LDAPException as exc:
        raise AuthError("L’annuaire n’est pas joignable pour le moment.") from exc
    finally:
        for c in opened:
            try:
                c.unbind()
            except Exception:  # noqa: BLE001, S110 - fermeture au mieux
                pass
    return make_user(identifiant_canonique(username, cfg), name, groups, cfg)


class LoginThrottle:
    """Limite les tentatives de connexion par clé (adresse ou identifiant) sur une fenêtre glissante."""

    def __init__(self, limit: int = 10, window: int = 300):
        self.limit, self.window = limit, window
        self.hits: dict[str, list[float]] = {}

    def allow(self, key: str) -> bool:
        now = time.time()
        hits = [t for t in self.hits.pop(key, []) if now - t < self.window]
        if len(self.hits) >= 10000:
            # Éviction des clés les plus anciennes (ordre d'insertion), jamais de remise à zéro générale.
            for k in list(self.hits)[:1000]:
                del self.hits[k]
        self.hits[key] = hits
        if len(hits) >= self.limit:
            return False
        hits.append(now)
        return True
