"""Politique de réduction des faux positifs de la stratégie « optimisée ».

Chaque règle de cette politique est justifiée par une mesure sur le corpus de
développement (evaluation/corpus/dev) et reportée dans docs/BENCHMARKS.md.
Le corpus de test n'est jamais utilisé pour l'ajuster.

Règles :

P1 — Sigles et noms propres inconnus. Un mot absent des dictionnaires, écrit
     entièrement en majuscules (sigle) ou commençant par une majuscule hors début
     de phrase (nom propre probable), n'est plus présenté comme une faute certaine
     mais comme une suggestion « à vérifier ». Les propositions restent affichées.

P2 — Erreurs en cascade. Lorsqu'un moteur seul signale un accord ou une
     conjugaison à proximité immédiate (même phrase, moins de ``CASCADE_WINDOW``
     caractères) d'une erreur signalée par tous les moteurs, ce signalement est
     le plus souvent une conséquence de la première erreur (accord recalculé sur
     un mot mal orthographié, choix d'un autre mot à modifier). Il est retiré ;
     une nouvelle analyse après correction de la première erreur le fera
     réapparaître s'il était fondé.

P1b — Exception à P1 : un mot à majuscule inconnu reste une faute lorsque la
     première proposition en est une variante quasi certaine : seule la capitale
     initiale perd son accent (« Ecosse » → « Écosse »), ou une seule lettre
     diffère (ajout, suppression, substitution ou inversion) dans un mot d'au
     moins 7 lettres, ailleurs qu'en finale (« Student » → « Studente » : mot
     étranger probable), hors accent seul et hors marque du pluriel (« Austrarlie »
     → « Australie », « Bostwana » → « Botswana »). Mesuré sur les erreurs
     humaines réelles du corpus dev (evaluation/corpus/dev/reel_wicopaco.txt).

P1c — Mot à majuscule inconnu en début de phrase (P1 ne s'y applique pas) dont
     aucune proposition n'est à moins de 3 modifications : nom propre probable
     (« Powernext », « Azouz »), présenté comme suggestion « à vérifier ».

P5 — Mot en minuscules, sans accent, que seul Grammalecte ne connaît pas alors que
     LanguageTool a analysé le texte : mot étranger ou technique probable (« of »,
     « spoken »), sauf terminaison française (« faisez »). Présenté comme suggestion
     « à vérifier ». Mesure sur dev : 6 faux
     positifs réels en moins pour 2 erreurs synthétiques non signalées comme fautes.

P3 — Recommandations typographiques facultatives présentées comme suggestions :
     abréviation d'ordinal déjà correcte que le moteur propose de mettre en
     exposant (« XIXe » → « XIXᵉ », « 1er » → « 1ᵉʳ ») ; virgule
     conseillée avant « car » ou « mais », ou déconseillée avant « et ». Ces
     propositions restent affichées, sans être comptées comme des fautes.

P7 — Mots inconnus, analyse lexicale (moteur propre, ADR 0018) : un mot inconnu des moteurs
     formé d'un préfixe savant et d'un mot attesté (« autoconfiguration ») ou de mots attestés
     reliés par un trait d'union est une formation régulière ; un mot inconnu dont aucune
     proposition proche (au plus deux modifications) n'est un mot fréquent du lexique est
     probablement un nom propre, un terme technique ou un mot étranger. Dans les deux cas, le
     signalement devient une suggestion « à vérifier » (voir linguistique/inconnus.py).

P8 — Indices de contexte pour les mots inconnus (sans IA) : un mot inconnu n'est pas une faute
     certaine (suggestion « à vérifier », prioritaire sur P1b et P1c) lorsque (a) il contient un
     chiffre, une lettre hors de l'alphabet latin ou un possessif anglais (« yong3 », « 五 »,
     « Disney’s ») ; (b) écrit avec une capitale, il figure au moins deux fois à l'identique dans
     le texte (nom propre cohérent : « Menthon ») ; (c) capitalisé, il suit un mot capitalisé ou
     une particule de nom (« de », « von »…) précédée d'un mot capitalisé (« Bernard de Menthon »,
     « Julian Hernandez ») ; (d) en minuscules avec une terminaison latine, il suit un mot
     capitalisé inconnu du lexique (binôme scientifique « Diceros bicornis »), ou en est le troisième
     terme ; (e) il suit un nom de langue (« du latin caput, capitis ») ; (f) capitalisé en tête de
     phrase, il est suivi d'un verbe conjugué (sujet sans déterminant : « Baker consacre ») ;
     (g) capitalisé, il est suivi d'un autre mot capitalisé qui n'est pas un nom commun
     (« Rolling Stones »), sauf proposition ne rétablissant que l'accent de l'initiale.

P6 — Participe passé d'un verbe pronominal à complément indirect (« ils se sont
     parlé », « elles se sont téléphoné ») : invariable. Une proposition d'accord
     faite par un moteur est retirée (règle grammaticale, voir regles.py, R8).

P9 — Cascades autour d'une erreur sûre (arbitrage à trois moteurs). Une ancre est une erreur
     confirmée par le moteur propre (le plus précis des trois, voir docs/BENCHMARKS.md), ou une
     confusion d'homophones sur un mot grammatical (« on », « ces », « son »…) confirmée par deux
     moteurs. Un signalement d'accord ou de conjugaison portant sur le seul mot qui suit l'ancre
     (ou la précède, pour une ancre du moteur propre) est une conséquence de l'erreur (« Ils on
     terminé » : « terminé » → « terminait ») : il est retiré, même confirmé par LanguageTool et
     Grammalecte. Les signalements du moteur propre ne sont jamais retirés par P2 (mesure dev
     et dev2 du 2026-12-09).
"""

