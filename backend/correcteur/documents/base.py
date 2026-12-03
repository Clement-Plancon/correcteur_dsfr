"""Interface commune des adaptateurs documentaires.

Un adaptateur sait, pour un format donné :
1. reconnaître le format réel d'un fichier (signature, structure) ;
2. le valider et signaler les risques (macros, signatures, liens externes) ;
3. extraire les segments textuels avec leur localisation ;
4. réinjecter des corrections ciblées dans une copie du fichier ;
5. vérifier que le fichier produit se rouvre.

Les adaptateurs s'exécutent toujours dans un sous-processus isolé
(voir ``sandbox.py``), jamais dans le processus de l'API.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from pathlib import Path


class DocumentError(Exception):
    """Erreur présentable à l'utilisateur (message en français, sans contenu du document)."""


@dataclass
class Segment:
    id: str
    text: str
    label: str
    group: str
    group_label: str
    editable: bool = True
    kind: str = "paragraphe"
    page: int | None = None
    # Boîtes englobantes optionnelles (PDF, images) : [x0, y0, x1, y1] en points, par caractère ou par mot.
    boxes: list | None = None
    meta: dict = field(default_factory=dict)


@dataclass
class Warning_:
    code: str
    message: str
    level: str = "avertissement"  # information, avertissement, bloquant


@dataclass
class Extraction:
    segments: list[Segment]
    warnings: list[Warning_] = field(default_factory=list)
    meta: dict = field(default_factory=dict)
    not_analyzed: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "segments": [asdict(s) for s in self.segments],
            "warnings": [asdict(w) for w in self.warnings],
            "meta": self.meta,
            "not_analyzed": self.not_analyzed,
        }


@dataclass
class Edit:
    start: int
    end: int
    replacement: str
    suggestion_id: str = ""


@dataclass
class ApplyReport:
    applied: list[str] = field(default_factory=list)
    skipped: list[dict] = field(default_factory=list)  # {suggestion_id, reason}
    warnings: list[Warning_] = field(default_factory=list)
    output_name: str = ""
    output_mime: str = "application/octet-stream"

    def to_dict(self) -> dict:
        return {
            "applied": self.applied,
            "skipped": self.skipped,
            "warnings": [asdict(w) for w in self.warnings],
            "output_name": self.output_name,
            "output_mime": self.output_mime,
        }


class Adapter:
    format_id: str = ""
    label: str = ""
    extensions: tuple[str, ...] = ()
    mime: str = "application/octet-stream"
    reinjection: bool = False
    limitations: tuple[str, ...] = ()

    def describe(self) -> dict:
        return {
            "id": self.format_id, "label": self.label, "extensions": list(self.extensions),
            "reinjection": self.reinjection, "limitations": list(self.limitations),
        }

    def detect(self, path: Path, head: bytes) -> bool:
        raise NotImplementedError

    def extract(self, path: Path) -> Extraction:
        raise NotImplementedError

    def apply(self, path: Path, edits: dict[str, list[Edit]], out: Path, segments: dict[str, dict]) -> ApplyReport:
        raise DocumentError("La réinjection des corrections n’est pas prise en charge pour ce format.")

    def verify(self, out: Path) -> None:
        """Rouvre le fichier produit ; lève DocumentError s'il est invalide."""
        self.extract(out)


def apply_edits_to_string(text: str, edits: list[Edit]) -> tuple[str, list[str], list[dict]]:
    """Applique des modifications non chevauchantes, de la fin vers le début."""
    applied, skipped = [], []
    last_start = len(text) + 1
    for e in sorted(edits, key=lambda e: (e.start, e.end), reverse=True):
        if not (0 <= e.start <= e.end <= len(text)) or e.end > last_start:
            skipped.append({"suggestion_id": e.suggestion_id, "reason": "chevauchement ou position invalide"})
            continue
        text = text[:e.start] + e.replacement + text[e.end:]
        last_start = e.start
        applied.append(e.suggestion_id)
    return text, applied, skipped
