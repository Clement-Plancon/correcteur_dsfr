"""Exécution isolée des adaptateurs documentaires.

Ce module est lancé dans un sous-processus distinct de l'API, avec des limites de
ressources (mémoire, temps CPU, taille des fichiers écrits, descripteurs), sans
variables d'environnement héritées et dans le répertoire de la tâche. Le conteneur
de l'API n'a de toute façon aucun accès à Internet (réseau Docker interne).

Usage :
  python -m correcteur.documents.sandbox extract <format> <entrée> <sortie.json>
  python -m correcteur.documents.sandbox apply <format> <entrée> <segments.json> <edits.json> <sortie> <rapport.json>
"""

from __future__ import annotations

import json
import os
import resource
import sys
from pathlib import Path


def limit_resources(mem_mb: int, cpu_s: int, fsize_mb: int) -> None:
    """Appelé dans le processus enfant juste avant l'exécution (preexec_fn)."""
    resource.setrlimit(resource.RLIMIT_AS, (mem_mb * 1024 * 1024, mem_mb * 1024 * 1024))
    resource.setrlimit(resource.RLIMIT_CPU, (cpu_s, cpu_s + 5))
    resource.setrlimit(resource.RLIMIT_FSIZE, (fsize_mb * 1024 * 1024, fsize_mb * 1024 * 1024))
    resource.setrlimit(resource.RLIMIT_NOFILE, (256, 256))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    os.setsid()


def _write_json(path: str, data: dict) -> None:
    Path(path).write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


def main(argv: list[str]) -> int:
    from .base import DocumentError, Edit
    from .registry import get_adapter

    cmd, fmt = argv[0], argv[1]
    adapter = get_adapter(fmt)
    if adapter is None:
        print(json.dumps({"error": "Format non pris en charge."}), file=sys.stderr)
        return 3
    try:
        if cmd == "extract":
            ex = adapter.extract(Path(argv[2]))
            _write_json(argv[3], ex.to_dict())
        elif cmd == "apply":
            src, seg_path, edits_path, out, report = argv[2:7]
            segments = {s["id"]: s for s in json.loads(Path(seg_path).read_text(encoding="utf-8"))["segments"]}
            raw = json.loads(Path(edits_path).read_text(encoding="utf-8"))
            edits = {sid: [Edit(**e) for e in lst] for sid, lst in raw.items()}
            rep = adapter.apply(Path(src), edits, Path(out), segments)
            adapter.verify(Path(out))
            _write_json(report, rep.to_dict())
        else:
            return 2
    except DocumentError as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 4
    except MemoryError:
        print(json.dumps({"error": "Mémoire insuffisante pour traiter ce document."}), file=sys.stderr)
        return 5
    except Exception as exc:  # noqa: BLE001
        # Le type d'exception est indiqué ; jamais le contenu du document.
        print(json.dumps({"error": f"Document illisible ou non conforme ({type(exc).__name__})."},
                         ensure_ascii=False), file=sys.stderr)
        return 6
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
