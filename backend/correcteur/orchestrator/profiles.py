"""Profils de correction.

Un profil fixe les catégories actives, le niveau d'exigence stylistique, les
options transmises à chaque moteur et les filtres propres au contexte.
Les profils prédéfinis sont en lecture seule ; le profil « personnalisé » part du
profil standard et applique les surcharges envoyées par l'utilisateur.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from ..models import Category

ALL = frozenset(Category)


@dataclass(frozen=True)
class Profile:
    id: str
    label: str
    description: str
    categories: frozenset[Category] = ALL
    # Sous-catégories de style conservées (None = toutes).
    style_subcategories: frozenset[str] | None = None
    picky: bool = False
    spelling_variant: str = "toutes"
    gl_options: dict[str, bool] = field(default_factory=dict)
    lt_disabled_rules: tuple[str, ...] = ()
    lt_enabled_rules: tuple[str, ...] = ()
    lt_disabled_categories: tuple[str, ...] = ()
    technical_filter: bool = False
    dictionaries: tuple[str, ...] = ()

    def as_dict(self) -> dict:
        return {
            "id": self.id,
            "label": self.label,
            "description": self.description,
            "categories": sorted(c.value for c in self.categories),
            "style_subcategories": sorted(self.style_subcategories) if self.style_subcategories is not None else None,
            "picky": self.picky,
            "spelling_variant": self.spelling_variant,
            "technical_filter": self.technical_filter,
            "dictionaries": list(self.dictionaries),
        }


# Règles LanguageTool redondantes avec Grammalecte ou trop bruyantes hors contexte.
# Chaque désactivation est justifiée dans docs/BENCHMARKS.md (corpus de développement).
_LT_BASE_DISABLED = (
    "APOS_TYP",            # apostrophe droite : traitée par l'option « apos » de Grammalecte
    "FRENCH_WHITESPACE_STRICT",
)

_LIGHT_STYLE = frozenset({
    "Pléonasmes", "Tours critiqués", "Registre familier ou critiqué", "Anglicismes", "Anglicismes et calques",
})

_GL_BASE = {"apos": False, "eepi": False, "ocr": False, "mapos": False, "liga": False,
            "neg": False, "redon1": False, "redon2": False, "mc": False, "poncfin": False,
            "idrule": False, "html": False, "latex": False, "md": True}

PROFILES: dict[str, Profile] = {}


def _add(p: Profile) -> None:
    PROFILES[p.id] = p


_add(Profile(
    "standard", "Standard",
    "Orthographe, grammaire, conjugaison et typographie, avec quelques suggestions de style courantes.",
    style_subcategories=_LIGHT_STYLE,
    gl_options=_GL_BASE,
    lt_disabled_rules=_LT_BASE_DISABLED,
))
_add(Profile(
    "administratif", "Administratif",
    "Pour les courriers, notes et actes : typographie française complète, majuscules des institutions, "
    "terminologie recommandée et anglicismes signalés.",
    style_subcategories=_LIGHT_STYLE | {"Répétitions"},
    gl_options={**_GL_BASE, "minis": True, "redon2": True},
    lt_disabled_rules=_LT_BASE_DISABLED,
    dictionaries=("administratif", "termes-recommandes"),
))
_add(Profile(
    "scientifique", "Scientifique",
    "Ignore les acronymes, unités, identifiants, références bibliographiques et notations techniques.",
    style_subcategories=frozenset({"Pléonasmes", "Tours critiqués"}),
    gl_options={**_GL_BASE, "chim": True},
    lt_disabled_rules=_LT_BASE_DISABLED + ("UPPERCASE_SENTENCE_START",),
    technical_filter=True,
    dictionaries=("scientifique", "informatique"),
))
_add(Profile(
    "professionnel", "Professionnel",
    "Courriels et documents de travail : erreurs et anglicismes, sans exigence typographique avancée.",
    style_subcategories=_LIGHT_STYLE,
    gl_options={**_GL_BASE, "nbsp": False, "unit": False, "num": False},
    lt_disabled_rules=_LT_BASE_DISABLED + ("FRENCH_WHITESPACE",),
    dictionaries=("informatique", "termes-recommandes"),
))
_add(Profile(
    "academique", "Académique",
    "Exigence élevée : registre soutenu, négation complète, répétitions et tournures critiquées.",
    picky=True,
    gl_options={**_GL_BASE, "neg": True, "redon1": True, "redon2": True},
    lt_disabled_rules=_LT_BASE_DISABLED,
))
_add(Profile(
    "web", "Rédaction web",
    "Textes publiés en ligne : lisibilité, phrases longues et répétitions ; typographie allégée.",
    style_subcategories=_LIGHT_STYLE | {"Répétitions", "Phrases longues", "Style"},
    gl_options={**_GL_BASE, "nbsp": False, "redon2": True},
    lt_disabled_rules=_LT_BASE_DISABLED + ("FRENCH_WHITESPACE",),
    lt_enabled_rules=("TOO_LONG_SENTENCE",),
))
_add(Profile(
    "orthographe", "Orthographe uniquement",
    "Seules les fautes d’orthographe sont signalées.",
    categories=frozenset({Category.ORTHOGRAPHE}),
    gl_options=_GL_BASE,
    lt_disabled_rules=_LT_BASE_DISABLED,
))
_add(Profile(
    "approfondie", "Correction approfondie",
    "Toutes les règles disponibles, y compris les plus pointilleuses. Davantage de signalements à examiner.",
    picky=True,
    gl_options={**_GL_BASE, "apos": True, "neg": True, "redon1": True, "redon2": True, "mc": True,
                "poncfin": True, "eepi": True},
    lt_disabled_rules=("FRENCH_WHITESPACE_STRICT",),
))


def get_profile(profile_id: str) -> Profile:
    return PROFILES.get(profile_id, PROFILES["standard"])


_add(Profile(
    "personnalise", "Personnalisé",
    "Part du profil standard ; règles, catégories et dictionnaires ajustés dans vos paramètres.",
    style_subcategories=_LIGHT_STYLE,
    gl_options=_GL_BASE,
    lt_disabled_rules=_LT_BASE_DISABLED,
))
