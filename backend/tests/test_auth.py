"""Authentification facultative : OIDC (fournisseur simulé) et LDAP (annuaire simulé par ldap3)."""

import base64
import json
import time
from urllib.parse import parse_qs, urlparse

import httpx
import ldap3
import pytest
import respx
from fastapi.testclient import TestClient

from correcteur import auth
from correcteur.auth import AuthError, AuthSettings, ldap_login, sign, unsign
from correcteur.config import Settings
from correcteur.main import create_app

SECRET = "s" * 40
ISS = "https://idp.exemple.fr/realms/agents"


def _client(tmp_path, cfg: AuthSettings, **kw) -> TestClient:
    s = Settings(languagetool_enabled=False, grammalecte_enabled=False, data_dir=tmp_path / "data",
                 work_dir=tmp_path / "work", auth=cfg, **kw)
    s.data_dir.mkdir(parents=True, exist_ok=True)
    return TestClient(create_app(s))


def test_jetons_signes():
    t = sign({"sub": "a", "exp": time.time() + 60}, SECRET)
    assert unsign(t, SECRET)["sub"] == "a"
    assert unsign(t, "x" * 40) is None and unsign(t[:-2] + "AA", SECRET) is None
    assert unsign(sign({"sub": "a", "exp": time.time() - 1}, SECRET), SECRET) is None


def test_jetons_types_et_nom_borne():
    cfg = AuthSettings(mode="ldap", session_secret=SECRET)
    user = auth.make_user("u", "N" * 5000, [], cfg)
    assert len(user.name) == 120
    session = auth.session_token(user, cfg)
    assert auth.read_session(session, cfg).sub == "u"
    # Un jeton signé d'un autre type (flux OIDC, ou sans type) n'ouvre pas de session.
    assert auth.read_session(sign({"typ": "oidc", "sub": "u", "exp": time.time() + 60}, SECRET), cfg) is None
    assert auth.read_session(sign({"sub": "u", "exp": time.time() + 60}, SECRET), cfg) is None
    t = auth.LoginThrottle(limit=2)
    assert [t.allow("a") for _ in range(3)] == [True, True, False]
    for i in range(10005):
        t.allow(f"k{i}")
    assert len(t.hits) <= 10000 and "k10004" in t.hits and "k0" not in t.hits  # plus anciennes clés évincées


def test_configuration_incomplete_refusee(tmp_path):
    with pytest.raises(RuntimeError, match="SESSION_SECRET"):
        _client(tmp_path, AuthSettings(mode="oidc"))
    with pytest.raises(RuntimeError, match="ldaps"):
        _client(tmp_path, AuthSettings(mode="ldap", session_secret=SECRET, ldap_url="ldap://annuaire",
                                       ldap_dn_template="uid={identifiant},dc=ex"))


# ----------------------------------------------------------------------------- LDAP
def _directory() -> ldap3.Server:
    server = ldap3.Server("annuaire-simule")
    server._test_strategy = ldap3.MOCK_SYNC
    c = ldap3.Connection(server, client_strategy=ldap3.MOCK_SYNC)
    c.strategy.add_entry("cn=service,ou=comptes,dc=ex", {"userPassword": "svc-pw", "objectClass": "person"})
    c.strategy.add_entry("uid=marie,ou=agents,dc=ex", {
        "uid": "marie", "userPassword": "bon-mot", "displayName": "Marie Curie", "objectClass": "person",
        "memberOf": ["cn=correcteur-admin,ou=groupes,dc=ex", "cn=agents,ou=groupes,dc=ex"]})
    c.strategy.add_entry("uid=paul,ou=agents,dc=ex", {
        "uid": "paul", "userPassword": "autre", "displayName": "Paul", "objectClass": "person",
        "memberOf": "cn=agents,ou=groupes,dc=ex"})
    return server


LDAP_CFG = {"mode": "ldap", "session_secret": SECRET, "ldap_url": "ldaps://annuaire", "cookie_secure": False,
                "ldap_bind_dn": "cn=service,ou=comptes,dc=ex", "ldap_bind_password": "svc-pw",
                "ldap_search_base": "ou=agents,dc=ex", "admin_group": "cn=correcteur-admin,ou=groupes,dc=ex"}


