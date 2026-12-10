"""Règles complémentaires du correcteur (source « regles »).

Erreurs fréquentes qu'aucun des deux moteurs ne signale, relevées sur le corpus de
développement (evaluation/corpus/dev) puis généralisées. Chaque règle vise une
précision très élevée : un motif étroit, des exceptions explicites, et aucune règle
qui dépende d'une analyse morphologique incertaine. Les messages et explications sont
rédigés pour le projet.

R1  Pluriel des noms composés dont les deux éléments varient (« chou-fleurs »).
R2  « aucuns », « aucunes » devant un nom ordinaire (« aucunes remarques »).
R3  « pallier à » : pallier est transitif direct.
R4  Négation sans « ne » après « on » ou « il y a » (« On a jamais vu »).
R5  « Quelque que soit » → « Quel que soit ».
R6  Abréviation anglaise « Mr » devant un nom → « M. ».
R7  Ordre des pronoms à l'impératif (« Donne-moi-le » → « Donne-le-moi »).
R8  Participe passé invariable des verbes pronominaux sans complément direct
    (« ils se sont parlés », « elle s'est permise de »).
R9  « se rappeler de » suivi d'un nom.
R10 Pronom relatif : « que » au lieu de « dont » (« l'outil que vous aurez besoin »)
    et « dont » au lieu de « que » (« le document dont vous m'avez remis »).
R11 « tout » adverbe devant un adjectif féminin pluriel commençant par une consonne
    (« elles sont tout surprises » → « toutes »).
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterator

from ..models import Category, Kind, Severity, Source
from .categories import Classification
from .merge import Candidate

ENGINE = "regles"
APOS = "[’']"
W = r"[A-Za-zÀ-ÖØ-öø-ÿŒœ]"


def _cls(cat: Category, sub: str) -> Classification:
    sev = Severity.AVERTISSEMENT if cat == Category.TYPOGRAPHIE else Severity.ERREUR
    return Classification(cat, sub, Kind.ERREUR, sev)


def _case(src: str, repl: str) -> str:
    return repl[:1].upper() + repl[1:] if src[:1].isupper() else repl


# --- R1 : noms composés ------------------------------------------------------------
# Singulier → pluriel correct. Les deux éléments variables prennent la marque du pluriel.
COMPOSES = {
    "chou-fleur": "choux-fleurs", "coffre-fort": "coffres-forts", "belle-sœur": "belles-sœurs",
    "beau-frère": "beaux-frères", "belle-mère": "belles-mères", "beau-père": "beaux-pères",
    "belle-fille": "belles-filles", "beau-fils": "beaux-fils", "petit-fils": "petits-fils",
    "petite-fille": "petites-filles", "petit-enfant": "petits-enfants", "grand-père": "grands-pères",
    "wagon-lit": "wagons-lits", "wagon-restaurant": "wagons-restaurants", "chef-lieu": "chefs-lieux",
    "oiseau-mouche": "oiseaux-mouches", "bateau-mouche": "bateaux-mouches", "procès-verbal": "procès-verbaux",
    "chou-rave": "choux-raves", "plate-bande": "plates-bandes",
    "porte-fenêtre": "portes-fenêtres", "cerf-volant": "cerfs-volants",
    "sourd-muet": "sourds-muets", "bain-marie": "bains-marie", "arc-en-ciel": "arcs-en-ciel",
    "chef-d’œuvre": "chefs-d’œuvre", "compte rendu": "comptes rendus", "compte-rendu": "comptes rendus",
    "rouge-gorge": "rouges-gorges", "basse-cour": "basses-cours",
    "longue-vue": "longues-vues", "sage-femme": "sages-femmes",
}


def _compose_fautifs() -> dict[str, str]:
    out: dict[str, str] = {}
    for sing, plur in COMPOSES.items():
        sep = "-" if "-" in sing else " "
        parts = sing.split(sep)
        pparts = plur.replace(" ", "-").split("-") if sep == "-" else plur.split(" ")
        if len(parts) != 2 or len(pparts) < 2:
            continue
        # Seul le dernier élément au pluriel (« chou-fleurs ») ou seul le premier (« choux-fleur »).
        for wrong in (f"{parts[0]}{sep}{pparts[-1]}", f"{pparts[0]}{sep}{parts[1]}"):
            if wrong != plur and wrong != sing:
                out[wrong] = plur
        if sing == "compte-rendu":
            out["compte-rendus"] = plur
            out["comptes-rendus"] = plur
    return out


_FAUTIFS = _compose_fautifs()
_R1 = re.compile(r"(?<![\w-])(" + "|".join(sorted((re.escape(k) for k in _FAUTIFS), key=len, reverse=True))
                 + r")(?![\w-])", re.IGNORECASE)


def r1(text: str) -> Iterator[tuple[int, int, list[str], str]]:
    for m in _R1.finditer(text):
        plur = _FAUTIFS[m.group(1).lower()]
        yield m.start(), m.end(), [_case(m.group(1), plur)], (
            "Dans ce nom composé, les deux éléments prennent la marque du pluriel.")


# --- R2 : aucuns, aucunes ----------------------------------------------------------
_PLURALIA = {"frais", "gens", "funérailles", "mœurs", "honoraires", "obsèques", "ténèbres", "archives",
             "alentours", "environs", "fiançailles", "vivres", "pourparlers", "agissements", "arrhes",
             "condoléances", "décombres", "intempéries", "représailles", "victuailles", "armoiries"}
_R2 = re.compile(r"\b([Aa]ucun(e?)s) (" + W + r"+?)(s|x)\b")


def r2(text: str) -> Iterator[tuple[int, int, list[str], str]]:
    for m in _R2.finditer(text):
        noun = m.group(3) + m.group(4)
        if noun.lower() in _PLURALIA or len(m.group(3)) < 3 or re.search(r"\b[dD]" + APOS + r"$", text[max(0, m.start() - 3):m.start()]):
            continue
        repl = f"{m.group(1)[:-1]} {m.group(3)}"
        yield m.start(), m.end(), [repl], (
            "« Aucun » s'emploie au singulier, sauf devant un nom qui n'existe qu'au pluriel (« aucuns frais »).")


# --- R3 : pallier à -----------------------------------------------------------------
_R3 = re.compile(r"\b([Pp]alli(?:er|e|es|ent|ons|ez|ait|aient|ais|ai|era|eront|erait|eraient|é|ée|és|ées|ant))"
                 r" (à la|à l" + APOS + r"|à ce|à cet|à cette|à ces|à|aux|au)(?=\s|$)")
_R3_MAP = {"à la": "la", "à ce": "ce", "à cet": "cet", "à cette": "cette", "à ces": "ces", "aux": "les", "au": "le"}


def r3(text: str) -> Iterator[tuple[int, int, list[str], str]]:
    for m in _R3.finditer(text):
        prep = m.group(2)
        if prep.startswith("à l") and prep[-1] in "’'":
            repl = f"{m.group(1)} l{prep[-1]}"
            end = m.end()
        elif prep == "à":
            repl, end = m.group(1), m.end(2) + (1 if text[m.end(2):m.end(2) + 1] == " " else 0)
            yield m.start(), end, [repl + " "], "« Pallier » se construit sans préposition : on pallie un manque."
            continue
        else:
            repl, end = f"{m.group(1)} {_R3_MAP[prep]}", m.end()
        yield m.start(), end, [repl], "« Pallier » se construit sans préposition : on pallie un manque."


# --- R4 : négation sans « ne » --------------------------------------------------------
_NEG = r"(pas|jamais|plus|rien|personne|guère)"
_R4_ON = re.compile(r"\b([Oo]n) (a|avait|aura|aurait|est|était|sera|serait|peut|pouvait|pourra|doit|devait|"
                    r"sait|savait|va|allait|fait|faisait|veut|voulait|voit|trouve) " + _NEG + r"\b")
_R4_YA = re.compile(r"\b([Ii]l) (y a|y avait|y aura|y aurait) " + _NEG + r"\b")


def r4(text: str) -> Iterator[tuple[int, int, list[str], str]]:
    msg = "À l'écrit, la négation comporte deux éléments : « ne » (ou « n’ ») et « pas », « jamais », « plus »…"
    for m in _R4_ON.finditer(text):
        if re.search(r"\b(ne|n" + APOS + r")\s*$", text[max(0, m.start() - 12):m.start()]) or (m.group(3) == "plus"
                                                                          and re.match(r"\s+(de|que|d’)", text[m.end():])):
            continue
        v = m.group(2)
        neg = f"n’{v}" if v[0] in "aeiouéè" else f"ne {v}"
        yield m.start(), m.end(2), [f"{m.group(1)} {neg}"], msg
    for m in _R4_YA.finditer(text):
        if m.group(3) == "plus" and re.match(r"\s+(de|que|d’)", text[m.end():]):
            continue
        yield m.start(), m.end(2), [f"{m.group(1)} n’{m.group(2)}"], msg


# --- R5 : quelque que ------------------------------------------------------------------
_R5 = re.compile(r"\b([Qq]uelques?) que (soi(?:t|ent)|f[uû](?:t|ssent)|puisse(?:nt)? être) (\w+)")


def r5(text: str) -> Iterator[tuple[int, int, list[str], str]]:
    for m in _R5.finditer(text):
        det = m.group(3).lower()
        plural = m.group(2).endswith("ent")
        fem = det in {"la", "une", "cette", "ma", "ta", "sa", "notre", "votre", "leur"} or det.endswith("e")
        if det in {"les", "des", "ces", "mes", "tes", "ses", "nos", "vos", "leurs"} or plural:
            options = ["quels", "quelles"]
        else:
            options = ["quelle", "quel"] if fem and det not in {"le", "un", "ce", "cet", "mon", "ton", "son"} \
                else ["quel", "quelle"]
        yield m.start(), m.end(1), [_case(m.group(1), o) for o in options], (
            "Devant « que » suivi du verbe « être » au subjonctif, on écrit « quel » en deux mots, "
            "accordé avec le sujet : « quel que soit le temps », « quelles que soient les raisons ».")


# --- R6 : Mr ---------------------------------------------------------------------------
_R6 = re.compile(r"\bMr\.?(?= [A-ZÀ-Ö])")


def r6(text: str) -> Iterator[tuple[int, int, list[str], str]]:
    for m in _R6.finditer(text):
        yield m.start(), m.end(), ["M."], "L’abréviation française de « Monsieur » est « M. » (« Mr » est anglaise)."


# --- R7 : impératif et pronoms -----------------------------------------------------------
_R7 = re.compile(r"\b(" + W + r"+)-(moi|toi|nous|vous|lui|leur)-(le|la|les)\b")


def r7(text: str) -> Iterator[tuple[int, int, list[str], str]]:
    for m in _R7.finditer(text):
        yield m.start(2), m.end(3), [f"{m.group(3)}-{m.group(2)}"], (
            "À l’impératif affirmatif, le complément direct (le, la, les) précède le complément indirect : "
            "« donne-le-moi », « dites-le-lui ».")


# --- R8 : participes des pronominaux sans complément direct ------------------------------
_ETRE = (r"(suis|es|est|sommes|êtes|sont|étais|était|étions|étiez|étaient|serai|seras|sera|serons|serez|"
         r"seront|serais|serait|serions|seriez|seraient|sois|soit|soyons|soyez|soient|fut|furent|être|étant)")
_INVARIABLES = {
    "parl": "parlé", "téléphon": "téléphoné", "succéd": "succédé", "ressembl": "ressemblé", "nu": "nui",
    "sour": "souri", "ment": "menti", "suff": "suffi", "répond": "répondu", "demand": "demandé",
    "écr": "écrit", "d": "dit", "pl": "plu", "permi": "permis", "sur": "survécu",
}
_R8 = re.compile(r"\b(s" + APOS + r"|se |me |m" + APOS + r"|te |t" + APOS + r"|nous |vous )" + _ETRE +
                 r" (parlé(?:e|s|es)|téléphoné(?:e|s|es)|succédé(?:e|s|es)|ressemblé(?:e|s|es)|nui(?:e|s|es)|"
                 r"souri(?:e|s|es)|menti(?:e|s|es)|suffi(?:e|s|es)|répondu(?:e|s|es)|demandé(?:e|s|es)|"
                 r"écrite?s?|plue?s?|permise?s?)\b(?!-)")


def _base_ppas(word: str) -> str:
    w = word.lower()
    for suf in ("es", "e", "s"):
        if w.endswith(suf):
            cand = w[: -len(suf)]
            if cand in {"parlé", "téléphoné", "succédé", "ressemblé", "nui", "souri", "menti", "suffi",
                        "répondu", "demandé", "écrit", "plu", "permis"}:
                return cand
    return w


_INVARIABLE_BASES = {"parlé", "téléphoné", "succédé", "ressemblé", "nui", "souri", "menti", "suffi", "répondu", "plu"}
_PRONOMINAL_ETRE = re.compile(r"\b(?:s" + APOS + r"|se |me |m" + APOS + r"|te |t" + APOS + r"|nous |vous )" + _ETRE + r" $",
                              re.IGNORECASE)


def invariable_participle(text: str, start: int, end: int, replacements: list[str]) -> bool:
    """Vrai si text[start:end] est le participe invariable d'un verbe pronominal à complément indirect
    (« ils se sont parlé ») et que les propositions n'en sont que des formes accordées."""
    word = text[start:end].lower()
    if word not in _INVARIABLE_BASES or not _PRONOMINAL_ETRE.search(text[max(0, start - 30):start]):
        return False
    return bool(replacements) and all(_base_ppas(r) == word and r.lower() != word for r in replacements)