from __future__ import annotations

import re
import unicodedata

from ..models import Agreement, Category, Kind, Severity
from .categories import Classification
from .merge import Candidate
from .regles import invariable_participle

ENABLED = {"P1": True, "P1b": True, "P1c": True, "P2": True, "P3": True, "P5": True, "P6": True, "P7": True,
           "P8": True, "P9": True}
CASCADE_WINDOW = 25
P9_MULTI = True  # P9 s'applique aussi aux signalements confirmés par LanguageTool et Grammalecte
_SENT_END = re.compile(r"[.!?…]\s")
_UPPER = re.compile(r"^[A-ZÀ-ÖØ-Þ]{2,10}s?$")


def _sentence_start(text: str, pos: int) -> bool:
    before = text[max(0, pos - 200):pos].rstrip("   «“\"(")
    return not before or before[-1] in ".!?…\n:"


def _same_sentence(text: str, a: int, b: int) -> bool:
    lo, hi = min(a, b), max(a, b)
    return not _SENT_END.search(text, lo, hi)


def _sans_accents(s: str) -> str:
    return "".join(ch for ch in unicodedata.normalize("NFD", s) if not unicodedata.combining(ch))


_ORDINAL = re.compile(r"^(\d+|[IVXLCDM]+)(e|er|re|es|ers|res)$")
_SUPERSCRIPT = str.maketrans("ᵉʳˢ", "ers")
_COMMA_RULES = {"PLACE_DE_LA_VIRGULE", "PAS_DE_VIRGULE"}


def _damerau1(a: str, b: str) -> bool:
    """Vrai si a et b diffèrent d'une seule opération (insertion, suppression, substitution, inversion),
    ailleurs qu'en dernière position."""
    if a == b or abs(len(a) - len(b)) > 1:
        return False
    if len(a) == len(b):
        diff = [i for i in range(len(a)) if a[i] != b[i]]
        if diff and diff[-1] == len(a) - 1:
            return False
        return len(diff) == 1 or (len(diff) == 2 and diff[1] == diff[0] + 1
                                  and a[diff[0]] == b[diff[1]] and a[diff[1]] == b[diff[0]])
    short, long_ = sorted((a, b), key=len)
    i = 0
    while i < len(short) and short[i] == long_[i]:
        i += 1
    return i < len(short) and short[i:] == long_[i + 1:]


def near_certain_variant(word: str, repl: str) -> bool:
    """P1b : la proposition est une variante quasi certaine d'un mot à majuscule inconnu."""
    if not repl or " " in repl:
        return False
    if len(word) >= 2 and word[0] in "EAIOU" and repl[0] in "ÉÈÊÀÂÎÔÛ" and word[1:] == repl[1:]:
        return True
    w, r = word.lower(), repl.lower()
    if len(w) < 7 or _sans_accents(w) == _sans_accents(r):
        return False  # accent seul : graphie étrangère probable (« Fernandez » / « Fernández »)
    if w + "s" == r or r + "s" == w:
        return False
    return _damerau1(w, r)