def test_ldap_recherche_et_modele():
    server = _directory()
    cfg = AuthSettings(**LDAP_CFG)
    u = ldap_login("marie", "bon-mot", cfg, server)
    assert (u.sub, u.name, u.admin) == ("marie", "Marie Curie", True)
    assert ldap_login("paul", "autre", cfg, server).admin is False
    for user, pw in (("marie", "faux"), ("inconnu", "x"), ("*", "bon-mot"), ("marie)(uid=*", "bon-mot")):
        with pytest.raises(AuthError, match="incorrect"):
            ldap_login(user, pw, cfg, server)
    tpl = AuthSettings(mode="ldap", session_secret=SECRET, ldap_url="ldaps://annuaire",
                       ldap_dn_template="uid={identifiant},ou=agents,dc=ex",
                       allowed_group="cn=correcteur-admin,ou=groupes,dc=ex")
    assert ldap_login("marie", "bon-mot", tpl, server).name == "Marie Curie"
    with pytest.raises(AuthError, match="pas autorisé"):
        ldap_login("paul", "autre", tpl, server)


def test_ldap_api_session(tmp_path, monkeypatch):
    server = _directory()
    import correcteur.api.auth as auth_api

    monkeypatch.setattr(auth_api, "ldap_login", lambda u, p, cfg: ldap_login(u, p, cfg, server))
    monkeypatch.setattr(auth_api, "_throttle", auth.LoginThrottle(limit=5))
    with _client(tmp_path, AuthSettings(**LDAP_CFG)) as c:
        assert c.get("/api/v1/config").json()["auth"] == {"mode": "ldap"}
        assert c.get("/api/v1/auth/session").json()["connecte"] is False
        assert c.post("/api/v1/check", json={"text": "Bonjour."}).status_code == 401
        assert c.get("/api/v1/admin/status").status_code == 401
        r = c.post("/api/v1/auth/ldap", json={"identifiant": "paul", "mot_de_passe": "faux"})
        assert r.status_code == 401 and "incorrect" in r.json()["detail"]
        r = c.post("/api/v1/auth/ldap", json={"identifiant": "paul", "mot_de_passe": "autre"})
        assert r.status_code == 200 and "httponly" in r.headers["set-cookie"].lower()
        assert "samesite=lax" in r.headers["set-cookie"].lower()
        assert c.get("/api/v1/auth/session").json() == {"mode": "ldap", "connecte": True, "nom": "Paul", "admin": False}
        assert c.post("/api/v1/check", json={"text": "Bonjour."}).status_code != 401
        assert c.get("/api/v1/admin/status").status_code in (401, 403)  # pas administrateur
        c.post("/api/v1/auth/ldap", json={"identifiant": "marie", "mot_de_passe": "bon-mot"})
        assert c.get("/api/v1/admin/status").status_code == 200
        # Requête modifiante d'un autre site avec le cookie de session : refusée (CSRF).
        for h in ({"Sec-Fetch-Site": "cross-site"}, {"Sec-Fetch-Site": "same-site"},
                  {"Origin": "https://autre.exemple.fr"}):
            assert c.post("/api/v1/check", json={"text": "Bonjour."}, headers=h).status_code == 403
        assert c.post("/api/v1/check", json={"text": "Bonjour."},
                      headers={"Sec-Fetch-Site": "same-origin"}).status_code == 200
        # Navigateur sans Sec-Fetch-Site : origine comparée au nom d'hôte, port exclu.
        assert c.post("/api/v1/check", json={"text": "Bonjour."},
                      headers={"Origin": "http://testserver:8080"}).status_code == 200
        c.post("/api/v1/auth/deconnexion")
        assert c.post("/api/v1/check", json={"text": "Bonjour."}).status_code == 401
        codes = [c.post("/api/v1/auth/ldap", json={"identifiant": "paul", "mot_de_passe": "x"}).status_code
                 for _ in range(3)]
        assert codes[-1] == 429  # 5 tentatives par fenêtre


