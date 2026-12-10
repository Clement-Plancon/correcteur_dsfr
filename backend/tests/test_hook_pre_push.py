"""Hook pre-push : refus si la branche a bougé pendant la validation complète.

Avec le transport HTTPS, git relit la référence locale après le hook ; un commit créé pendant
la validation partirait sans avoir été validé (constaté le 2026-12-09).
"""

import shutil
import subprocess
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parents[2]
HOOK = RACINE / ".githooks" / "pre-push"

pytestmark = pytest.mark.skipif(shutil.which("git") is None, reason="git absent")


def _git(depot: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(depot), *args], check=True, capture_output=True, text=True).stdout.strip()


def _depot(tmp_path: Path, validation: str) -> tuple[Path, str]:
    depot = tmp_path / "depot"
    (depot / "scripts").mkdir(parents=True)
    _git(depot.parent, "init", "-q", "-b", "principale", str(depot))
    _git(depot, "config", "user.email", "essai@example.invalid")
    _git(depot, "config", "user.name", "Essai")
    script = depot / "scripts" / "validate.sh"
    script.write_text("#!/usr/bin/env bash\n" + validation + "\n")
    script.chmod(0o755)
    _git(depot, "add", "-A")
    _git(depot, "commit", "-q", "-m", "initial")
    return depot, _git(depot, "rev-parse", "HEAD")


def _hook(depot: Path, sha: str) -> subprocess.CompletedProcess[str]:
    ligne = f"refs/heads/principale {sha} refs/heads/principale {'0' * 40}\n"
    return subprocess.run(["bash", str(HOOK), "origin", "https://exemple.invalid/depot.git"], cwd=depot,
                          input=ligne, capture_output=True, text=True, check=False)


def test_push_accepte_si_la_branche_n_a_pas_bouge(tmp_path):
    depot, sha = _depot(tmp_path, "exit 0")
    r = _hook(depot, sha)
    assert r.returncode == 0, r.stdout + r.stderr


def test_push_refuse_si_un_commit_est_cree_pendant_la_validation(tmp_path):
    depot, sha = _depot(tmp_path, 'git commit -q --allow-empty -m "pendant la validation"')
    r = _hook(depot, sha)
    assert r.returncode == 1
    assert "a changé pendant la validation" in r.stdout


def test_push_refuse_si_la_validation_echoue(tmp_path):
    depot, sha = _depot(tmp_path, "exit 1")
    assert _hook(depot, sha).returncode == 1