def r8(text: str) -> Iterator[tuple[int, int, list[str], str]]:
    for m in _R8.finditer(text):
        word = m.group(3)
        base = _base_ppas(word)
        if base == word.lower() or (base == "permis" and word.lower() == "permis"):
            continue
        after = text[m.end():m.end() + 4]
        before = text[max(0, m.start() - 60):m.start()]
        if base == "permis" and not re.match(r" (de|d" + APOS + ")", after):
            continue  # « les libertés qu’ils se sont permises » : COD placé avant
        if base in {"écrit", "demandé", "permis"} and re.search(r"\b(que|qu" + APOS + r")\s*\w*\s*$", before):
            continue  # complément direct placé avant (« les lettres qu’elles se sont écrites »)
        yield m.start(3), m.end(3), [base], (
            "Le participe passé de ce verbe pronominal reste invariable : le pronom « se » y est complément "
            "indirect (on parle à quelqu’un, on se permet de…).")


# --- R9 : se rappeler de ----------------------------------------------------------------
_R9 = re.compile(r"\b((?:[Jj]e me|[Tt]u te|se|[Nn]ous nous|[Vv]ous vous) rappel(?:le|les|lent|ons|ez|ais|ait|aient|lerai|lera|leront|é|ée|és|ées)"
                 r"|(?:m|t|s)" + APOS + r"en rappel\w*)"
                 r" (de (?:cette|ce|cet|ces|la|le|les|mon|ma|mes|ton|ta|tes|son|sa|ses|notre|nos|votre|vos|leur|leurs)"
                 r"|du|des|de l" + APOS + r")(?=[ \w])")