def test_sessions_revocables_compte_desactive_et_preferences(tmp_path, monkeypatch):
    server = _directory()
    import correcteur.api.auth as auth_api

    monkeypatch.setattr(auth_api, "ldap_login", lambda u, p, cfg: ldap_login(u, p, cfg, server))
    app_cfg = AuthSettings(**LDAP_CFG)
    with _client(tmp_path, app_cfg, admin_token="jeton-admin-" + "x" * 20) as c1, \
            TestClient(c1.app) as c2:
        def login(c, who="paul", pw="autre"):
            return c.post("/api/v1/auth/ldap", json={"identifiant": who, "mot_de_passe": pw})

        assert login(c1).status_code == 200 and login(c2).status_code == 200
        ses = c1.get("/api/v1/auth/sessions").json()["sessions"]
        assert len(ses) == 2 and sum(s["courante"] for s in ses) == 1
        # La base ne contient ni l'identifiant ni le nom, seulement des empreintes.
        brut = b"".join(f.read_bytes() for f in (tmp_path / "data").glob("correcteur.sqlite3*"))
        assert b"paul" not in brut and b"Paul" not in brut
        # Fermer les autres sessions : la seconde est refusée aussitôt.
        assert c1.post("/api/v1/auth/sessions/fermer-autres").json() == {"fermees": 1}
        assert c2.post("/api/v1/check", json={"text": "Bonjour."}).status_code == 401
        assert c1.post("/api/v1/check", json={"text": "Bonjour."}).status_code == 200
        # Fermer une session précise
        login(c2)
        autre = next(s["id"] for s in c1.get("/api/v1/auth/sessions").json()["sessions"] if not s["courante"])
        assert c1.delete(f"/api/v1/auth/sessions/{autre}").status_code == 200
        assert c2.get("/api/v1/auth/sessions").status_code == 401
        assert c1.delete("/api/v1/auth/sessions/zz").status_code == 404
        # Préférences : absentes, enregistrées, relues sur un autre appareil, supprimées.
        assert c1.get("/api/v1/auth/preferences").json()["synchronise"] is False
        prefs = {"profile": "administratif", "personalDictionary": [{"term": "DINUM", "status": "autorise"}]}
        assert c1.put("/api/v1/auth/preferences", json=prefs).json()["synchronise"] is True
        login(c2)
        lu = c2.get("/api/v1/auth/preferences").json()
        assert lu["synchronise"] is True and lu["donnees"] == prefs
        assert c2.put("/api/v1/auth/preferences", content=b"[1, 2]").status_code == 400
        assert c2.put("/api/v1/auth/preferences", content=b"{" + b" " * 600_000 + b"}").status_code == 413
        assert c2.delete("/api/v1/auth/preferences").json()["supprime"] is True
        assert c1.get("/api/v1/auth/preferences").json()["synchronise"] is False
        # Administration : statistiques sans identité, désactivation et réactivation d'un compte.
        adm = {"Authorization": "Bearer jeton-admin-" + "x" * 20}
        st = c1.get("/api/v1/admin/sessions", headers=adm).json()
        assert st["sessions_actives"] == 2 and st["comptes_connectes"] == 1 and "paul" not in json.dumps(st)
        assert c1.post("/api/v1/admin/comptes/desactiver", json={"identifiant": "paul"}, headers=adm).status_code == 200
        assert c1.get("/api/v1/auth/sessions").status_code == 401
        r = login(c1)
        assert r.status_code == 401 and "désactivé" in r.json()["detail"]
        assert c1.post("/api/v1/admin/comptes/reactiver", json={"identifiant": "paul"}, headers=adm).json() == {
            "reactive": True}
        assert login(c1).status_code == 200
        assert c1.post("/api/v1/admin/sessions/fermer-toutes", headers=adm).json()["fermees"] == 1
        assert c1.get("/api/v1/auth/sessions").status_code == 401
        # Déconnexion : la session est supprimée côté serveur, le cookie rejoué est refusé.
        login(c1)
        cookie = c1.cookies.get(auth.SESSION_COOKIE)
        c1.post("/api/v1/auth/deconnexion")
        c2.cookies.set(auth.SESSION_COOKIE, cookie)
        assert c2.post("/api/v1/check", json={"text": "Bonjour."}).status_code == 401


def test_sessions_sans_authentification(tmp_path):
    with _client(tmp_path, AuthSettings(mode="aucune")) as c:
        assert c.get("/api/v1/auth/sessions").status_code == 404
        assert c.get("/api/v1/auth/preferences").status_code == 404


# ----------------------------------------------------------------------------- OIDC
def _jwt(claims: dict) -> str:
    enc = lambda d: base64.urlsafe_b64encode(json.dumps(d).encode()).decode().rstrip("=")
    return f"{enc({'alg': 'RS256'})}.{enc(claims)}.signature"


OIDC_CFG = {"mode": "oidc", "session_secret": SECRET, "oidc_issuer": ISS, "oidc_client_id": "correcteur",
                "oidc_client_secret": "secret-client", "oidc_redirect_uri": "https://correcteur.exemple.fr/api/v1/auth/retour",
                "admin_group": "admins", "cookie_secure": False}