def _lev(a: str, b: str) -> int:
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def distant_suggestions(word: str, repls: list[str]) -> bool:
    """P1c : aucune proposition n'est à moins de 3 modifications (casse et accents ignorés)."""
    w = _sans_accents(word.lower())
    return all(_lev(w, _sans_accents(r.lower())) >= 3 for r in repls[:3])


def optional_typography(text: str, c: Candidate) -> bool:
    """P3 : recommandation typographique facultative."""
    rules = {s.rule_id for s in c.sources} | {c.rule_id}
    orig = c.original
    if c.replacements and _ORDINAL.match(orig) and \
            all(r.translate(_SUPERSCRIPT) == orig for r in c.replacements if r):
        return True
    if rules & _COMMA_RULES:
        return True
    if any(r.startswith("g0__virg_virgules_manquantes") for r in rules):
        nxt = text[c.end:c.end + 6].lstrip(", ").lower()
        cur = orig.strip(", ").lower()
        return cur in {"car", "mais"} or nxt.startswith(("car ", "mais "))
    return False


_PARTICULES = {"de", "d’", "d'", "du", "des", "von", "van", "der", "den", "del", "della", "da", "di", "le", "la", "ibn",
               "ben", "mac", "o’", "o'"}
_LATIN = ("us", "is", "um", "ae", "aea", "ea", "ii", "i", "ensis", "oides", "ata", "atus", "ica", "icus", "orum",
          "arum", "acea", "ana", "ina")
_MOT_AVANT = re.compile(r"([\w’'-]+)[\s\u00a0]+$")
_MOT_APRES = re.compile(r"^[\s\u00a0]+([\w’'-]+)")
_LANGUES = re.compile(r"(?:\b(?:du|en|le|de l[’']|l[’'])\s*(?:bas |ancien |moyen |vieux )?"
                      r"(?:latin|grec|anglais|allemand|espagnol|italien|portugais|arabe|hébreu|chinois|japonais|"
                      r"coréen|russe|breton|occitan|basque|sanskrit|néerlandais|français)|\bpinyin)\b"
                      r"[^.;:!?()]{0,40}$", re.IGNORECASE)


def _mot_suivant(text: str, pos: int) -> str:
    m = _MOT_APRES.search(text[pos:pos + 80])
    return m.group(1) if m else ""


def _verbe_conjugue(mot: str) -> bool:
    from ..linguistique.lexique import lexique

    lects = lexique().analyser(mot)
    return bool(lects) and all(a.est_verbe_conjugue for a in lects if a.cat == "VER") \
        and any(a.est_verbe_conjugue for a in lects) and not any(a.cat in ("NOM", "ADJ", "DET", "PRO") for a in lects)


def _mot_precedent(text: str, pos: int) -> tuple[str, int]:
    m = _MOT_AVANT.search(text[max(0, pos - 80):pos])
    if not m:
        return "", -1
    return m.group(1), max(0, pos - 80) + m.start(1)


def _nom_commun(mot: str) -> bool:
    """Mot du lexique employé comme nom commun ou adjectif (« Ville », « République »), et non
    prénom ou nom propre : il ne signale pas un nom de personne."""
    from ..linguistique.lexique import lexique

    lx = lexique()
    lects = lx.analyser(mot) + lx.analyser(mot.lower())
    return any(a.cat in ("NOM", "ADJ", "VER", "DET", "PREP", "PRO", "ADV", "CONJ") for a in lects) \
        and not any(a.cat == "NPR" for a in lx.analyser(mot))


