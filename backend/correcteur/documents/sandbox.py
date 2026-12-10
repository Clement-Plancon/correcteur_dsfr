"""Exécution isolée des adaptateurs documentaires.

Ce module est lancé dans un sous-processus distinct de l'API, avec des limites de
ressources (mémoire, temps CPU, taille des fichiers écrits, descripteurs, processus),
sans variables d'environnement héritées et dans le répertoire de la tâche, puis
confiné par Landlock (``confinement.py``) : accès aux fichiers limité au code et au
répertoire de la tâche, aucune connexion TCP, aucun signal vers l'extérieur.

Usage :
  python -m correcteur.documents.sandbox extract <format> <entrée> <sortie.json>
  python -m correcteur.documents.sandbox apply <format> <entrée> <segments.json> <edits.json> <sortie> <rapport.json> [mode]
  python -m correcteur.documents.sandbox zones <format> <aperçu.pdf> <segments.json> <sortie.json>
"""

from __future__ import annotations

import json
import os
import resource
import sys
from pathlib import Path


def limit_resources(mem_mb: int, cpu_s: int, fsize_mb: int, new_session: bool = True) -> None:
    """Limites du processus courant : appelé au début du sous-processus (variable SANDBOX_LIMITES),
    avant toute lecture du document. Pas de preexec_fn : il n'est pas sûr dans l'API, qui utilise
    des fils d'exécution (interblocage possible entre fork et exec)."""
    resource.setrlimit(resource.RLIMIT_AS, (mem_mb * 1024 * 1024, mem_mb * 1024 * 1024))
    resource.setrlimit(resource.RLIMIT_CPU, (cpu_s, cpu_s + 5))
    resource.setrlimit(resource.RLIMIT_FSIZE, (fsize_mb * 1024 * 1024, fsize_mb * 1024 * 1024))
    resource.setrlimit(resource.RLIMIT_NOFILE, (256, 256))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    if new_session:
        os.setsid()


def _write_json(path: str, data: dict) -> None:
    Path(path).write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


IMAGE_TEXT_FORMATS = {"docx", "pptx", "xlsx", "odt", "odp", "ods"}


def main(argv: list[str]) -> int:
    # Confinement avant toute lecture du document : seul le répertoire de la tâche (répertoire
    # courant) reste accessible en écriture ; aucune connexion réseau (voir confinement.py).
    from .confinement import apply_from_env

    if lim := os.environ.get("SANDBOX_LIMITES"):  # mémoire Mo, processeur s, taille de fichier Mo
        mem, cpu, fsize = (int(x) for x in lim.split(","))
        limit_resources(mem, cpu, fsize, new_session=False)  # session créée par l'API (start_new_session)
    if apply_from_env(os.getcwd()) == 0 and os.environ.get("SANDBOX_CONFINEMENT") == "requis":
        return 7
    from .base import DocumentError, Edit
    from .registry import get_adapter

    cmd, fmt = argv[0], argv[1]
    if cmd == "zones":  # aperçu : segments du document retrouvés dans son rendu PDF
        from .zones import preview_zones

        try:
            segs = json.loads(Path(argv[3]).read_text(encoding="utf-8"))["segments"]
            _write_json(argv[4], preview_zones(Path(argv[2]), segs))
        except DocumentError as exc:
            print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
            return 4
        except Exception as exc:  # noqa: BLE001
            print(json.dumps({"error": f"Aperçu illisible ({type(exc).__name__})."}), file=sys.stderr)
            return 6
        return 0
    adapter = get_adapter(fmt)
    if adapter is None:
        print(json.dumps({"error": "Format non pris en charge."}), file=sys.stderr)
        return 3
    try:
        if cmd == "extract":
            ex = adapter.extract(Path(argv[2]))
            if fmt in IMAGE_TEXT_FORMATS:  # texte des images intégrées (OCR, lecture seule)
                from .image_text import add_image_text

                add_image_text(Path(argv[2]), ex)
            _write_json(argv[3], ex.to_dict())
        elif cmd == "apply":
            src, seg_path, edits_path, out, report = argv[2:7]
            segments = {s["id"]: s for s in json.loads(Path(seg_path).read_text(encoding="utf-8"))["segments"]}
            raw = json.loads(Path(edits_path).read_text(encoding="utf-8"))
            edits = {sid: [Edit(**e) for e in lst] for sid, lst in raw.items()}
            # Segments en lecture seule (texte d'une image…) : jamais transmis à l'adaptateur.
            readonly = {sid: lst for sid, lst in edits.items() if not segments.get(sid, {}).get("editable", True)}
            edits = {sid: lst for sid, lst in edits.items() if sid not in readonly}
            opts = {"mode": argv[7]} if len(argv) > 7 and argv[7] else {}
            rep = (adapter.apply(Path(src), edits, Path(out), segments, options=opts) if opts
                   else adapter.apply(Path(src), edits, Path(out), segments))
            adapter.verify(Path(out))
            rep.skipped += [{"suggestion_id": e.suggestion_id,
                             "reason": segments[sid].get("meta", {}).get("reason") or "passage en lecture seule"}
                            for sid, lst in readonly.items() for e in lst]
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
