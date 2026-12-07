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


def plan_edits(edits: list[Edit], length: int) -> tuple[list[Edit], list[dict]]:
    """Sélectionne les modifications applicables à un texte de ``length`` caractères.

    Renvoie (modifications retenues, de la fin vers le début ; modifications écartées avec motif).
    Règles, appliquées dans l'ordre des décisions reçues (la première l'emporte) :

    - position hors du texte ou fin avant le début : écartée ;
    - doublon exact (mêmes bornes, même remplacement) : écarté ;
    - deux remplacements dont les passages se recouvrent : le second est écarté ;
    - insertion (passage vide) placée **à l'intérieur** d'un passage remplacé : écartée ;
    - deux insertions au même endroit : la seconde est écartée (l'ordre du résultat serait
      arbitraire, et deux insertions identiques doubleraient le signe inséré).

    Une insertion au bord d'un passage remplacé (juste avant ou juste après) est compatible.
    """
    kept: list[Edit] = []
    skipped: list[dict] = []
    for e in edits:
        if not (0 <= e.start <= e.end <= length):
            skipped.append({"suggestion_id": e.suggestion_id, "reason": "position invalide"})
            continue
        reason = None
        for k in kept:
            if (k.start, k.end, k.replacement) == (e.start, e.end, e.replacement):
                reason = "doublon"
            elif e.start == e.end and k.start == k.end:
                reason = "chevauchement" if e.start == k.start else None
            elif e.start == e.end:
                reason = "chevauchement" if k.start < e.start < k.end else None
            elif k.start == k.end:
                reason = "chevauchement" if e.start < k.start < e.end else None
            else:
                reason = "chevauchement" if e.start < k.end and k.start < e.end else None
            if reason:
                break
        if reason:
            skipped.append({"suggestion_id": e.suggestion_id, "reason": reason})
        else:
            kept.append(e)
    # De la fin vers le début ; à position égale, le remplacement (end > start) avant l'insertion,
    # afin que l'insertion placée au début d'un passage remplacé reste devant lui.
    kept.sort(key=lambda e: (e.start, e.end), reverse=True)
    return kept, skipped


def apply_edits_to_string(text: str, edits: list[Edit]) -> tuple[str, list[str], list[dict]]:
    """Applique les modifications compatibles (voir ``plan_edits``), de la fin vers le début."""
    kept, skipped = plan_edits(edits, len(text))
    applied = []
    for e in kept:
        text = text[:e.start] + e.replacement + text[e.end:]
        applied.append(e.suggestion_id)
    return text, applied, skipped