def _provider(router: respx.MockRouter, claims_fn):
    router.get(f"{ISS}/.well-known/openid-configuration").mock(return_value=httpx.Response(200, json={
        "issuer": ISS, "authorization_endpoint": f"{ISS}/auth", "token_endpoint": f"{ISS}/token",
        "end_session_endpoint": f"{ISS}/logout"}))
    seen = {}

    def token(request: httpx.Request):
        form = parse_qs(request.content.decode())
        seen.update(form)
        return httpx.Response(200, json={"access_token": "a", "id_token": _jwt(claims_fn())})

    router.post(f"{ISS}/token").mock(side_effect=token)
    return seen


@pytest.mark.parametrize(("change", "ok"), [({}, True), ({"aud": "autre"}, False), ({"iss": "https://x"}, False),
                                            ({"nonce": "rejoue"}, False), ({"exp": 1}, False)])
def test_oidc_flux_complet(tmp_path, change, ok):
    nonce = {}
    with respx.mock(assert_all_called=False) as router, _client(tmp_path, AuthSettings(**OIDC_CFG)) as c:
        seen = _provider(router, lambda: {"iss": ISS, "aud": "correcteur", "sub": "u-42", "name": "Agent Test",
                                          "nonce": nonce["v"], "exp": time.time() + 300, "groups": ["admins"],
                                          **change})
        r = c.get("/api/v1/auth/oidc", follow_redirects=False)
        assert r.status_code == 302
        q = parse_qs(urlparse(r.headers["location"]).query)
        assert q["code_challenge_method"] == ["S256"] and q["client_id"] == ["correcteur"]
        nonce["v"] = q["nonce"][0]
        # Un état différent de celui du cookie est refusé (CSRF de connexion).
        bad = c.get("/api/v1/auth/retour", params={"code": "c", "state": "autre"}, follow_redirects=False)
        assert "connexion=refusee" in bad.headers["location"]
        r = c.get("/api/v1/auth/retour", params={"code": "c0de", "state": q["state"][0]}, follow_redirects=False)
        me = c.get("/api/v1/auth/session").json()
        if ok:
            assert r.headers["location"] == "/" and me == {"mode": "oidc", "connecte": True, "nom": "Agent Test",
                                                           "admin": True}
            assert seen["code"] == ["c0de"] and seen["code_verifier"]
            assert c.post("/api/v1/auth/deconnexion").json()["fin_de_session"] == f"{ISS}/logout"
        else:
            assert "connexion=refusee" in r.headers["location"] and me["connecte"] is False


def test_sans_authentification_inchange(tmp_path):
    with _client(tmp_path, AuthSettings()) as c:
        assert c.get("/api/v1/auth/session").json() == {"mode": "aucune", "connecte": True, "nom": None,
                                                        "admin": False}
        assert c.post("/api/v1/auth/ldap", json={"identifiant": "a", "mot_de_passe": "b"}).status_code == 404


def test_ldap_identifiant_insensible_a_la_casse(tmp_path, monkeypatch):
    """Un compte LDAP désactivé ne se reconnecte pas en changeant la casse de son identifiant."""
    ldap_cfg = AuthSettings(**LDAP_CFG)
    assert auth.identifiant_canonique(" Marie ", ldap_cfg) == "marie"
    assert auth.identifiant_canonique("ÉLODIE", ldap_cfg) == "élodie"
    oidc = AuthSettings(mode="oidc", session_secret=SECRET)
    assert auth.identifiant_canonique("AbC", oidc) == "AbC"  # sujet OIDC opaque, comparé à l'identique
    # Annuaire simulé : liaison acceptée quelle que soit la casse saisie, comme un annuaire réel.
    import correcteur.api.auth as auth_api

    def faux_annuaire(u, p, cfg):
        if u.strip().lower() != "paul" or p != "autre":
            raise AuthError("Identifiant ou mot de passe incorrect.")
        return auth.make_user(auth.identifiant_canonique(u, cfg), "Paul", [], cfg)

    monkeypatch.setattr(auth_api, "ldap_login", faux_annuaire)
    monkeypatch.setattr(auth_api, "_throttle", auth.LoginThrottle(limit=50))
    with _client(tmp_path, ldap_cfg, admin_token="jeton-admin-de-test-assez-long") as c:
        h = {"Authorization": "Bearer jeton-admin-de-test-assez-long"}
        assert c.post("/api/v1/admin/comptes/desactiver", json={"identifiant": "Paul"}, headers=h).status_code == 200
        for ident in ("paul", "PAUL", "pAuL "):
            r = c.post("/api/v1/auth/ldap", json={"identifiant": ident, "mot_de_passe": "autre"})
            assert r.status_code == 401 and "désactivé" in r.json()["detail"], ident