def contexte_nom_propre(text: str, c: Candidate) -> bool:
    """P8 : indices de contexte faisant d'un mot inconnu un nom propre, un terme savant ou étranger."""
    from ..linguistique.lexique import lexique

    w = c.original
    if not w or " " in w:
        return False
    if any(ch.isdigit() for ch in w) or any(ch.isalpha() and not ("LATIN" in unicodedata.name(ch, "")) for ch in w):
        return True
    if w.endswith(("’s", "'s")) and w[:1].isupper():
        return True
    if _LANGUES.search(text[max(0, c.start - 60):c.start]):
        return True  # « du latin caput, capitis », « l'ancien français feste »
    if w[:1].isupper():
        suivant = _mot_suivant(text, c.end)
        if _sentence_start(text, c.start) and _verbe_conjugue(suivant):
            return True  # « Baker consacre… », « Ardour est… » : sujet sans déterminant
        initiale_seule = bool(c.replacements) and c.replacements[0][1:] == w[1:] and c.replacements[0][0] != w[0]
        if suivant[:1].isupper() and not _UPPER.match(suivant) and not initiale_seule \
                and not _nom_commun(suivant):
            return True  # « Rolling Stones », « Ioan Dragoş »
        if len(re.findall(r"(?<![\w-])" + re.escape(w) + r"(?![\w-])", text)) >= 2:
            return True
        prec, ppos = _mot_precedent(text, c.start)
        if prec[:1].isupper() and not _sentence_start(text, ppos) and not _UPPER.match(prec) \
                and not _nom_commun(prec):
            return True
        if prec.lower() in _PARTICULES and ppos >= 0:
            prec2, _ = _mot_precedent(text, ppos)
            if prec2[:1].isupper() and not _nom_commun(prec2):
                return True
        return False
    if w.islower() and w.endswith(_LATIN):
        prec, ppos = _mot_precedent(text, c.start)
        if prec[:1].isupper() and not lexique().existe(prec) and not lexique().existe(prec.lower()):
            return True
        # Troisième terme d'un nom scientifique (« Diceros bicornis michaeli »).
        prec2, _ = _mot_precedent(text, ppos) if ppos >= 0 else ("", -1)
        return (prec.islower() and prec.endswith(_LATIN) and not lexique().existe(prec)
                and prec2[:1].isupper() and not lexique().existe(prec2))
    return False


_FRENCH_ENDINGS = ("ez", "er", "ent", "ait", "ais", "ons", "ions", "tion", "ment", "eur", "euse", "ique",
                   "isme", "iste", "able", "ible", "ité", "age", "oir", "ir")


def _reclassify_unknown(text: str, c: Candidate, multi: bool) -> None:
    """P1, P1b, P1c, P5 : mots inconnus présentés comme suggestions « à vérifier »."""
    w = c.original
    if ENABLED["P8"] and contexte_nom_propre(text, c):
        c.cls = Classification(Category.ORTHOGRAPHE, "Nom propre, terme savant ou mot étranger probable",
                               Kind.SUGGESTION, Severity.INFORMATION)
        return
    proper = w[:1].isupper() and not _sentence_start(text, c.start)
    if (_UPPER.match(w) or proper) and not (
            ENABLED["P1b"] and not _UPPER.match(w) and c.replacements
            and near_certain_variant(w, c.replacements[0])) or ENABLED["P1c"] and w[:1].isupper() and len(w) >= 4 and distant_suggestions(w, c.replacements):
        c.cls = Classification(Category.ORTHOGRAPHE, "Sigle ou nom propre inconnu", Kind.SUGGESTION,
                               Severity.INFORMATION)
    elif (ENABLED["P5"] and multi and c.engines == {"grammalecte"} and w.isascii() and w.islower()
          and not w.endswith(_FRENCH_ENDINGS)):
        c.cls = Classification(Category.ORTHOGRAPHE, "Mot inconnu (un seul moteur)", Kind.SUGGESTION,
                               Severity.INFORMATION)
    if ENABLED["P7"] and c.cls.kind == Kind.ERREUR and not (
            c.replacements and c.replacements[0] != w and c.replacements[0].lower() == w.lower()):
        # (Une proposition qui ne diffère que par la casse — nom propre écrit en minuscules,
        # « hallstatt » → « Hallstatt » — vient du dictionnaire des moteurs : faute conservée.)
        from ..linguistique.inconnus import derive_valide, faute_vraisemblable, suggestions_lexique

        propres = list(suggestions_lexique(w)) if " " not in w else []
        if propres and not faute_vraisemblable(w, c.replacements[:1]):
            # Propositions du lexique (fréquence) en tête quand celle des moteurs n'est pas un mot fréquent.
            c.replacements = propres + [r for r in c.replacements if r not in propres]
        if faute_vraisemblable(w, c.replacements, distance_max=1):
            pass  # proposition fréquente à une modification : faute probable (« comission »)
        elif derive_valide(w):
            c.cls = Classification(Category.ORTHOGRAPHE, "Formation régulière (à vérifier)", Kind.SUGGESTION,
                                   Severity.INFORMATION)
        elif not faute_vraisemblable(w, c.replacements):
            c.cls = Classification(Category.ORTHOGRAPHE, "Mot inconnu (à vérifier)", Kind.SUGGESTION,
                                   Severity.INFORMATION)


