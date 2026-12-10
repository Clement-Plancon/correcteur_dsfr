"""Unification des catégories des moteurs.

Chaque résultat brut est rangé dans une catégorie commune (orthographe, grammaire,
conjugaison, typographie, style, terminologie, autre), une sous-catégorie lisible,
une nature (erreur objective ou suggestion facultative) et une sévérité.

Les tables ci-dessous ont été établies à partir des catégories réellement
présentes dans LanguageTool 6.6 (grammar.xml, style.xml, règles Java) et des
types d'erreurs de Grammalecte 2.3 (gc_options.py).
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from ..models import Category, Kind, Severity

C, K, S = Category, Kind, Severity


@dataclass(frozen=True)
class Classification:
    category: Category
    subcategory: str
    kind: Kind
    severity: Severity


def _cls(cat: Category, sub: str, kind: Kind = K.ERREUR, sev: Severity | None = None) -> Classification:
    if sev is None:
        sev = {
            C.ORTHOGRAPHE: S.ERREUR, C.GRAMMAIRE: S.ERREUR, C.CONJUGAISON: S.ERREUR,
            C.TYPOGRAPHIE: S.AVERTISSEMENT, C.STYLE: S.INFORMATION,
            C.TERMINOLOGIE: S.AVERTISSEMENT, C.AUTRE: S.AVERTISSEMENT,
        }[cat]
        if kind == K.SUGGESTION and sev == S.ERREUR:
            sev = S.AVERTISSEMENT
    return Classification(cat, sub, kind, sev)


# --- Grammalecte : champ sType -------------------------------------------------
GRAMMALECTE_TYPES: dict[str, Classification] = {
    "spell": _cls(C.ORTHOGRAPHE, "Mot inconnu"),
    "typo": _cls(C.TYPOGRAPHIE, "Signes typographiques"),
    "apos": _cls(C.TYPOGRAPHIE, "Apostrophe typographique", K.SUGGESTION, S.INFORMATION),
    "eepi": _cls(C.TYPOGRAPHIE, "Écriture inclusive", K.SUGGESTION, S.INFORMATION),
    "esp": _cls(C.TYPOGRAPHIE, "Espaces"),
    "tab": _cls(C.TYPOGRAPHIE, "Espaces"),
    "nbsp": _cls(C.TYPOGRAPHIE, "Espaces insécables"),
    "nnbsp": _cls(C.TYPOGRAPHIE, "Espaces insécables"),
    "unit": _cls(C.TYPOGRAPHIE, "Unités de mesure"),
    "num": _cls(C.TYPOGRAPHIE, "Nombres"),
    "nf": _cls(C.TYPOGRAPHIE, "Normes typographiques"),
    "liga": _cls(C.TYPOGRAPHIE, "Ligatures", K.SUGGESTION, S.INFORMATION),
    "chim": _cls(C.TYPOGRAPHIE, "Formules chimiques"),
    "virg": _cls(C.TYPOGRAPHIE, "Ponctuation"),
    "poncfin": _cls(C.TYPOGRAPHIE, "Ponctuation"),
    "maj": _cls(C.ORTHOGRAPHE, "Majuscules et minuscules"),
    "minis": _cls(C.ORTHOGRAPHE, "Majuscules et minuscules"),
    "tu": _cls(C.ORTHOGRAPHE, "Traits d’union et mots composés"),
    "mc": _cls(C.ORTHOGRAPHE, "Traits d’union et mots composés"),
    "ocr": _cls(C.ORTHOGRAPHE, "Erreurs de numérisation (OCR)", K.SUGGESTION),
    "mapos": _cls(C.ORTHOGRAPHE, "Apostrophe manquante", K.SUGGESTION),
    "conf": _cls(C.ORTHOGRAPHE, "Homophones et confusions"),
    "loc": _cls(C.ORTHOGRAPHE, "Locutions"),
    "eleu": _cls(C.ORTHOGRAPHE, "Élision et euphonie"),
    "gn": _cls(C.GRAMMAIRE, "Accords en genre et en nombre"),
    "inte": _cls(C.GRAMMAIRE, "Forme interrogative"),
    "neg": _cls(C.GRAMMAIRE, "Négation", K.SUGGESTION),
    "conj": _cls(C.CONJUGAISON, "Accord du verbe avec le sujet"),
    "infi": _cls(C.CONJUGAISON, "Infinitif"),
    "ppas": _cls(C.CONJUGAISON, "Participes passés"),
    "imp": _cls(C.CONJUGAISON, "Impératif"),
    "vmode": _cls(C.CONJUGAISON, "Modes verbaux"),
    "bs": _cls(C.STYLE, "Registre familier ou critiqué", K.SUGGESTION, S.AVERTISSEMENT),
    "pleo": _cls(C.STYLE, "Pléonasmes", K.SUGGESTION),
    "redon1": _cls(C.STYLE, "Répétitions", K.SUGGESTION),
    "redon2": _cls(C.STYLE, "Répétitions", K.SUGGESTION),
    "date": _cls(C.AUTRE, "Dates invalides"),
}

# --- LanguageTool : identifiant de catégorie -------------------------------------
LANGUAGETOOL_CATEGORIES: dict[str, Classification] = {
    "TYPOS": _cls(C.ORTHOGRAPHE, "Mot inconnu"),
    "MULTITOKEN_SPELLING": _cls(C.ORTHOGRAPHE, "Mot inconnu"),
    "CASING": _cls(C.ORTHOGRAPHE, "Majuscules et minuscules"),
    "CAT_MAJUSCULES": _cls(C.ORTHOGRAPHE, "Majuscules et minuscules"),
    "CAT_HOMONYMES_PARONYMES": _cls(C.ORTHOGRAPHE, "Homophones et confusions"),
    "CONFUSED_WORDS": _cls(C.ORTHOGRAPHE, "Homophones et confusions"),
    "CAT_ELISION": _cls(C.ORTHOGRAPHE, "Élision et euphonie"),
    "CAT_MARQUES_DE_COMMERCE": _cls(C.ORTHOGRAPHE, "Noms de marques"),
    "AGREEMENT": _cls(C.GRAMMAIRE, "Accords en genre et en nombre"),
    "CAT_GRAMMAIRE": _cls(C.GRAMMAIRE, "Grammaire"),
    "GRAMMAR": _cls(C.GRAMMAIRE, "Grammaire"),
    "CAT_TYPOGRAPHIE": _cls(C.TYPOGRAPHIE, "Signes typographiques"),
    "TYPOGRAPHY": _cls(C.TYPOGRAPHIE, "Signes typographiques"),
    "PUNCTUATION": _cls(C.TYPOGRAPHIE, "Ponctuation"),
    "PONCTUATION_VIRGULE": _cls(C.TYPOGRAPHIE, "Ponctuation"),
    "PONCTUATION_POINT": _cls(C.TYPOGRAPHIE, "Ponctuation"),
    "CAT_TOURS_CRITIQUES": _cls(C.STYLE, "Tours critiqués", K.SUGGESTION, S.AVERTISSEMENT),
    "STYLE": _cls(C.STYLE, "Style", K.SUGGESTION),
    "CAT_REGLES_DE_BASE": _cls(C.STYLE, "Style", K.SUGGESTION),
    "PONCTUATION_STYLE_OS": _cls(C.STYLE, "Style", K.SUGGESTION),
    "CAT_PLEONASMES": _cls(C.STYLE, "Pléonasmes", K.SUGGESTION),
    "REDUNDANCY": _cls(C.STYLE, "Pléonasmes", K.SUGGESTION),
    "REPETITIONS_STYLE": _cls(C.STYLE, "Répétitions", K.SUGGESTION),
    "REPETITIONS": _cls(C.STYLE, "Répétitions", K.SUGGESTION),
    "CAT_REGIONALISMES": _cls(C.STYLE, "Régionalismes", K.SUGGESTION),
    "CAT_ARCHAISMES": _cls(C.STYLE, "Archaïsmes", K.SUGGESTION),
    "CAT_ANGLICISMES_FOREIGN_TERMS": _cls(C.STYLE, "Anglicismes", K.SUGGESTION),
    "CAT_CALQUES": _cls(C.STYLE, "Anglicismes et calques", K.SUGGESTION),
    "SEMANTICS": _cls(C.AUTRE, "Incohérences (dates, jours)"),
    "MISC": _cls(C.AUTRE, "Divers"),
}

# Règles LanguageTool de grammaire relevant en réalité de la conjugaison.
_LT_CONJ = re.compile(
    r"SUBJ|CONJUG|VCONJ|_VERBE$|^(JE|TU|IL|ON|ILS|NOUS|VOUS)_VERBE|SUJET_VERBE|VPPA|VINF|V_INF|INFINITIF|"
    r"IMPERATIF|_PPA|PPA_|PARTICIPE|CONFUSION_ER_E|CONFUSION_INF|R_VAVOIR|AUX_|RPERSSUJ"
)
_LT_SUBCONJ = [
    (re.compile(r"SUBJ"), "Modes verbaux"),
    (re.compile(r"VPPA|_PPA|PPA_|PARTICIPE|R_VAVOIR|CONFUSION_INF|CONFUSION_ER_E"), "Participes passés"),
    (re.compile(r"VINF|V_INF|INFINITIF"), "Infinitif"),
    (re.compile(r"IMPERATIF"), "Impératif"),
]
_LT_NEG = re.compile(r"NEG|NE_")


def classify_languagetool(category_id: str, issue_type: str, rule_id: str) -> Classification:
    if issue_type == "misspelling" or rule_id.startswith(("MORFOLOGIK", "HUNSPELL")):
        return GRAMMALECTE_TYPES["spell"]
    if rule_id in {"FRENCH_WHITESPACE", "FRENCH_WHITESPACE_STRICT"} or "WHITESPACE" in rule_id:
        return _cls(C.TYPOGRAPHIE, "Espaces insécables" if rule_id.startswith("FRENCH") else "Espaces")
    if rule_id in {"FR_REPEATEDWORDS", "FRENCH_WORD_REPEAT_RULE", "STYLE_REPEATED_WORD_RULE"}:
        if rule_id == "FRENCH_WORD_REPEAT_RULE":
            return _cls(C.ORTHOGRAPHE, "Mot répété")
        return _cls(C.STYLE, "Répétitions", K.SUGGESTION)
    if rule_id == "UPPERCASE_SENTENCE_START":
        return _cls(C.ORTHOGRAPHE, "Majuscules et minuscules")
    if rule_id in {"UNPAIRED_BRACKETS", "DOUBLE_PUNCTUATION"}:
        return _cls(C.TYPOGRAPHIE, "Ponctuation")
    if rule_id.startswith("TOO_LONG_SENTENCE"):
        return _cls(C.STYLE, "Phrases longues", K.SUGGESTION)
    if category_id in {"CAT_GRAMMAIRE", "GRAMMAR", "AGREEMENT"} and _LT_CONJ.search(rule_id):
        for rx, sub in _LT_SUBCONJ:
            if rx.search(rule_id):
                return _cls(C.CONJUGAISON, sub)
        return _cls(C.CONJUGAISON, "Accord du verbe avec le sujet")
    if category_id == "CAT_GRAMMAIRE" and _LT_NEG.search(rule_id) and "NEGATION" in rule_id:
        return _cls(C.GRAMMAIRE, "Négation")
    if category_id in LANGUAGETOOL_CATEGORIES:
        return LANGUAGETOOL_CATEGORIES[category_id]
    by_issue = {
        "typographical": _cls(C.TYPOGRAPHIE, "Signes typographiques"),
        "whitespace": _cls(C.TYPOGRAPHIE, "Espaces"),
        "grammar": _cls(C.GRAMMAIRE, "Grammaire"),
        "style": _cls(C.STYLE, "Style", K.SUGGESTION),
        "duplication": _cls(C.ORTHOGRAPHE, "Mot répété"),
        "register": _cls(C.STYLE, "Registre", K.SUGGESTION),
        "locale-violation": _cls(C.STYLE, "Régionalismes", K.SUGGESTION),
        "inconsistency": _cls(C.AUTRE, "Incohérences"),
    }
    return by_issue.get(issue_type, _cls(C.AUTRE, "Divers", K.SUGGESTION))


def classify_grammalecte(gl_type: str, rule_id: str) -> Classification:
    return GRAMMALECTE_TYPES.get(gl_type, _cls(C.AUTRE, "Divers", K.SUGGESTION))


# Explications pédagogiques courtes, par sous-catégorie. Rédigées pour le projet.
EXPLANATIONS: dict[str, str] = {
    "Mot inconnu": "Ce mot ne figure pas dans les dictionnaires actifs. Il peut s’agir d’une faute de frappe, "
                   "d’un mot mal orthographié ou d’un terme spécialisé, que vous pouvez ajouter à votre dictionnaire.",
    "Accords en genre et en nombre": "Le déterminant, le nom et l’adjectif d’un même groupe nominal s’accordent "
                                     "en genre (masculin, féminin) et en nombre (singulier, pluriel).",
    "Accord du verbe avec le sujet": "Le verbe conjugué s’accorde en personne et en nombre avec son sujet, "
                                     "même lorsque celui-ci est éloigné ou placé après le verbe.",
    "Participes passés": "Après l’auxiliaire « avoir » ou « être », on emploie le participe passé (chanté, fini), "
                         "pas l’infinitif (chanter, finir). Astuce : remplacez par un verbe du 3ᵉ groupe "
                         "(« vendu » / « vendre ») pour choisir la bonne forme.",
    "Infinitif": "Après une préposition (à, de, pour, sans…) ou un verbe conjugué, le verbe se met à l’infinitif. "
                 "Astuce : remplacez par « vendre » pour vérifier.",
    "Modes verbaux": "Certaines conjonctions ou tournures (« il faut que », « bien que », « avant que ») "
                     "imposent le subjonctif.",
    "Impératif": "À la 2ᵉ personne du singulier de l’impératif, les verbes du 1ᵉʳ groupe et quelques autres "
                 "(aller, cueillir, ouvrir…) ne prennent pas de « s » final, sauf devant « en » et « y ».",
    "Homophones et confusions": "Ces mots se prononcent de la même façon (ou presque) mais n’ont ni le même sens "
                                "ni la même nature grammaticale (a/à, ou/où, ces/ses, quand/quant…).",
    "Majuscules et minuscules": "La majuscule s’emploie en début de phrase, pour les noms propres et selon des "
                                "usages précis (institutions, peuples, sigles).",
    "Traits d’union et mots composés": "Certains mots composés s’écrivent avec un trait d’union, d’autres en un "
                                       "seul mot ou en plusieurs mots séparés.",
    "Espaces insécables": "En français, on place une espace insécable avant « : ; ! ? » et à l’intérieur des "
                          "guillemets « », pour éviter qu’un signe se retrouve seul en début de ligne.",
    "Espaces": "Les espaces doublées ou mal placées (avant une virgule, après une parenthèse ouvrante) sont "
               "à éviter.",
    "Apostrophe typographique": "La typographie française recommande l’apostrophe courbe (’) plutôt que "
                                "l’apostrophe droite ('). Ce point est facultatif.",
    "Ponctuation": "Signes de ponctuation manquants, doublés ou mal placés.",
    "Signes typographiques": "Conventions typographiques françaises (guillemets, tirets, points de suspension, "
                             "abréviations).",
    "Nombres": "Les grands nombres se séparent par tranches de trois chiffres avec une espace insécable.",
    "Unités de mesure": "Une espace insécable sépare le nombre de l’unité (10 km, 25 %).",
    "Pléonasmes": "Expression redondante : un des termes répète le sens de l’autre. Suggestion facultative.",
    "Répétitions": "Un même mot est répété à faible distance. Suggestion facultative.",
    "Anglicismes": "Un équivalent français existe et est généralement recommandé dans les écrits administratifs.",
    "Anglicismes et calques": "Tournure calquée sur l’anglais ; un équivalent français est souvent préférable.",
    "Tours critiqués": "Tournure critiquée par les ouvrages de référence (impropriété, barbarisme).",
    "Négation": "À l’écrit soutenu, la négation comporte deux éléments : « ne… pas », « ne… jamais ».",
    "Élision et euphonie": "Devant une voyelle ou un h muet, certains mots s’élident (le → l’, que → qu’).",
    "Mot répété": "Le même mot apparaît deux fois de suite.",
    "Sigle ou nom propre inconnu": "Ce mot commence par une majuscule ou est un sigle absent des dictionnaires. "
                                   "Vérifiez son orthographe ; s’il est correct, ajoutez-le à votre dictionnaire.",
    "Termes déconseillés": "Ce terme est déconseillé par un dictionnaire actif de l’instance ou par votre "
                           "dictionnaire personnel.",
    "Phrases longues": "Une phrase très longue est plus difficile à lire ; envisagez de la scinder.",
}