def r9(text: str) -> Iterator[tuple[int, int, list[str], str]]:
    for m in _R9.finditer(text):
        if "en rappel" in m.group(1):
            continue
        prep = m.group(2)
        repl = {"du": "le", "des": "les"}.get(prep, prep[3:] if prep.startswith("de ") else "l’")
        yield m.start(2), m.end(2), [repl], (
            "On se rappelle quelque chose (sans « de ») ; on se souvient de quelque chose.")


# --- R10 : que / dont ---------------------------------------------------------------------
_SUJ = r"(?:je|j" + APOS + r"|tu|il|elle|on|nous|vous|ils|elles)"
_AVOIR = r"(?:ai|as|a|avons|avez|ont|avais|avait|avions|aviez|avaient|aurai|auras|aura|aurons|aurez|auront)"
_R10A = re.compile(r"\b(que|qu" + APOS + r") ?(" + _SUJ + r" ?(?:" + _AVOIR + r"|aurais|aurait|aurions|auriez|"
                   r"auraient) (?:besoin|envie|peur|honte))(?=\s*[,.;:!?)]|\s*$)")
_R10B = re.compile(r"\b(que|qu" + APOS + r") ?(" + _SUJ + r" ?(?:vous |nous |te |me |lui |leur |t" + APOS + r"|m"
                   + APOS + r")?" + _AVOIR + r" parlé)(?= ?[,.;:!?)]| hier| ce matin| la semaine| tout à l)")