def apply_policy(text: str, cands: list[Candidate], active_engines: set[str]) -> list[Candidate]:
    out: list[Candidate] = []
    multi = len(active_engines & {"languagetool", "grammalecte"}) > 1
    if ENABLED["P1"]:
        for c in cands:
            if c.cls.subcategory == "Mot inconnu":
                _reclassify_unknown(text, c, multi)
    # Ancres de P2 : erreurs unanimes restant des fautes après P1 (pas les noms propres).
    anchors = [c for c in cands if c.agreement == Agreement.UNANIME and c.cls.kind == Kind.ERREUR]
    for c in cands:
        if (ENABLED["P2"] and multi and c.agreement == Agreement.UNIQUE
                and c.cls.category in {Category.GRAMMAIRE, Category.CONJUGAISON}
                and c.cls.subcategory != "Mot inconnu" and "regles" not in c.engines and "propre" not in c.engines):
            near = any(
                a is not c and not (a.start == c.start and a.end == c.end)
                and min(abs(a.start - c.end), abs(c.start - a.end)) <= CASCADE_WINDOW
                and _same_sentence(text, a.start, c.start)
                for a in anchors
            )
            if near:
                continue
        if ENABLED["P6"] and "regles" not in c.engines and invariable_participle(text, c.start, c.end,
                                                                                 c.replacements):
            continue
        if ENABLED["P3"] and c.cls.kind == Kind.ERREUR and optional_typography(text, c):
            c.cls = Classification(Category.TYPOGRAPHIE, "Recommandation typographique", Kind.SUGGESTION,
                                   Severity.INFORMATION)
        out.append(c)
    if ENABLED["P9"]:
        out = _cascades_moteur_propre(text, out)
    return out


_GRAMMAIRE = {Category.GRAMMAIRE, Category.CONJUGAISON}


def _cascades_moteur_propre(text: str, cands: list[Candidate]) -> list[Candidate]:
    """P9 : un signalement de grammaire collé à une erreur que confirme le moteur propre (« Ils on
    terminé » : « on » → « ont » ; « terminé » → « terminait ») est une conséquence de cette erreur :
    le corriger d'abord le fait disparaître. Le moteur propre n'est retenu comme ancre que pour les
    erreurs grammaticales (précision mesurée la plus élevée, voir docs/BENCHMARKS.md)."""
    ancres = [a for a in cands if a.cls.kind == Kind.ERREUR and a.cls.subcategory != "Mot inconnu"
              and ("propre" in a.engines or len(a.engines) > 1 and _sans_apostrophe(a.original) in MOTS_HOMOPHONES)]
    if not ancres:
        return cands
    out = []
    for c in cands:
        if (c.cls.category in _GRAMMAIRE and "propre" not in c.engines and "regles" not in c.engines
                and (P9_MULTI or c.agreement == Agreement.UNIQUE)
                and any(a is not c and _colle(text, a, c) for a in ancres)):
            continue
        out.append(c)
    return out


# Mots grammaticaux sujets aux confusions d'homophones : une erreur sur l'un d'eux, confirmée par
# deux moteurs, fausse l'analyse du mot qui suit (« Il ces trompé » : « trompé » → « trompés »).
MOTS_HOMOPHONES = {"on", "ont", "ces", "ses", "c", "s", "se", "ce", "son", "sont", "a", "à", "du", "dû", "la", "là",
                   "ou", "où", "et", "est", "mais", "mes", "peu", "peut", "sa", "ça", "leur", "leurs", "ni", "n"}


def _sans_apostrophe(mot: str) -> str:
    return mot.lower().rstrip("'’")


def _colle(text: str, a: Candidate, c: Candidate) -> bool:
    """« c » est le mot qui suit l'ancre « a » (ou, pour une ancre du moteur propre, qui la précède).
    Un signalement de plusieurs mots (« les plus fréquent ») vise un autre groupe : il reste."""
    if any(ch.isspace() for ch in c.original.strip()):
        return False
    if 0 <= c.start - a.end <= 1 and not text[a.end:c.start].strip():
        return True
    return "propre" in a.engines and 0 <= a.start - c.end <= 1 and not text[c.end:a.start].strip()
