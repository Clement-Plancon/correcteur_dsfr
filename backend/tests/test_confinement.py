"""Confinement Landlock du sous-processus documentaire : vérifié par de vraies tentatives
d'accès depuis un processus confiné (lecture hors du répertoire de la tâche, écriture,
connexion TCP, signal au processus parent, exécution d'un programme autorisé)."""

import json
import os
import socket
import subprocess
import sys
import textwrap
import threading

import pytest

from correcteur.documents.confinement import abi_version

pytestmark = pytest.mark.skipif(abi_version() < 4, reason="Landlock (ABI ≥ 4) indisponible")

SCRIPT = textwrap.dedent("""
    import json, os, signal, socket, subprocess, sys
    from correcteur.documents.confinement import confine, READ_ONLY
    work, secret, port, parent = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4])
    abi = confine(work, READ_ONLY + tuple(sys.argv[5:]))
    r = {"abi": abi}
    def essai(nom, f):
        try:
            f(); r[nom] = "autorisé"
        except (OSError, PermissionError) as e:
            r[nom] = "refusé"
    essai("lire_tache", lambda: open(os.path.join(work, "doc.txt")).read())
    essai("ecrire_tache", lambda: open(os.path.join(work, "sortie.txt"), "w").write("x"))
    essai("lire_autre_tache", lambda: open(secret).read())
    essai("lister_autre_tache", lambda: os.listdir(os.path.dirname(secret)))
    essai("ecrire_tmp", lambda: open("/tmp/confinement-essai", "w").write("x"))
    def tcp():
        s = socket.create_connection(("127.0.0.1", port), timeout=3); s.close()
    essai("connexion_tcp", tcp)
    essai("signal_parent", lambda: os.kill(parent, 0))
    essai("executer_programme", lambda: subprocess.run(["/usr/bin/true"], check=True))
    print(json.dumps(r))
""")


def test_sous_processus_confine(tmp_path):
    work = tmp_path / "tache"
    work.mkdir()
    (work / "doc.txt").write_text("document")
    autre = tmp_path / "autre-tache"
    autre.mkdir()
    (autre / "secret.txt").write_text("document d'un autre utilisateur")
    srv = socket.socket()
    srv.bind(("127.0.0.1", 0))
    srv.listen()
    threading.Thread(target=lambda: srv.accept(), daemon=True).start()
    code = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    extra = [code, sys.prefix, sys.base_prefix]
    out = subprocess.run([sys.executable, "-c", SCRIPT, str(work), str(autre / "secret.txt"),
                          str(srv.getsockname()[1]), str(os.getpid()), *extra],
                         capture_output=True, text=True, timeout=60, cwd=work, check=False,
                         env={"PYTHONPATH": os.pathsep.join(sys.path), "PATH": "/usr/bin:/bin"})
    assert out.returncode == 0, out.stderr
    r = json.loads(out.stdout)
    assert r["abi"] >= 4
    assert r["lire_tache"] == r["ecrire_tache"] == "autorisé"
    assert r["executer_programme"] == "autorisé"
    assert r["lire_autre_tache"] == r["lister_autre_tache"] == r["ecrire_tmp"] == "refusé"
    assert r["connexion_tcp"] == "refusé"
    if r["abi"] >= 6:
        assert r["signal_parent"] == "refusé"
    srv.close()