_R10C = re.compile(r"\b(dont) (" + _SUJ + r" ?(?:vous |nous |te |me |lui |leur |t" + APOS + r"|m" + APOS + r")?"
                   + _AVOIR + r" (?:envoyé|remis|donné|transmis|adressé|communiqué|fourni|montré|présenté|"
                   r"proposé|reçu|lu|vu|signé|rédigé|acheté|choisi))(?=\s*[,.;:!?)]|\s*$| hier| ce matin| la semaine)")


_R10_ANTECEDENT = re.compile(r"(?:\b(?:ce|celui|celle|ceux|celles|chose|choses|seul|seule)|"
                             r"\b(?:le|la|les|l" + APOS + r"|un|une|des|du|ce|cet|cette|ces|mon|ma|mes|son|sa|ses|"
                             r"notre|nos|votre|vos|leur|leurs) ?" + W + r"+) $", re.IGNORECASE)


def r10(text: str) -> Iterator[tuple[int, int, list[str], str]]:
    for rx in (_R10A, _R10B):
        for m in rx.finditer(text):
            if not _R10_ANTECEDENT.search(text[max(0, m.start() - 40):m.start()]):
                continue  # « que » conjonction (« je crois que j’ai peur »)
            yield m.start(1), m.end(1), ["dont"], (
                "Le verbe se construit avec « de » (avoir besoin de, parler de) : le pronom relatif est « dont ».")
    for m in _R10C.finditer(text):
        yield m.start(1), m.end(1), ["que"], (
            "Le verbe a un complément direct (envoyer quelque chose) : le pronom relatif est « que ».")


# --- R11 : tout devant adjectif féminin pluriel -------------------------------------------
_R11 = re.compile(r"\b(?:[Ee]lles|[Ee]lles ne) (sont|étaient|seront|restent|semblent|paraissent|demeurent|sembla(?:ient)?) (tout) "
                  r"([b-df-hj-np-tv-zç]" + W + r"+(?:ées|ies|ues|es))\b")
_R11_EXCL = {"des", "les", "ces", "mes", "tes", "ses", "nos", "vos", "leurs", "deux", "trois", "toutes"}


def r11(text: str) -> Iterator[tuple[int, int, list[str], str]]:
    for m in _R11.finditer(text):
        if m.group(3).lower() in _R11_EXCL:
            continue
        yield m.start(2), m.end(2), ["toutes"], (
            "« Tout » adverbe s’accorde devant un adjectif féminin commençant par une consonne ou un h aspiré : "
            "« elles sont toutes surprises ».")


RULES: list[tuple[str, Category, str, Callable[[str], Iterator[tuple[int, int, list[str], str]]]]] = [
    ("R1_COMPOSES", Category.GRAMMAIRE, "Accords en genre et en nombre", r1),
    ("R2_AUCUN", Category.GRAMMAIRE, "Accords en genre et en nombre", r2),
    ("R3_PALLIER", Category.GRAMMAIRE, "Grammaire", r3),
    ("R4_NEGATION", Category.GRAMMAIRE, "Négation", r4),
    ("R5_QUEL_QUE", Category.GRAMMAIRE, "Grammaire", r5),
    ("R6_MONSIEUR", Category.TYPOGRAPHIE, "Abréviations", r6),
    ("R7_IMPERATIF", Category.GRAMMAIRE, "Grammaire", r7),
    ("R8_PRONOMINAUX", Category.CONJUGAISON, "Participes passés", r8),
    ("R9_RAPPELER", Category.GRAMMAIRE, "Grammaire", r9),
    ("R10_RELATIF", Category.GRAMMAIRE, "Grammaire", r10),
    ("R11_TOUT", Category.GRAMMAIRE, "Accords en genre et en nombre", r11),
]


def scan(text: str) -> list[Candidate]:
    out: list[Candidate] = []
    for rule_id, cat, sub, fn in RULES:
        for start, end, repls, msg in fn(text):
            out.append(Candidate(
                start=start, end=end, original=text[start:end], replacements=repls,
                cls=_cls(cat, sub), message=msg,
                sources=[Source(engine=ENGINE, rule_id=rule_id, engine_category=sub, message=msg,
                                replacements=repls)],
                rule_id=f"{ENGINE}:{rule_id}",
            ))
    return out
