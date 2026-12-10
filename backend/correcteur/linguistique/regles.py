"""Règles du moteur linguistique propre (accords, conjugaison, homophones grammaticaux).

Chaque règle travaille sur une phrase analysée (jetons, étiquette grammaticale choisie par
l'étiqueteur, lectures morphologiques du lexique). Principe commun : ne signaler que lorsque
**aucune** lecture du mot n'est compatible avec le contexte, et proposer des formes tirées du
lexique (jamais construites par des suffixes). Les cas ambigus sont ignorés (abstention).
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from dataclasses import dataclass

from .analyse import Mot, Phrase
from .etiqueteur import lectures
from .lexique import Analyse, lexique


@dataclass(slots=True)
class Signalement:
    debut: int
    fin: int
    propositions: list[str]
    regle: str
    categorie: str  # grammaire, conjugaison
    sous_categorie: str
    message: str


def _casse(src: str, repl: str) -> str:
    return repl[:1].upper() + repl[1:] if src[:1].isupper() else repl


def _proches(orig: str, xs: list[str]) -> list[str]:
    """Propositions triées par ressemblance avec la forme écrite (stable)."""
    from difflib import SequenceMatcher

    return sorted(xs, key=lambda x: -SequenceMatcher(None, orig.lower(), x.lower()).ratio())


def _uniq(xs: list[str]) -> list[str]:
    out: list[str] = []
    for x in xs:
        if x and x not in out:
            out.append(x)
    return out


SUJETS = {"je": "1s", "j'": "1s", "tu": "2s", "il": "3s", "elle": "3s", "on": "3s", "nous": "1p",
          "vous": "2p", "ils": "3p", "elles": "3p"}
GENRE_SUJET = {"il": "m", "ils": "m", "elle": "f", "elles": "f"}
CLITIQUES = {"ne", "n'", "me", "m'", "te", "t'", "se", "s'", "le", "la", "l'", "les", "lui", "leur", "y",
             "en", "nous", "vous"}
ADVERBES_INSERES = {"pas", "plus", "jamais", "déjà", "bien", "toujours", "souvent", "beaucoup", "trop",
                    "encore", "aussi", "rien", "guère", "point", "vraiment", "tout", "mal", "peu", "longtemps",
                    "enfin", "ensuite", "même", "presque", "parfois", "rarement", "également", "seulement",
                    "certainement", "probablement", "sans", "doute"}
NOMBRES = {"deux", "trois", "quatre", "cinq", "six", "sept", "huit", "neuf", "dix", "onze", "douze",
           "quinze", "vingt", "trente", "quarante", "cinquante", "soixante", "cent", "mille",
           "plusieurs", "quelques", "maints", "divers", "différents", "nombreux", "nombreuses"}


def _nombre_det(m: Mot) -> str:
    """Nombre imposé par un déterminant (« s », « p ») ou « » s'il n'en impose pas."""
    if m.bas in NOMBRES:
        return "p"
    if m.upos not in ("DET", "NUM") and m.bas not in ("les", "des", "ces", "mes", "tes", "ses", "nos", "vos"):
        return ""
    if m.bas in ("leur", "l'", "quelque", "nul", "nulle", "chaque"):  # « leur » : leur/leurs ambigu
        return "s" if m.bas in ("chaque",) else ""
    nb = {a.nombre for a in m.lect("DET")}
    if nb == {"s"}:
        return "s"
    if nb == {"p"}:
        return "p"
    return ""


def _genre_det(m: Mot) -> str:
    g = {a.genre for a in m.lect("DET")}
    if g == {"m"}:
        return "m"
    if g == {"f"}:
        return "f"
    return ""


def _nom(m: Mot | None) -> bool:
    return (m is not None and m.upos == "NOUN" and m.jeton.genre == "mot" and not m.texte[:1].isupper()
            and bool(m.lect("NOM")) and "-" not in m.texte)


def _adjectif(m: Mot | None) -> bool:
    return (m is not None and m.upos == "ADJ" and not m.texte[:1].isupper() and bool(m.lect("ADJ"))
            and "-" not in m.texte)


def _accepte(lects: list[Analyse], nombre: str = "", genre: str = "") -> bool:
    for a in lects:
        if nombre and a.nombre not in (nombre, "i", ""):
            continue
        if genre and a.genre not in (genre, "e", ""):
            continue
        return True
    return False


def _flechir(m: Mot, cat: str, nombre: str = "", genre: str = "") -> list[str]:
    lx = lexique()
    out: list[str] = []
    for lemme in dict.fromkeys(a.lemme for a in m.lect(cat)):
        gen = genre or next((a.genre for a in m.lect(cat) if a.lemme == lemme and a.genre in ("m", "f")), "")
        out += lx.flechir(lemme, cat, genre=gen, nombre=nombre)
    return _proches(m.texte, _uniq([_casse(m.texte, f) for f in out if f.lower() != m.bas]))


# --- G1 : accord en nombre déterminant – nom -----------------------------------------------
def _adjectif_pluriel(m: Mot) -> bool:
    """Adjectif d'après le lexique (quelle que soit l'étiquette), exclusivement pluriel."""
    if m.texte[:1].isupper() or "-" in m.texte or m.jeton.genre != "mot" or m.upos not in ("ADJ", "NOUN"):
        return False
    lects = lexique().analyser(m.texte)
    adj = [a for a in lects if a.cat == "ADJ"]
    if m.upos != "ADJ" and any(a.cat == "NOM" for a in lects):
        return False  # « les incidents grâce à… » : nom possible
    return bool(adj) and _accepte(adj, nombre="p") and not _accepte(adj, nombre="s")


def g1_det_nom(ph: Phrase) -> Iterator[Signalement]:
    for i, d in enumerate(ph.mots):
        n = ph[i + 1]
        nb = _nombre_det(d)
        if not nb or not _nom(n):
            continue
        assert n is not None
        if _accepte(n.lect("NOM"), nombre=nb):
            continue
        prec = ph[i - 1]
        if prec is not None and prec.bas in SUJETS or d.bas in ("son", "sa", "ses", "ces") and any(
                a.cat == "VER" for a in lexique().analyser(n.texte)):
            continue  # « ils son partis », « les acquis son inscrits » : homophone (G6), pas un déterminant
        if d.bas in ("les", "le", "la", "l'", "l’") and prec is not None \
                and (prec.bas in CLITIQUES | {"ne", "n'", "n’"} or prec.upos in ("PRON", "PROPN", "X")
                     or prec.texte[:1].isupper() and prec.jeton.genre == "mot"
                     and (i > 1 or not lexique().existe(prec.bas))) \
                and any(a.est_verbe_conjugue for a in lexique().analyser(n.texte)):
            continue  # « ne les traite pas », « Docker les monte » : pronom complément devant un verbe
        suiv = ph[i + 2]
        if suiv is not None and (suiv.texte in ("-", "(") or suiv.bas in ("de", "d'") and nb == "p" and d.bas == "des"):
            continue
        props = _flechir(n, "NOM", nombre=nb)
        if not props:
            continue
        yield Signalement(n.debut, n.fin, props[:3], "G1_DET_NOM", "grammaire", "Accords en genre et en nombre",
                          f"Le nom s'accorde en nombre avec le déterminant « {d.texte} ».")
    # DET ADJ (ADJ) NOM : adjectifs antéposés accordés avec le déterminant, nom en désaccord
    # (« quelques vagues souvenir » → « souvenirs »).
    for i, d in enumerate(ph.mots):
        nb = _nombre_det(d)
        if nb != "p" or d.upos != "DET":
            continue
        k = i + 1
        while k <= i + 2 and ph[k] is not None and _adjectif_pluriel(ph.mots[k]):
            k += 1
        n = ph[k]
        if k == i + 1 or not _nom(n):
            continue
        assert n is not None
        if _accepte(n.lect("NOM"), nombre="p") or any(a.cat in ("ADJ", "VER") for a in lexique().analyser(n.texte)):
            continue
        suiv = ph[k + 1]
        if suiv is not None and (suiv.texte in ("-", "(") or suiv.bas in ("à", "de", "d'", "d’")):
            continue
        props = _flechir(n, "NOM", nombre="p")
        if props:
            yield Signalement(n.debut, n.fin, props[:3], "G1_DET_NOM", "grammaire", "Accords en genre et en nombre",
                              f"Le nom s'accorde en nombre avec le déterminant « {d.texte} ».")


# --- G2 : accord de l'adjectif épithète (avant ou après le nom) -------------------------------
def _nom_tete(ph: Phrase, i: int) -> Mot | None:
    """Nom dont le groupe commençant au déterminant i est le complément prépositionnel
    (« l'accord [des moteurs] », « l'ajout [depuis toutes les flexions] »), s'il existe."""
    j = i - 1
    while j >= 0 and (ph.mots[j].upos in ("DET", "ADJ") or ph.mots[j].bas in ("tous", "toutes", "tout", "toute")):
        j -= 1
    if j < 0 or not (ph.mots[j].upos in ("ADP", "ADP+DET") or ph.mots[i].bas in ("des", "du") and j == i - 1):
        return None
    if ph.mots[i].bas in ("des", "du") and j == i - 1 and ph.mots[j].upos not in ("ADP", "ADP+DET"):
        j += 1  # « des » contracté : la préposition est le déterminant lui-même
    for k in range(j - 1, max(-1, j - 4), -1):
        if _nom(ph[k]):
            return ph.mots[k]
        if ph.mots[k].upos in ("VERB", "AUX", "PUNCT"):
            return None
    return None


def _accord_possible(adj: Mot, nom: Mot) -> bool:
    for a in nom.lect("NOM"):
        if a.nombre in ("s", "p") and _accepte(adj.lect("ADJ"), nombre=a.nombre,
                                               genre=a.genre if a.genre in ("m", "f") else ""):
            return True
    return False


INTENSIFS = {"très", "trés", "si", "assez", "fort", "extrêmement", "particulièrement", "vraiment", "bien", "peu",
             "relativement", "parfaitement", "totalement", "entièrement", "hautement"}


def g2_adj(ph: Phrase) -> Iterator[Signalement]:
    for i, d in enumerate(ph.mots):
        nb = _nombre_det(d)
        if not nb:
            continue
        # DET (ADJ){0,2} NOM (ADJ)? : le nom est le premier nom après au plus deux adjectifs.
        k = i + 1
        while k <= i + 2 and _adjectif(ph[k]):
            k += 1
        n = ph[k]
        if not _nom(n):
            continue
        assert n is not None
        if not _accepte(n.lect("NOM"), nombre=nb):
            continue  # désaccord déterminant–nom : traité par G1
        genres = {x.genre for x in n.lect("NOM") if _accepte([x], nombre=nb)}
        gd = _genre_det(d)
        genre = gd if gd else (genres.pop() if len(genres) == 1 and genres <= {"m", "f"} else "")
        if gd and genres and gd not in genres and "e" not in genres:
            continue  # désaccord de genre déterminant–nom : ambigu
        adjs = [ph.mots[j] for j in range(i + 1, k)]
        apres, suite = ph[k + 1], ph[k + 2]
        if apres is not None and apres.bas in INTENSIFS and _adjectif(suite):
            apres, suite = suite, ph[k + 3]  # « des propriétés très utiles »
        tete = _nom_tete(ph, i)
        # Adjectif postposé, sauf complément ou coordination possibles (« de couleurs rouges », « et »)
        if _adjectif(apres) and not (suite is not None and (suite.bas in ("de", "d'", "et", "ou")
                                                              or suite.upos in ("NOUN", "ADJ"))):
            assert apres is not None
            pers = "3s" if nb == "s" else "3p"
            if not any(a.cat == "VER" and a.personne == pers for a in lexique().analyser(apres.texte)) \
                    and not (tete is not None and _accord_possible(apres, tete)):
                adjs.append(apres)  # sinon « nos concurrents excellent », « le spectacle dure » : verbe possible
                # (et « l'accord des moteurs stable » : l'adjectif peut qualifier le nom tête « accord »)
        for a in adjs:
            ok_nb = _accepte(a.lect("ADJ"), nombre=nb)
            ok_g = not genre or _accepte(a.lect("ADJ"), nombre=nb, genre=genre)
            if ok_nb and ok_g:
                continue
            props = _flechir(a, "ADJ", nombre=nb, genre=genre)
            if not props:
                continue
            yield Signalement(a.debut, a.fin, props[:3], "G2_ADJ", "grammaire", "Accords en genre et en nombre",
                              f"L'adjectif s'accorde avec le nom « {n.texte} ».")


# --- G3 : accord sujet (pronom personnel) – verbe ---------------------------------------------
def _sujet_pronom(ph: Phrase, i: int) -> tuple[int, str] | None:
    """Si le mot i est un verbe conjugué précédé d'un pronom sujet (clitiques permis), (index, pronom)."""
    j = i - 1
    while j >= 0 and ph.mots[j].bas in CLITIQUES and ph.mots[j].bas not in ("nous", "vous"):
        j -= 1
    if j < 0:
        return None
    s = ph.mots[j]
    if s.bas not in SUJETS:
        return None
    if s.bas in ("nous", "vous", "elle", "elles", "lui"):
        p = ph[j - 1]
        # « avec elle », « il nous parle » : pas un sujet
        if p is not None and (p.upos in ("ADP", "VERB", "AUX", "PRON") or p.bas in SUJETS or p.bas in CLITIQUES):
            return None
    p = ph[j - 1]
    if p is not None and (p.texte.startswith("-") or p.bas in ("que", "qu'") and s.bas in ("il", "elle", "on")
                          and ph[j - 2] is not None and ph.mots[j - 2].bas in ("ce", "c'")):
        return None
    return j, s.bas


def g3_sujet_verbe(ph: Phrase) -> Iterator[Signalement]:
    for i, v in enumerate(ph.mots):
        if v.upos not in ("VERB", "AUX") or v.texte[:1].isupper():
            continue
        vl = v.lect("VER")
        if not vl or not any(a.est_verbe_conjugue for a in vl):
            continue
        suiv = ph[i + 1]
        if suiv is not None and suiv.texte.startswith("-"):
            continue  # sujet inversé (« que nous conseillez-vous ? »)
        r = _sujet_pronom(ph, i)
        if r is None:
            continue
        j, pron = r
        pers = SUJETS[pron]
        if any(a.personne == pers for a in vl if a.est_verbe_conjugue):
            continue
        if (pron in ("nous", "vous") and any(a.personne in ("3s", "3p") for a in vl) and j > 0
                and ph.mots[j - 1].upos != "PUNCT"):
            continue  # « vous » complément possible (« qui vous parle »)
        lx = lexique()
        props: list[str] = []
        for a in vl:
            if a.est_verbe_conjugue:
                props += lx.flechir(a.lemme, "VER", mode=a.mode, personne=pers)
        props = _proches(v.texte, _uniq([f for f in props if f.lower() != v.bas]))
        if not props:
            continue
        s_ = ph.mots[j]
        autre = {"il": "ils", "ils": "il", "elle": "elles", "elles": "elle"}.get(pron)
        if autre and j == i - 1 and any(a.personne == SUJETS[autre] for a in vl if a.est_verbe_conjugue):
            # « Il partirent » : le pronom ou le verbe peut être fautif.
            sep = texte_entre = " " * (v.debut - s_.fin)
            yield Signalement(s_.debut, v.fin, [f"{s_.texte}{sep}{props[0]}", f"{_casse(s_.texte, autre)}{texte_entre}{v.texte}"],
                              "G3_SUJET_VERBE", "grammaire", "Accord du verbe",
                              f"Le verbe s'accorde avec son sujet « {s_.texte} ».")
            continue
        yield Signalement(v.debut, v.fin, props[:3], "G3_SUJET_VERBE", "grammaire", "Accord du verbe",
                          f"Le verbe s'accorde avec son sujet « {ph.mots[j].texte} ».")


# --- G4 : auxiliaire suivi d'un infinitif ou d'une forme conjuguée → participe passé ------------
def _aux(m: Mot) -> str:
    if m.upos not in ("AUX", "VERB"):
        return ""
    for a in m.lect("VER"):
        if a.lemme in ("avoir", "être") and a.est_verbe_conjugue:
            return a.lemme
    return ""


def g4_aux_participe(ph: Phrase) -> Iterator[Signalement]:
    for i, x in enumerate(ph.mots):
        aux = _aux(x)
        if not aux or x.bas == "a" and _etre_conjugue(ph[i - 1]):
            continue
        k = i + 1
        while ph[k] is not None and ph.mots[k].bas in ADVERBES_INSERES:
            k += 1
        v = ph[k]
        if v is None or v.texte[:1].isupper() or not v.bas.endswith(("er", "ez", "ais", "ait", "aient")):
            continue
        lect = v.lect("VER") or ()
        if not lect or any(a.mode == "ppas" for a in lect) or v.lect("NOM") or v.lect("ADJ"):
            continue
        if aux == "être" and not any(a.mode == "infi" for a in lect):
            continue
        if ph[k + 1] is not None and ph.mots[k + 1].bas in ("-", "à"):
            continue
        lx = lexique()
        lemmes = dict.fromkeys(a.lemme for a in lect if a.mode in ("infi", "ipre", "iimp", "impe"))
        props: list[str] = []
        for lemme in lemmes:
            if not lemme.endswith("er") or lemme in ("avoir", "être"):
                continue
            props += lx.flechir(lemme, "VER", mode="ppas", genre="m", nombre="s")
        props = _uniq(props)
        if not props:
            continue
        yield Signalement(v.debut, v.fin, props[:2], "G4_AUX_PARTICIPE", "conjugaison", "Participes passés",
                          f"Après l'auxiliaire « {x.texte} », le verbe se met au participe passé.")


# --- G5 : préposition ou semi-auxiliaire suivi d'un participe en -é → infinitif ----------------
PREP_INF = {"de", "d'", "à", "pour", "sans", "afin", "avant", "après"}
MODAUX = {"pouvoir", "devoir", "vouloir", "falloir", "aller", "savoir", "faire", "laisser", "venir", "sembler",
          "paraître", "oser", "préférer", "aimer", "espérer", "compter"}


def g5_infinitif(ph: Phrase) -> Iterator[Signalement]:
    for i, x in enumerate(ph.mots):
        v = ph[i + 1]
        if v is None or v.texte[:1].isupper() or not v.bas.endswith(("é", "ez")):
            continue
        lect = v.lect("VER")
        if not lect or v.lect("NOM") or v.upos not in ("VERB", "ADJ"):
            continue
        declencheur = ""
        if x.bas in PREP_INF and x.upos in ("ADP", "SCONJ"):
            if x.bas == "à" and ph[i - 1] is not None and ph.mots[i - 1].upos in ("NOUN", "PROPN", "PRON"):
                continue  # « Dumas à créé » : confusion à / a (G6)
            if x.bas in ("de", "d'") and (ph[i - 1] is None or ph.mots[i - 1].upos not in ("VERB", "ADJ", "NOUN")):
                continue
            if x.bas in ("avant", "après") and (ph[i + 2] is None or ph.mots[i + 2].bas != "de"):
                pass
            declencheur = x.texte
        elif x.upos in ("VERB", "AUX") and any(a.lemme in MODAUX and a.est_verbe_conjugue for a in x.lect("VER")):
            if any(a.lemme in ("aller", "venir", "faire", "laisser") for a in x.lect("VER")) and v.bas.endswith("é"):
                # « il est allé », « fait » + participe : seulement si le modal n'est pas lui-même un participe
                pass
            declencheur = x.texte
        if not declencheur:
            continue
        lemmes = [a.lemme for a in lect if a.mode in ("ppas", "ipre", "impe") and a.lemme.endswith("er")]
        if not lemmes:
            continue
        if v.bas.endswith("é") and x.bas in ("de", "d'", "à") and v.lect("ADJ"):
            # « digne d'être aimé », « prêt à l'emploi » : participe adjectif possible après « de » / « à »
            # seulement si le mot précédent appelle un infinitif (verbe conjugué).
            p = ph[i - 1]
            if p is None or p.upos not in ("VERB", "AUX"):
                continue
        props = _uniq([lm for lm in dict.fromkeys(lemmes) if lexique().existe(lm)])
        if not props:
            continue
        yield Signalement(v.debut, v.fin, props[:2], "G5_INFINITIF", "conjugaison", "Infinitif",
                          f"Après « {declencheur} », le verbe se met à l'infinitif.")


# --- G6 : homophones grammaticaux à contexte sûr ----------------------------------------------
def g6_homophones(ph: Phrase) -> Iterator[Signalement]:
    m = ph.mots
    for i, x in enumerate(m):
        p, s = ph[i - 1], ph[i + 1]
        b = x.bas
        sig = None
        # Pronom sujet + « son » / « on » / « à » / « peu »
        if p is not None and p.bas in ("ils", "elles") and b in ("son", "on") and (p.i == 0 or ph.mots[p.i - 1].upos != "ADP"):
            sig = ("sont" if b == "son" else "ont", "Après le pronom sujet, il faut le verbe.")
        elif p is not None and p.bas in ("il", "elle", "on") and b == "à" and (p.i == 0 or ph.mots[p.i - 1].upos != "ADP"):
            sig = ("a", "Après le pronom sujet, il faut le verbe « avoir » : « a ».")
        elif p is not None and p.bas in ("il", "elle", "on") and b == "peu" and (p.i == 0 or ph.mots[p.i - 1].upos != "ADP"):
            sig = ("peut", "Après le pronom sujet, il faut le verbe « pouvoir » : « peut ».")
        elif p is not None and p.bas in ("je", "tu") and b == "peu":
            sig = ("peux", "Après le pronom sujet, il faut le verbe « pouvoir » : « peux ».")
        elif b == "peut" and p is not None and (p.bas in ("un", "très", "trop", "si", "assez", "bien", "fort")
                                                or p.bas in ("a", "avait", "aura") and s is not None and s.bas in ("de", "d'")):
            sig = ("peu", "« Peu » (adverbe de quantité) et non « peut » (verbe pouvoir).")
        # « à » devant un participe passé : auxiliaire « a » (« la chaîne à changé »)
        elif (b == "à" and s is not None and s.lect("VER") and all(a.mode == "ppas" for a in s.lect("VER"))
              and not s.lect("NOM") and s.bas.endswith(("é", "i", "u", "it", "is")) and p is not None
              and p.upos in ("NOUN", "PROPN", "PRON") and p.bas not in ("qui", "que", "quoi")):
            sig = ("a", "Devant un participe passé, il faut l'auxiliaire « avoir » : « a ».")
        # « est a renvoyer » : préposition « à » devant l'infinitif
        elif (b == "a" and _etre_conjugue(p) and s is not None and s.lect("VER")
              and all(a.mode == "infi" for a in s.lect("VER"))):
            sig = ("à", "Devant un infinitif, après « être », on écrit la préposition « à ».")
        # leur + nom pluriel → leurs ; leurs + verbe conjugué → leur
        elif b == "leur" and _nom(s) and s is not None and not _accepte(s.lect("NOM"), nombre="s"):
            sig = ("leurs", "Devant un nom pluriel, le déterminant possessif s'écrit « leurs ».")
        elif (b == "leurs" and s is not None and s.upos in ("VERB", "AUX") and any(a.est_verbe_conjugue for a in s.lect("VER"))
              and not s.lect("NOM") and p is not None and (p.bas in SUJETS or p.bas in ("ne", "n'"))):
            sig = ("leur", "Devant un verbe, le pronom « leur » est invariable.")
        # quand / quant à
        elif b == "quand" and s is not None and s.bas in ("à", "au", "aux"):
            sig = ("quant", "On écrit « quant à » (en ce qui concerne).")
        # tout / tous devant un déterminant pluriel
        elif b == "tout" and s is not None and s.bas in ("les", "ces", "mes", "tes", "ses", "nos", "vos", "leurs"):
            sig = ("tous", "Devant un déterminant pluriel masculin ou épicène, « tout » s'accorde : « tous ».")
        # se / ce devant un relatif
        elif b == "se" and s is not None and s.bas in ("qui", "que", "qu'", "dont", "quoi"):
            sig = ("ce", "Devant un pronom relatif, on écrit le démonstratif « ce ».")
        # ce + verbe conjugué après un pronom sujet : « il ce lave »
        elif (b == "ce" and p is not None and p.bas in ("il", "elle", "on", "ils", "elles") and s is not None
              and s.upos in ("VERB", "AUX") and any(a.est_verbe_conjugue for a in s.lect("VER")) and not s.lect("NOM")
              and not any(a.lemme == "être" for a in s.lect("VER"))):
            sig = ("se", "Devant un verbe pronominal, on écrit le pronom réfléchi « se ».")
        # ça / sa
        elif b == "ça" and _nom(s) and s is not None and not s.lect("VER"):
            sig = ("sa", "Devant un nom, on écrit le déterminant possessif « sa ».")
        if sig:
            yield Signalement(x.debut, x.fin, [_casse(x.texte, sig[0])], "G6_HOMOPHONES", "grammaire",
                              "Homophones", sig[1])


# --- G7 : nom au singulier après un nom ou un adverbe de quantité ------------------------------
QUANTITE = {"nombre", "ensemble", "multitude", "foule", "série", "milliers", "millions", "centaines",
            "dizaines", "douzaines", "milliards", "majorité", "plupart", "beaucoup", "trop", "combien", "nombreux",
            "tas", "quantité", "quantités", "plusieurs", "collection"}
# « liste » : collectif pour l'accord du verbe (G9) mais pas une quantité pour G7 (« liste de
# révocation », « liste d'attente » : complément singulier correct).


def g7_quantite(ph: Phrase) -> Iterator[Signalement]:
    for i, q in enumerate(ph.mots):
        if q.bas not in QUANTITE:
            continue
        de, n = ph[i + 1], ph[i + 2]
        if n is not None and n.bas == "personne" and n.upos == "PRON":  # « nombre de personne » : nom
            n = Mot(n.jeton, "NOUN", lectures(n.texte, "NOUN"), n.i)
        if de is None or de.bas not in ("de", "d'", "des") or not _nom(n):
            continue
        assert n is not None
        if q.bas in ("ensemble",) and (ph[i - 1] is None or ph.mots[i - 1].bas not in ("un", "une", "le", "la", "l'", "grand", "petit")):
            continue
        if q.bas in ("beaucoup", "trop", "combien", "quantité", "quantités", "tas", "plupart") and q.bas != "plupart":
            continue  # noms non comptables possibles (« beaucoup de patience »)
        if _accepte(n.lect("NOM"), nombre="p"):
            continue
        suiv = ph[i + 3]
        if suiv is not None and suiv.texte in ("-",):
            continue
        props = _flechir(n, "NOM", nombre="p")
        if props:
            yield Signalement(n.debut, n.fin, props[:2], "G7_QUANTITE", "grammaire", "Accords en genre et en nombre",
                              f"Après « {q.texte} {de.texte} », le nom se met au pluriel.")


# --- G8 : nom et adjectif voisins de nombres opposés, sans déterminant -------------------------
def g8_nom_adj(ph: Phrase) -> Iterator[Signalement]:
    for i, n in enumerate(ph.mots):
        a = ph[i + 1]
        if not _nom(n) or a is None or a.texte[:1].isupper() or not (a.lect("ADJ")) or a.upos not in ("ADJ", "VERB"):
            continue
        p = ph[i - 1]
        if p is None or p.bas not in ("de", "d'", "en", "à", "sans", "par", "pour", "avec"):
            continue
        s2 = ph[i + 2]
        if s2 is not None and s2.jeton.genre == "mot" and s2.upos not in ("ADP", "CCONJ", "PUNCT", "SCONJ", "ADP+DET"):
            continue
        if s2 is not None and s2.bas in ("et", "ou"):
            continue
        nb_n = {x.nombre for x in n.lect("NOM")}
        nb_a = {x.nombre for x in a.lect("ADJ")}
        if "i" in nb_n or "i" in nb_a or len(nb_n) != 1 or len(nb_a) != 1 or nb_n == nb_a:
            continue
        nb = nb_a.pop()
        tete = ph[i - 2]
        tete_noms = [x for x in lexique().analyser(tete.texte) if x.cat == "NOM"] if tete is not None else []
        if tete_noms and _accepte(tete_noms, nombre=nb):
            continue  # l'adjectif peut qualifier le nom tête (« éléments d'actif amortis », « traits d'union
            # insécables », « mises à jour indépendantes »), quelle que soit l'étiquette choisie
        noms = _flechir(n, "NOM", nombre=nb)
        genre = next((x.genre for x in n.lect("NOM") if x.genre in ("m", "f")), "")
        adjs = _flechir(a, "ADJ", nombre=nb_n.pop(), genre=genre)
        if not noms or not adjs:
            continue
        espace = ph.mots[i + 1].debut - n.fin
        sep = " " * espace
        props = [f"{noms[0]}{sep}{a.texte}", f"{n.texte}{sep}{adjs[0]}"]
        yield Signalement(n.debut, a.fin, props, "G8_NOM_ADJ", "grammaire", "Accords en genre et en nombre",
                          "Le nom et l'adjectif qui le qualifie doivent être au même nombre.")


# --- G9 : accord du verbe avec un sujet nominal (début de proposition) ou l'antécédent de « qui » --
COLLECTIFS = QUANTITE | {"liste", "partie", "moitié", "totalité", "reste", "tiers", "quart", "couple", "famille", "équipe",
                         "peuple", "population", "personne", "infinité", "poignée", "dizaine", "centaine",
                         "millier", "million", "milliard", "type", "sorte", "genre", "espèce"}
DEBUT_PROP = {",", ";", ":", "mais", "car", "puis", "donc", "or", "(", "«"}  # « et » : sujets coordonnés


def _verbe_fini(m: Mot | None) -> bool:
    return (m is not None and m.upos in ("VERB", "AUX") and not m.texte[:1].isupper() and not m.lect("NOM")
            and not m.lect("ADJ") and any(a.est_verbe_conjugue for a in m.lect("VER")))


def _accord_verbe(v: Mot, nb: str) -> list[str]:
    pers = "3s" if nb == "s" else "3p"
    vl = [a for a in v.lect("VER") if a.est_verbe_conjugue]
    if not vl or any(a.personne == pers for a in vl):
        return []
    lx = lexique()
    props: list[str] = []
    for a in vl:
        if a.personne in ("3s", "3p"):
            props += lx.flechir(a.lemme, "VER", mode=a.mode, personne=pers)
    return _proches(v.texte, _uniq([f for f in props if f.lower() != v.bas]))


# Avec un déterminant défini, ces noms commandent le singulier (« le nombre de demandes a doublé »,
# « la liste des pièces a été communiquée ») ; « la plupart », « la majorité » admettent le pluriel.
SINGULIERS_DEFINIS = {"nombre", "liste", "série", "collection", "quantité"}
DET_DEFINIS = {"le", "la", "l'", "l’", "ce", "cet", "cette"}
PREP_COMPLEMENT = {"de", "d'", "du", "des", "à", "au", "aux", "en", "par", "sur", "pour", "dans", "avec", "sans",
                   "entre", "contre", "sous", "chez", "après", "avant", "selon", "vers"}
DISTANCE_MAX = 14


def _epithete_participe(m: Mot | None) -> bool:
    """Participe ou adjectif sans lecture de verbe conjugué (« déposées », « versées », « différents »)."""
    if m is None or m.upos not in ("ADJ", "VERB"):
        return False
    vl = m.lect("VER")
    return bool(m.lect("ADJ") or vl) and not any(a.est_verbe_conjugue for a in vl)


def _fin_complements(ph: Phrase, k: int) -> int | None:
    """Indice du mot qui suit les compléments du nom commençant en ``k`` (``k`` lui-même s'il n'y en
    a pas) ; None si la suite n'est pas une chaîne de compléments reconnue."""
    debut = k
    while True:
        x = ph[k]
        if x is None or k - debut > DISTANCE_MAX:
            return None
        if _epithete_participe(x) and not _verbe_fini(x):
            k += 1
            continue
        if x.bas not in PREP_COMPLEMENT or x.upos not in ("ADP", "ADP+DET", "DET"):
            return k
        k += 1
        while ph[k] is not None and ph.mots[k].upos == "DET":
            k += 1
        while _adjectif(ph[k]) and not _nom(ph[k]):
            k += 1
        y = ph[k]
        if not (_nom(y) or (y is not None and y.upos in ("PROPN", "NUM"))):
            return None
        k += 1
        while y is not None and y.upos == "NUM" and ph[k] is not None and _nom(ph[k]):
            k += 1  # « de 2 000 euros »


def g9_sujet_nominal(ph: Phrase) -> Iterator[Signalement]:
    m = ph.mots
    for i, d in enumerate(m):
        nb = _nombre_det(d) or ("s" if d.bas in ("l'", "l’") and d.upos == "DET" else "")
        if not nb or d.upos != "DET":
            continue
        p = ph[i - 1]
        debut = p is None or p.bas in DEBUT_PROP
        n = ph[i + 1]
        if not _nom(n):
            continue
        assert n is not None
        collectif = n.bas in COLLECTIFS and not (n.bas in SINGULIERS_DEFINIS and d.bas in DET_DEFINIS)
        if collectif or not _accepte(n.lect("NOM"), nombre=nb) or "i" in {x.nombre for x in n.lect("NOM")}:
            continue
        k = i + 2
        while _adjectif(ph[k]) and _accepte(ph.mots[k].lect("ADJ"), nombre=nb):
            k += 1
        x = ph[k]
        if x is None:
            continue
        if x.bas == "qui":
            # Antécédent de « qui » : le groupe nominal ne doit pas être lui-même complément d'un nom.
            if p is not None and (p.bas in ("de", "d'", "des", "du") or p.upos in ("ADP", "ADP+DET")):
                continue
            if p is not None and p.bas in ("et", "ou", "ni", ",", "&"):
                continue  # « mon frère et ma sœur qui viennent » : antécédent coordonné
            v = ph[k + 1]
            if not _verbe_fini(v):
                continue
            assert v is not None
            props = _accord_verbe(v, nb)
            if props:
                yield Signalement(v.debut, v.fin, props[:3], "G9_SUJET_NOMINAL", "grammaire", "Accord du verbe",
                                  f"Le verbe s'accorde avec l'antécédent de « qui » : « {n.texte} ».")
            continue
        if not debut:
            continue
        # Compléments du nom en chaîne : (PRÉP (DET)* (ADJ)* NOM|NOMPROPRE|NUM (ADJ|participe)*)* et
        # participes épithètes (« les demandes déposées par les entreprises ») ; abstention dès
        # qu'une virgule, une coordination, un relatif ou un mot d'une autre nature s'intercale.
        k2 = _fin_complements(ph, k)
        if k2 is None:
            continue
        v = ph[k2]
        if not _verbe_fini(v):
            continue
        assert v is not None
        props = _accord_verbe(v, nb)
        if props:
            yield Signalement(v.debut, v.fin, props[:3], "G9_SUJET_NOMINAL", "grammaire", "Accord du verbe",
                              f"Le verbe s'accorde avec son sujet « {d.texte} {n.texte} ».")


# --- G10 : verbe conjugué après un semi-auxiliaire ou une préposition → infinitif ----------------
ADVERBES_INTERCALES = {"pas", "plus", "jamais", "donc", "toujours", "vraiment", "bien", "rien", "guère", "point",
                       "même", "alors", "aussi", "encore", "souvent", "certainement", "également", "désormais",
                       "parfois", "enfin", "tout", "trop", "mieux", "absolument", "simplement"}
CLITIQUES_OBJET = {"le", "la", "l'", "l’", "les", "se", "s'", "s’", "y", "en", "lui", "leur", "me", "m'", "m’", "te",
                   "t'", "t’", "nous", "vous"}


def g10_infinitif_conjugue(ph: Phrase) -> Iterator[Signalement]:
    for i, x in enumerate(ph.mots):
        j = i + 1
        declencheur = ""
        if (x.upos in ("VERB", "AUX") and any(a.lemme in MODAUX - {"aller", "venir"} and a.est_verbe_conjugue
                                              for a in x.lect("VER"))
                and not (_aux(ph[i - 1]) if ph[i - 1] is not None else "")):
            declencheur = x.texte
            # « il ne peut donc plus éviter » : adverbes et négation entre le modal et l'infinitif
            while ph[j] is not None and ph.mots[j].bas in ADVERBES_INTERCALES:
                j += 1
            while ph[j] is not None and ph.mots[j].bas in CLITIQUES_OBJET and j > i + 1:
                j += 1
        elif x.bas in ("pour", "sans", "afin") or (x.bas in ("à", "de", "d'") and ph[i - 1] is not None
                                                     and ph.mots[i - 1].upos in ("VERB", "AUX")):
            declencheur = x.texte
            while ph[j] is not None and ph.mots[j].bas in ("le", "la", "l'", "les", "se", "s'", "y", "en", "lui",
                                                          "leur", "me", "m'", "te", "t'", "nous", "vous"):
                j += 1
        if not declencheur:
            continue
        v = ph[j]
        if v is None or v.upos not in ("VERB", "AUX") or v.texte[:1].isupper() or v.lect("NOM"):
            continue
        lect = v.lect("VER")
        if not lect or any(a.mode == "infi" for a in lect):
            continue
        apres = ph[j + 1]
        if (any(a.lemme in ("être", "avoir") for a in lect) and apres is not None
                and any(a.mode == "ppas" for a in apres.lect("VER"))):
            continue  # « il sans est allé » : la faute est ailleurs (« s'en »)
        if any(a.cat == "ADJ" and a.sous != "ppas" for a in v.lectures):
            continue
        if any(a.mode == "ppas" for a in lect) and not v.bas.endswith(("é", "és", "ée", "ées")):
            continue  # « il faut fini » rare ; participes irréguliers ambigus
        if x.upos in ("VERB", "AUX") and any(a.mode == "ppas" for a in lect):
            continue  # « fait » + participe : « il a fait fait » rare, « laissé tombé »… traités par G5
        props = _uniq([a.lemme for a in lect])
        props = [p for p in props if lexique().existe(p)]
        if not props:
            continue
        yield Signalement(v.debut, v.fin, props[:2], "G10_INFINITIF", "conjugaison", "Infinitif",
                          f"Après « {declencheur} », le verbe se met à l'infinitif.")


# --- G11 : infinitif en -er employé comme participe (« éditer par », « qui piller ») -------------
def g11_infinitif_participe(ph: Phrase) -> Iterator[Signalement]:
    for i, v in enumerate(ph.mots):
        if v.upos not in ("VERB",) or not v.bas.endswith("er") or v.texte[:1].isupper() or v.lect("NOM") or v.lect("ADJ"):
            continue
        lect = v.lect("VER")
        if not lect or any(a.mode != "infi" for a in lect):
            continue
        p, s = ph[i - 1], ph[i + 1]
        lx = lexique()
        lemme = lect[0].lemme
        if s is not None and s.bas == "par" and p is not None and p.upos in ("NOUN", "PROPN", "CCONJ", "ADV"):
            props = lx.flechir(lemme, "VER", mode="ppas", genre="m", nombre="s")
            msg = "Devant le complément d'agent « par », le verbe se met au participe passé."
        elif p is not None and p.bas == "qui" and ph[i - 2] is not None and ph.mots[i - 2].upos in ("NOUN", "PROPN"):
            props = (lx.flechir(lemme, "VER", mode="ipre", personne="3s") + lx.flechir(lemme, "VER", mode="iimp", personne="3s")
                     + lx.flechir(lemme, "VER", mode="ipre", personne="3p") + lx.flechir(lemme, "VER", mode="iimp", personne="3p"))
            msg = "Après le pronom relatif sujet « qui », le verbe se conjugue."
        else:
            continue
        props = _uniq(props)
        if props:
            yield Signalement(v.debut, v.fin, props[:4], "G11_INFINITIF_PARTICIPE", "conjugaison", "Participes passés", msg)


# --- G12 : homophones (voir/voire, ou/où, peu/peut, son/sont) ---------------------------------
def g12_homophones(ph: Phrase) -> Iterator[Signalement]:
    for i, x in enumerate(ph.mots):
        p, s = ph[i - 1], ph[i + 1]
        b = x.bas
        sig = None
        if b == "voir" and p is not None and s is not None and (p.texte == "," or p.upos in ("ADJ", "NUM", "NOUN")) \
                and (s.upos in ("ADJ", "ADV") or s.upos == "NUM" and p.upos == "NUM"  # « deux voire trois »
                     or s.bas in ("même", "plus", "parfois", "carrément", "jamais", "des", "un", "une")) \
                and not s.texte.isupper() \
                and not s.bas.startswith(("ci-", "aussi", "plus")):
            sig = ("voire", "« Voire » (et même) introduit une gradation ; « voir » est le verbe.")
        elif b == "ou" and p is not None and p.upos in ("NOUN", "PROPN") and s is not None \
                and s.bas in ("il", "ils", "elle", "elles", "on", "nous", "vous") and _verbe_fini(ph[i + 2]):
            sig = ("où", "« Où » (pronom relatif de lieu ou de temps) introduit ici une proposition.")
        elif b == "peu" and s is not None and (p is None or p.bas not in ("un", "très", "trop", "si", "assez", "bien", "fort",
                                                                          "à", "pour", "de", "d'", "aussi", "le", "si", "peu")):
            j = i + 1
            while ph[j] is not None and ph.mots[j].bas in ("se", "s'", "le", "la", "l'", "les", "y", "en", "lui", "leur", "ne", "pas"):
                j += 1
            v = ph[j]
            if v is not None and v.upos in ("VERB", "AUX") and v.lect("VER") and all(a.mode == "infi" for a in v.lect("VER")) \
                    and not v.lect("NOM"):
                sig = ("peut", "Devant un infinitif, il faut le verbe « pouvoir » : « peut » (ou « peuvent »).")
        elif b == "son" and s is not None and s.bas in ("des", "les", "de", "d'", "ces", "mes", "tes", "nos", "vos", "leurs", "souvent",
                                                         "toujours", "très", "plus", "bien", "aussi"):
            sig = ("sont", "Devant ce mot, il faut le verbe « être » : « sont ».")
        elif b == "son" and s is not None and any(a.mode == "ppas" and a.nombre == "p" for a in s.lect("VER")) \
                and not _accepte(s.lect("NOM"), nombre="s"):
            sig = ("sont", "Devant un participe passé pluriel, il faut le verbe « être » : « sont ».")
        if sig:
            yield Signalement(x.debut, x.fin, [_casse(x.texte, sig[0])], "G12_HOMOPHONES", "grammaire", "Homophones", sig[1])


# --- G13 : accord de l'attribut ou du participe passé avec « être » ------------------------------
SUJETS_ATTRIBUT = {"il": ("s", "m"), "elle": ("s", "f"), "ils": ("p", "m"), "elles": ("p", "f")}


def _etre_conjugue(m: Mot | None) -> bool:
    return m is not None and any(a.lemme == "être" and a.est_verbe_conjugue for a in m.lect("VER"))


def _sujet_attribut(ph: Phrase, i: int) -> tuple[str, str, str] | None:
    """Sujet du verbe en position i : (nombre, genre, texte) d'un pronom ou d'un groupe DET NOM."""
    j = i - 1
    while j >= 0 and ph.mots[j].bas in ("ne", "n'", "y", "en"):
        j -= 1
    s = ph[j]
    if s is None:
        return None
    if s.bas in SUJETS_ATTRIBUT:
        p = ph[j - 1]
        if p is not None and (p.upos in ("ADP", "VERB", "AUX") or p.texte.startswith("-")):
            return None
        nb, g = SUJETS_ATTRIBUT[s.bas]
        return nb, g, s.texte
    d = ph[j - 1]
    if not _nom(s) or d is None or d.upos != "DET" or s.bas in COLLECTIFS:
        return None
    nb = _nombre_det(d)
    p = ph[j - 2]
    if not nb or not (p is None or p.bas in DEBUT_PROP) or not _accepte(s.lect("NOM"), nombre=nb):
        return None
    genres = {a.genre for a in s.lect("NOM") if _accepte([a], nombre=nb)}
    g = genres.pop() if len(genres) == 1 and genres <= {"m", "f"} else ""
    if not g:
        gd = _genre_det(d)
        g = gd
    return nb, g, f"{d.texte} {s.texte}"


def g13_attribut(ph: Phrase) -> Iterator[Signalement]:
    m = ph.mots
    for i, v in enumerate(m):
        if not _etre_conjugue(v):
            continue
        suj = _sujet_attribut(ph, i)
        if suj is None:
            continue
        nb, g, texte_sujet = suj
        k = i + 1
        while ph[k] is not None and ph.mots[k].bas in ADVERBES_INSERES | {"pas", "point"}:
            k += 1
        t = ph[k]
        if (t is None or t.upos not in ("ADJ", "VERB") or t.texte[:1].isupper() or "-" in t.texte
                or t.jeton.genre != "mot"):
            continue
        lects = [a for a in t.lectures if a.cat in ("ADJ", "NOM") or a.cat == "VER" and a.mode == "ppas"]
        if not any(a.cat == "ADJ" or a.cat == "VER" for a in lects) or any(a.nombre == "i" for a in lects):
            continue
        if any(a.cat == "VER" and a.mode != "ppas" for a in t.lectures):
            continue  # forme verbale conjuguée possible : pas un attribut
        if _accepte(lects, nombre=nb, genre=g):
            continue
        s = ph[k + 1]
        if s is not None and s.bas in ("de", "d'", "que", "qu'", "à"):
            continue  # « elle est fonction de », constructions figées : abstention
        props: list[str] = []
        if t.lect("ADJ"):
            props = _flechir(t, "ADJ", nombre=nb, genre=g)
        if not props:
            lx = lexique()
            for lemme in dict.fromkeys(a.lemme for a in t.lect("VER")):
                props += lx.flechir(lemme, "VER", genre=g, nombre=nb, mode="ppas")
            props = _proches(t.texte, _uniq([_casse(t.texte, f) for f in props if f.lower() != t.bas]))
        if props:
            yield Signalement(t.debut, t.fin, props[:2], "G13_ATTRIBUT", "grammaire", "Accords en genre et en nombre",
                              f"Après « être », l'attribut ou le participe s'accorde avec le sujet « {texte_sujet} ».")


# --- G14 : participe passé avec « avoir » et COD antéposé (« les remarques que vous avez fait ») ---
# Le complément d'objet direct est le pronom relatif « que », dont l'antécédent est le groupe
# DET NOM qui le précède immédiatement. Abstention dès que l'antécédent est douteux (complément
# d'un autre nom), que le verbe n'est pas transitif direct, que le participe est suivi d'un
# infinitif (« que j'ai entendu chanter ») ou d'un autre complément d'objet, ou que « en » figure.
PARTICIPES_INVARIABLES = {"fallu", "dormi", "duré", "coûté", "valu", "pesé", "vécu", "couru", "régné", "ri",
                          "souri", "plu", "nui", "suffi", "dû", "pu", "voulu", "su", "cru", "pensé", "estimé"}
SUJETS_RELATIVE = {"je", "j'", "j’", "tu", "il", "elle", "on", "nous", "vous", "ils", "elles"}
CLITIQUES_RELATIVE = {"ne", "n'", "n’", "me", "m'", "m’", "te", "t'", "t’", "lui", "leur", "nous", "vous"}


def _antecedent(ph: Phrase, q: int) -> tuple[str, str, str] | None:
    """(nombre, genre, texte) du groupe DET NOM (ADJ) placé juste avant le « que » en q."""
    j = q - 1
    if ph[j] is not None and _adjectif(ph[j]) and _nom(ph[j - 1]):
        j -= 1
    n, d = ph[j], ph[j - 1]
    if not _nom(n) or d is None or d.upos != "DET" or n.bas in COLLECTIFS:
        return None
    nb = _nombre_det(d)
    if not nb or d.bas in ("de", "d'", "d’", "du", "des", "au", "aux"):
        return None  # « la liste des agents que… » : antécédent ambigu
    p = ph[j - 2]
    if p is not None and p.bas in ("de", "d'", "d’", "à", "plus", "moins", "autant", "tant"):
        return None
    if not _accepte(n.lect("NOM"), nombre=nb):
        return None
    genres = {a.genre for a in n.lect("NOM") if _accepte([a], nombre=nb)}
    g = genres.pop() if len(genres) == 1 and genres <= {"m", "f"} else _genre_det(d)
    return nb, g, f"{d.texte} {n.texte}"


def g14_participe_cod(ph: Phrase) -> Iterator[Signalement]:
    for q, x in enumerate(ph.mots):
        if x.bas not in ("que", "qu'", "qu’"):
            continue
        ante = _antecedent(ph, q)
        if ante is None:
            continue
        nb, g, texte_ante = ante
        k = q + 1
        s = ph[k]
        if s is None:
            continue
        if s.bas in SUJETS_RELATIVE:
            k += 1
        elif s.upos == "DET" and _nom(ph[k + 1]):
            k += 2
        else:
            continue
        while ph[k] is not None and ph.mots[k].bas in CLITIQUES_RELATIVE:
            k += 1
        a = ph[k]
        if a is None or _aux(a) != "avoir":
            continue
        k += 1
        while ph[k] is not None and ph.mots[k].bas in ADVERBES_INSERES | {"pas", "point"}:
            k += 1
        v = ph[k]
        if any(y.bas == "en" for y in ph.mots[q + 1:k]):
            continue  # « que je n'en ai lu » : COD « en », participe invariable
        if (v is None or v.texte[:1].isupper() or "-" in v.texte or v.jeton.genre != "mot"
                or v.bas in PARTICIPES_INVARIABLES):
            continue
        lect = [a for a in v.lect("VER") if a.mode == "ppas"]
        if not lect:
            continue
        if not any("t" in a.tags.split()[0][2:] for a in lect):
            continue  # verbe sans emploi transitif direct : participe invariable
        suiv = ph[k + 1]
        if suiv is not None and (suiv.upos in ("DET", "NOUN", "PROPN", "NUM", "ADJ")
                                 or any(a.mode == "infi" for a in suiv.lect("VER"))
                                 or suiv.bas in ("que", "qu'", "qu’", "de", "d'", "d’", "à", "comme")):
            continue
        if _accepte(lect, nombre=nb, genre=g):
            continue
        props: list[str] = []
        lx = lexique()
        for lemme in dict.fromkeys(a.lemme for a in lect):
            props += lx.flechir(lemme, "VER", genre=g, nombre=nb, mode="ppas")
        props = _proches(v.texte, _uniq([_casse(v.texte, f) for f in props if f.lower() != v.bas]))
        if props:
            yield Signalement(v.debut, v.fin, props[:2], "G14_PARTICIPE_COD", "grammaire", "Participes passés",
                              f"Avec « avoir », le participe s'accorde avec le complément d'objet placé avant "
                              f"(« que », mis pour « {texte_ante} »).")


# --- G15 : adverbe de quantité + « de » + nom pluriel, sujet d'un verbe au singulier ---------------
# « Beaucoup de gens pense » → « pensent ». Le nom doit être exclusivement pluriel (« peu de monde
# est venu » reste correct) et le groupe doit ouvrir la proposition ; les compléments du nom sont
# franchis comme pour G9. « Combien » (interrogation, inversion possible) est exclu.
QUANTIFICATEURS = {"beaucoup", "peu", "trop", "tant", "assez", "nombre", "plupart", "quantité", "moins",
                   "plus", "autant"}


def g15_quantite_verbe(ph: Phrase) -> Iterator[Signalement]:
    m = ph.mots
    for i, q in enumerate(m):
        if q.bas not in QUANTIFICATEURS:
            continue
        debut = i - 1
        if q.bas == "plupart":
            if ph[i - 1] is None or ph.mots[i - 1].bas != "la":
                continue
            debut = i - 2
        elif q.bas == "nombre" and ph[i - 1] is not None and ph.mots[i - 1].bas == "bon":
            debut = i - 2
        elif q.bas in ("quantité", "moins", "plus", "autant") and not (ph[i - 1] is not None
                                                                     and ph.mots[i - 1].bas in ("bien", "une", "de")):
            continue
        p = ph[debut] if debut >= 0 else None
        if not (p is None or p.bas in DEBUT_PROP):
            continue
        de = ph[i + 1]
        if de is None or de.bas not in (("des",) if q.bas == "plupart" else ("de", "d'", "d’")):
            continue
        k = i + 2
        while _adjectif(ph[k]) and not _nom(ph[k]):
            k += 1
        n = ph[k]
        if not _nom(n):
            continue
        assert n is not None
        nl = n.lect("NOM")
        if not _accepte(nl, nombre="p") or any(a.nombre in ("s", "i", "") for a in nl):
            continue
        k2 = _fin_complements(ph, k + 1)
        if k2 is None:
            continue
        while ph[k2] is not None and (ph.mots[k2].bas in ("ne", "n'", "n’") or ph.mots[k2].bas in CLITIQUES_OBJET
                                      and _verbe_fini(ph[k2 + 1])):
            k2 += 1
        v = ph[k2]
        if not _verbe_fini(v):
            continue
        assert v is not None
        props = _accord_verbe(v, "p")
        if props:
            yield Signalement(v.debut, v.fin, props[:3], "G15_QUANTITE_VERBE", "grammaire", "Accord du verbe",
                              f"Après « {q.texte} {de.texte} {n.texte} », le verbe se met au pluriel.")


# --- G16 : homophones décidés par la structure de la phrase --------------------------------------
# « Le dossier et complet » (phrase sans verbe conjugué) → « est » ; « Nous avons reçu le devis est
# la facture » (proposition déjà pourvue d'un verbe, sans subordonnant) → « et » ; « ces propres »
# → « ses propres » ; « s'en » devant un nom → « sans » ; « sûr » devant un déterminant → « sur ».
SUBORDONNANTS = {"que", "qu'", "qu’", "qui", "quant", "lorsqu'", "lorsqu’", "puisqu'", "puisqu’", "quoique", "où", "dont", "quand", "lorsque", "si", "comme", "puisque", "quoi",
                 "lequel", "laquelle", "lesquels", "lesquelles", ",", ";", ":", "(", "«", "»", "-", "–", "—"}


def _adj_ou_participe(m: Mot | None) -> bool:
    """Adjectif ou participe passé d'après le lexique (toutes lectures, quelle que soit l'étiquette)."""
    if m is None or m.jeton.genre != "mot" or m.texte[:1].isupper() or m.upos in ("DET", "PRON"):
        return False
    lx = lexique().analyser(m.texte)
    return (any(a.cat == "ADJ" or a.mode == "ppas" for a in lx) and not any(a.est_verbe_conjugue for a in lx))


def _et_pour_est(ph: Phrase, i: int, finis: list[int]) -> bool:
    """« et » entre un groupe « DET NOM » singulier ouvrant la proposition et un adjectif ou un
    participe, dans une proposition sans verbe conjugué (« Le service et fermé. », « …si la salle
    et libre. ») : il manque le verbe « est »."""
    m = ph.mots
    debut = next((k + 1 for k in range(i - 1, -1, -1) if m[k].bas in SUBORDONNANTS or m[k].upos == "SCONJ"), 0)
    fin = next((k for k in range(i + 1, len(m)) if m[k].bas in SUBORDONNANTS or m[k].upos in ("PUNCT", "SCONJ")),
               len(m))
    if debut > 0 and m[debut - 1].bas in ("comme", "-", "–", "—", "(", "«"):
        return False  # « traité comme une césure et retiré » : comparaison, pas une proposition
    if i != debut + 2 or m[debut].upos != "DET" or _nombre_det(m[debut]) != "s" or not _nom(m[debut + 1]) \
            or m[debut + 1].texte[:1].isupper() and debut > 0:
        return False
    if any(a.cat == "ADJ" for a in lexique().analyser(m[debut + 1].texte)) or not _adj_ou_participe(ph[i + 1]):
        return False
    if any(debut <= k < fin for k in finis) or any(m[k].bas == "et" for k in range(i + 1, fin)):
        return False
    s2 = ph[i + 2]
    return s2 is None or i + 2 >= fin or s2.upos in ("ADP", "DET", "ADV", "ADP+DET")


def g16_homophones_structure(ph: Phrase) -> Iterator[Signalement]:
    m = ph.mots
    finis = [k for k, x in enumerate(m) if _verbe_fini(x) or _aux(x)]
    for i, x in enumerate(m):
        b, p, s = x.bas, ph[i - 1], ph[i + 1]
        sig = None
        if b == "et" and _et_pour_est(ph, i, finis):
            sig = ("est", "Il manque le verbe : « est » (être) et non la conjonction « et ».")
        elif b == "est" and p is not None and (p.upos in ("NOUN", "ADJ") or _adj_ou_participe(p)) and s is not None \
                and (s.upos == "DET" or _adj_ou_participe(s)):
            avant = [k for k in finis if k < i]
            if avant and not any(y.bas in SUBORDONNANTS or y.upos in ("SCONJ", "CCONJ", "PUNCT", "SYM")
                                 or y.upos == "PRON" and y.bas not in SUJETS or y.jeton.genre != "mot"
                                 for y in m[:i]) and m[avant[-1]].bas != "est" \
                    and not any(y.bas in ("c'", "c’", "ce", "cela", "ça") for y in m[:avant[-1]]):
                sig = ("et", "La proposition a déjà son verbe : il faut la conjonction « et ».")
        elif b == "ces" and s is not None and s.bas == "propres":
            sig = ("ses", "« Ses propres » : déterminant possessif.")
        elif b in ("ses", "mes", "tes") and _nom(s) and ph[i + 2] is not None and ph.mots[i + 2].bas in ("-ci", "-là"):
            sig = ("ces", "Avec « -ci » ou « -là », il faut le déterminant démonstratif « ces ».")
        elif b == "sûr" and s is not None and s.upos == "DET" and s.bas not in ("que", "qu'") \
                and (p is None or p.bas not in ("bien", "pas", "très", "si", "tout", "plus", "moins", "aussi")
                     and not _etre_conjugue(p)):
            sig = ("sur", "« Sur » (préposition) ; « sûr » signifie « certain ».")
        if sig:
            yield Signalement(x.debut, x.fin, [_casse(x.texte, sig[0])], "G16_HOMOPHONES", "grammaire", "Homophones",
                              sig[1])
            continue
        # « s’en » (deux jetons) devant un nom sans lecture verbale → « sans »
        if b in ("s'", "s’") and s is not None and s.bas == "en":
            n = ph[i + 2]
            if _nom(n) and not n.lect("VER") and p is not None and p.upos in ("NOUN", "VERB", "ADJ"):
                yield Signalement(x.debut, s.fin, [_casse(x.texte, "sans")], "G16_HOMOPHONES", "grammaire",
                                  "Homophones", "Devant un nom, il faut la préposition « sans ».")


# --- G17 : sujets coordonnés avec un pronom, « chacun des », participes des verbes pronominaux -----
TONIQUES = {"moi": "1", "toi": "2", "vous": "2", "nous": "1"}


def _groupe_simple(ph: Phrase, a: int, b: int) -> bool:
    """Les mots a..b-1 forment un groupe nominal simple (DET (ADJ)* NOM (ADJ)*), un nom propre ou un
    pronom tonique."""
    xs = ph.mots[a:b]
    if len(xs) == 1:
        return xs[0].bas in TONIQUES or xs[0].upos == "PROPN"
    if not xs or xs[0].upos != "DET":
        return False
    noms = [x for x in xs[1:] if _nom(x)]
    return len(noms) == 1 and all(_nom(x) or _adjectif(x) for x in xs[1:])


def _personne_coordonnee(ph: Phrase, k: int) -> str:
    """Personne (« 1p », « 2p ») d'un sujet coordonné par « et » qui finit juste avant le mot k et
    ouvre la proposition, quand l'un des membres est « moi », « toi », « nous » ou « vous »."""
    m = ph.mots
    debut = next((j + 1 for j in range(k - 1, -1, -1) if m[j].bas in DEBUT_PROP or m[j].upos == "PUNCT"), 0)
    ets = [j for j in range(debut, k) if m[j].bas == "et"]
    if len(ets) != 1:
        return ""
    e = ets[0]
    if not (_groupe_simple(ph, debut, e) and _groupe_simple(ph, e + 1, k)):
        return ""
    pers = {TONIQUES[x.bas] for x in m[debut:k] if x.bas in TONIQUES}
    if not pers:
        return ""
    return "1p" if "1" in pers else "2p"


# Verbes dont le pronom réfléchi est complément d'objet indirect : participe invariable
# (« ils se sont parlé », « elles se sont succédé », « ils se sont demandé si… »).
PRONOMINAUX_COI = {"parler", "plaire", "déplaire", "complaire", "succéder", "téléphoner", "sourire", "nuire", "mentir",
                   "ressembler", "rendre", "permettre", "demander", "dire", "écrire", "donner", "promettre",
                   "accorder", "imaginer", "offrir", "envoyer", "poser", "adresser", "échanger", "souhaiter",
                   "suffire", "convenir", "survivre", "falloir", "laisser", "faire", "acheter", "procurer",
                   "attribuer", "partager", "reprocher", "rappeler", "figurer", "fixer", "assurer", "réserver"}


def g17_coordination_pronominaux(ph: Phrase) -> Iterator[Signalement]:
    m = ph.mots
    for k, v in enumerate(m):
        # a) « Ma collègue et moi sont » → « sommes »
        if _verbe_fini(v) or _aux(v):
            pers = _personne_coordonnee(ph, k)
            vl = [a for a in v.lect("VER") if a.est_verbe_conjugue]
            if pers and vl and not any(a.personne == pers for a in vl) and any(a.personne == "3p" for a in vl):
                lx = lexique()
                props: list[str] = []
                for a in vl:
                    if a.personne == "3p":
                        props += lx.flechir(a.lemme, "VER", mode=a.mode, personne=pers)
                props = _uniq([_casse(v.texte, f) for f in props if f.lower() != v.bas])
                if props:
                    yield Signalement(v.debut, v.fin, props[:2], "G17_COORDINATION", "grammaire", "Accord du verbe",
                                      "Sujets coordonnés avec « moi » (ou « toi », « vous ») : le verbe se met à la "
                                      + ("1re" if pers == "1p" else "2e") + " personne du pluriel.")
                    continue
        # b) « Chacun des élèves doivent » → « doit »
        if v.bas in ("chacun", "chacune", "aucun", "aucune") and (k == 0 or m[k - 1].bas in DEBUT_PROP):
            de = ph[k + 1]
            if de is None or de.bas not in ("des", "de", "d'", "d’"):
                continue
            j = k + 2
            while ph[j] is not None and ph.mots[j].upos == "DET":
                j += 1
            if not _nom(ph[j]):
                continue
            k2 = _fin_complements(ph, j + 1)
            if k2 is None:
                continue
            while ph[k2] is not None and ph.mots[k2].bas in ("ne", "n'", "n’"):
                k2 += 1
            w = ph[k2]
            if not _verbe_fini(w):
                continue
            assert w is not None
            props = _accord_verbe(w, "s")
            if props:
                yield Signalement(w.debut, w.fin, props[:3], "G17_CHACUN", "grammaire", "Accord du verbe",
                                  f"Avec « {v.texte} des… », le verbe reste au singulier.")
            continue
    # c) « Les parties se sont engagé à » → « engagées »
    for k, v in enumerate(m):
        if v.bas not in ("se", "s'", "s’") or not _etre_conjugue(ph[k + 1]):
            continue
        suj = _sujet_attribut(ph, k)
        if suj is None:
            continue
        nb, g, texte_sujet = suj
        t = ph[k + 2]
        if t is None or t.texte[:1].isupper() or t.jeton.genre != "mot" or "-" in t.texte:
            continue
        lect = [a for a in t.lect("VER") if a.mode == "ppas"]
        if not lect or any(a.lemme in PRONOMINAUX_COI for a in lect):
            continue
        suiv = ph[k + 3]
        if suiv is not None and (suiv.upos in ("DET", "NOUN", "PROPN", "NUM", "SCONJ", "PRON")
                                 or suiv.bas in ("que", "qu'", "qu’", "si", "combien", "comment", "pourquoi")):
            continue  # complément d'objet après le participe : le réfléchi est COI
        if _accepte(lect, nombre=nb, genre=g):
            continue
        lx = lexique()
        props = []
        for lemme in dict.fromkeys(a.lemme for a in lect):
            props += lx.flechir(lemme, "VER", genre=g, nombre=nb, mode="ppas")
        props = _proches(t.texte, _uniq([_casse(t.texte, f) for f in props if f.lower() != t.bas]))
        if props:
            yield Signalement(t.debut, t.fin, props[:2], "G17_PRONOMINAL", "grammaire", "Participes passés",
                              f"Verbe pronominal : le participe s'accorde avec le sujet « {texte_sujet} ».")


# --- G18 : participe passé avec « avoir » après le pronom COD « les » (« je les ai lu » → « lus ») --
def g18_participe_les(ph: Phrase) -> Iterator[Signalement]:
    m = ph.mots
    for i, x in enumerate(m):
        if x.bas != "les" or x.upos == "DET" and _nom(ph[i + 1]):
            continue
        j = i - 1
        while j >= 0 and m[j].bas in ("ne", "n'", "n’"):
            j -= 1
        if j < 0 or m[j].bas not in SUJETS and not (m[j].bas in ("me", "m'", "m’", "te", "t'", "t’")):
            continue
        a = ph[i + 1]
        if a is None or _aux(a) != "avoir":
            continue
        k = i + 2
        while ph[k] is not None and ph.mots[k].bas in ADVERBES_INSERES | {"pas", "point"}:
            k += 1
        v = ph[k]
        if (v is None or v.texte[:1].isupper() or "-" in v.texte or v.jeton.genre != "mot"
                or v.bas in PARTICIPES_INVARIABLES):
            continue
        lect = [b for b in v.lect("VER") if b.mode == "ppas"]
        if not lect or not any("t" in b.tags.split()[0][2:] for b in lect):
            continue
        suiv = ph[k + 1]
        if suiv is not None and (any(b.mode == "infi" for b in suiv.lect("VER"))
                                 or suiv.bas in ("à", "de", "d'", "d’", "que", "qu'", "qu’")):
            continue
        if _accepte(lect, nombre="p"):
            continue
        lx = lexique()
        props: list[str] = []
        for lemme in dict.fromkeys(b.lemme for b in lect):
            props += lx.flechir(lemme, "VER", genre="m", nombre="p", mode="ppas")
            props += lx.flechir(lemme, "VER", genre="f", nombre="p", mode="ppas")
        props = _uniq([_casse(v.texte, f) for f in props if f.lower() != v.bas])
        if props:
            yield Signalement(v.debut, v.fin, props[:2], "G18_PARTICIPE_LES", "grammaire", "Participes passés",
                              "Avec « avoir », le participe s'accorde avec le complément d'objet « les » placé avant.")


# --- G19 : sujet inversé après un complément circonstanciel (« Dans ce répertoire se trouve les
# fichiers » → « trouvent ») ---------------------------------------------------------------------
TETES_INVERSION = {"dans", "sur", "sous", "parmi", "à", "au", "aux", "en", "chez", "derrière", "devant", "après",
                   "avant", "ici", "là", "ci-joint", "ci-dessous", "ci-dessus", "ainsi"}
VERBES_INVERSION = {"figurer", "rester", "exister", "apparaître", "venir", "arriver", "assister", "travailler",
                    "vivre", "habiter", "régner", "résider", "siéger", "subsister", "demeurer", "naître", "mourir",
                    "manquer", "traîner", "pousser", "dormir", "trôner", "flotter", "courir", "suivre", "coexister", "jaillir", "surgir", "planer", "reposer", "s'ajouter", "correspondre"}


def _verbe_inversion(ph: Phrase, k: int) -> bool:
    """Le verbe en k admet un sujet inversé sans ambiguïté avec un complément d'objet : précédé de
    « se », sans emploi transitif direct, ou verbe de présence ou de position."""
    v = ph.mots[k]
    if ph[k - 1] is not None and ph.mots[k - 1].bas in ("se", "s'", "s’"):
        return True
    vl = [a for a in v.lect("VER") if a.est_verbe_conjugue]
    imperatif = any(a.mode == "impe" for a in v.lect("VER"))
    if not vl or imperatif and (ph[k - 1] is not None and ph.mots[k - 1].texte == ","
                                or not any(a.lemme in VERBES_INVERSION for a in vl)):
        return False  # « Dans ce cas, pousse les cartons » : impératif suivi de son objet
    return all(a.lemme in VERBES_INVERSION or "t" not in a.tags.split()[0][2:] for a in vl)


def g19_sujet_inverse(ph: Phrase) -> Iterator[Signalement]:
    m = ph.mots
    if not m or m[0].bas not in TETES_INVERSION:
        return
    for k, v in enumerate(m):
        if k == 0:
            continue
        if not _verbe_fini(v):
            if v.upos in ("PRON", "VERB", "AUX", "SCONJ", "CCONJ") and v.bas not in ("se", "s'", "s’", "en", "y"):
                return  # sujet ou autre verbe avant : pas une inversion simple
            continue
        if any(x.upos in ("PRON",) and x.bas not in ("se", "s'", "s’", "en", "y") for x in m[:k]):
            return
        if not _verbe_inversion(ph, k):
            return
        d = ph[k + 1]
        j = k + 2
        while _adjectif(ph[j]) and not _nom(ph[j]):
            j += 1
        n = ph[j]
        if d is None or d.upos != "DET" or _nombre_det(d) != "p" or not _nom(n):
            return
        assert n is not None
        if not _accepte(n.lect("NOM"), nombre="p") or n.bas in COLLECTIFS:
            return
        k2 = _fin_complements(ph, j + 1)
        if k2 is None:
            return
        fin = ph[k2]
        if fin is not None and fin.texte not in (".", ";", "!", "…"):
            return  # le groupe nominal n'est pas en fin de proposition : complément d'objet possible
        props = _accord_verbe(v, "p")
        if props:
            yield Signalement(v.debut, v.fin, props[:3], "G19_SUJET_INVERSE", "grammaire", "Accord du verbe",
                              f"Le sujet inversé « {d.texte} {n.texte} » est au pluriel.")
        return


# --- G20 : « tout » adverbe devant un adjectif féminin à initiale consonantique (« tout surprises »
# → « toutes surprises ») ; invariable devant une voyelle ou un h muet (« tout entière ») ----------
def g20_tout_adverbe(ph: Phrase) -> Iterator[Signalement]:
    lx = lexique()
    for i, x in enumerate(ph.mots):
        if x.bas != "tout":
            continue
        p, a = ph[i - 1], ph[i + 1]
        if a is None or a.texte[:1].isupper() or a.jeton.genre != "mot" or "-" in a.texte:
            continue
        if p is None or not (_etre_conjugue(p) or p.bas in ("sont", "restent", "semblent", "paraissent", "était",
                                                                "étaient", "devenues", "devenue")):
            continue  # uniquement en emploi attributif après « être » ou un verbe d'état
        if a.bas[0] in "aàâeéèêiîïoôuùûyh":
            continue  # devant voyelle ou h (muet ou aspiré : abstention), « tout » reste invariable
        lects = [b for b in lx.analyser(a.texte) if b.cat == "ADJ" or b.cat == "VER" and b.mode == "ppas"]
        if not lects:
            continue
        genres = {b.genre for b in lects}
        nombres = {b.nombre for b in lects}
        if genres != {"f"} or len(nombres) != 1 or nombres <= {"i", ""}:
            continue
        forme = "toutes" if nombres == {"p"} else "toute"
        yield Signalement(x.debut, x.fin, [_casse(x.texte, forme)], "G20_TOUT_ADVERBE", "grammaire",
                          "Accords en genre et en nombre",
                          "« Tout » adverbe s'accorde devant un adjectif féminin commençant par une consonne.")


# --- G21 : « Ce sont » devant un groupe nominal singulier (« Ce sont mon frère qui… » → « C'est ») ---
def g21_ce_sont(ph: Phrase) -> Iterator[Signalement]:
    m = ph.mots
    for i, x in enumerate(m):
        s = ph[i + 1]
        if x.bas != "ce" or s is None or s.bas != "sont":
            continue
        d = ph[i + 2]
        if d is None or d.upos != "DET" or _nombre_det(d) != "s":
            continue
        j = i + 3
        while _adjectif(ph[j]) and not _nom(ph[j]):
            j += 1
        n = ph[j]
        if not _nom(n) and not (n is not None and n.upos == "PROPN"):
            continue
        assert n is not None
        if n.upos != "PROPN" and not _accepte(n.lect("NOM"), nombre="s"):
            continue
        k = j + 1
        while _adjectif(ph[k]):
            k += 1
        suite = ph[k]
        if suite is None or suite.bas not in ("qui", "que", "qu'", "qu’", ".", "!", "?") \
                or any(y.bas in ("et", "ou", "ni", ",") for y in m[i + 2:k + 4]):
            continue  # coordination (« Ce sont mon frère et ma sœur ») ou suite non reconnue
        c_est = "C’est" if x.texte[:1].isupper() else "c’est"
        yield Signalement(x.debut, s.fin, [c_est], "G21_CE_SONT", "grammaire", "Accord du verbe",
                          f"« {d.texte} {n.texte} » est au singulier : « c’est ».")


# --- G22 : « ce qui » sujet impose le singulier (« ce qui portent » → « porte ») -----------------
def g22_ce_qui(ph: Phrase) -> Iterator[Signalement]:
    for i, x in enumerate(ph.mots):
        q = ph[i + 1]
        if x.bas not in ("ce", "c'") or q is None or q.bas != "qui":
            continue
        k = i + 2
        while ph[k] is not None and ph.mots[k].bas in ("ne", "n'", "n’", "me", "m'", "te", "t'", "se", "s'", "s’",
                                                     "nous", "vous", "lui", "leur", "y", "en", "le", "la", "l'", "les"):
            k += 1
        v = ph[k]
        if not _verbe_fini(v):
            continue
        assert v is not None
        vl = [a for a in v.lect("VER") if a.est_verbe_conjugue]
        if not vl or not all(a.personne == "3p" for a in vl):
            continue
        props = _accord_verbe(v, "s")
        if props:
            yield Signalement(v.debut, v.fin, props[:3], "G22_CE_QUI", "grammaire", "Accord du verbe",
                              "Après « ce qui », le verbe se met à la 3e personne du singulier.")


# --- G23 : homophones grammaticaux (« ou/où » interrogatif indirect, « c'est/s'est », « mais/mes »,
# accord de « quel » attribut) ----------------------------------------------------------------
VERBES_INTERROGATION = {"savoir", "ignorer", "demander", "indiquer", "préciser", "comprendre", "expliquer",
                        "oublier", "chercher", "montrer", "dire", "deviner", "voir", "vérifier", "rappeler"}
_NEGATIONS = {"pas", "plus", "jamais", "guère", "point", "bien", "toujours", "vraiment", "même"}


def _verbe_interrogation(ph: Phrase, i: int) -> bool:
    """Le mot avant i (négation ou adverbe sautés) est un verbe d'interrogation indirecte
    (« je ne sais pas ou il… », « dites-moi ou… »)."""
    k = i - 1
    while ph[k] is not None and ph.mots[k].bas in _NEGATIONS:
        k -= 1
    v = ph[k]
    if v is None or v.upos not in ("VERB", "AUX") or v.texte[:1].isupper() and k > 0:
        return False
    return any(a.lemme in VERBES_INTERROGATION for a in v.lect("VER"))


def g23_homophones_grammaticaux(ph: Phrase) -> Iterator[Signalement]:
    m = ph.mots
    for i, x in enumerate(m):
        b, p, s, s2 = x.bas, ph[i - 1], ph[i + 1], ph[i + 2]
        sig = None
        if b == "ou" and s is not None and s.bas in ("il", "elle", "on", "ils", "elles", "je", "j'", "tu", "nous",
                                                     "vous") \
                and _verbe_fini(s2) and _verbe_interrogation(ph, i) \
                and not any(a.lemme in ("croire", "penser", "sembler", "savoir") for a in s2.lect("VER")):
            sig = ("où", "Interrogation indirecte de lieu : « où » (adverbe), et non « ou » (conjonction).")
        elif b in ("c'", "c’") and s is not None and s.bas == "est" and p is not None \
                and p.bas in ("il", "elle", "on", "ne", "qui") and (p.bas != "qui" or _adj_ou_participe(s2)) \
                and (_adj_ou_participe(s2) or s2 is not None and s2.bas in ("pas", "jamais", "plus", "bien", "déjà")):
            if p.bas == "ne" and not (ph[i - 2] is not None and ph.mots[i - 2].bas in ("il", "elle", "on")):
                continue
            yield Signalement(x.debut, s.fin, [_casse(x.texte, "s’") + "est"], "G23_HOMOPHONES", "grammaire",
                              "Homophones", "Verbe pronominal : « s’est » (se + être), et non « c’est ».")
            continue
        elif b == "mais" and i == 0 and _nom(s) and not s.lect("VER") and not s.lect("ADJ") \
                and s.upos == "NOUN" and all(a.nombre == "p" for a in s.lect("NOM")) and _verbe_fini(s2):
            sig = ("mes", "Devant un nom sans déterminant, il faut le possessif « mes ».")
        elif b in ("quel", "quelle", "quels", "quelles") and (i == 0 or p is not None and p.upos == "PUNCT") \
                and s is not None and s.bas in ("est", "sont", "était", "étaient", "seront", "sera") \
                and s2 is not None and s2.upos == "DET":
            n = ph[i + 3]
            while _adjectif(n) and not _nom(n):
                n = ph[ph.mots.index(n) + 1] if n is not None else None
            if not _nom(n):
                continue
            assert n is not None
            lect = n.lect("NOM")
            genres = {a.genre for a in lect} - {"e", ""}
            nombres = {a.nombre for a in lect} - {"i", ""}
            nb_det = _nombre_det(s2)
            if nb_det:
                nombres = {nb_det}
            if len(genres) != 1 or len(nombres) != 1:
                continue
            g, nb = genres.pop(), nombres.pop()
            forme = "quel" + ("le" if g == "f" else "") + ("s" if nb == "p" else "")
            if forme != b:
                sig = (forme, f"« Quel » s’accorde avec le nom « {n.texte} ».")
        if sig:
            yield Signalement(x.debut, x.fin, [_casse(x.texte, sig[0])], "G23_HOMOPHONES", "grammaire", "Homophones",
                              sig[1])


# --- G24 : subjonctif après les locutions qui l'imposent (« il faut que », « bien que »…) ------
# Locutions (mots précédant « que », en minuscules) qui imposent le subjonctif.
LOCUTIONS_SUBJONCTIF = (
    ("il", "faut"), ("il", "faudra"), ("il", "faudrait"), ("il", "fallait"), ("bien",), ("pour",), ("afin",),
    ("avant",), ("sans",), ("à", "moins"), ("quoi",), ("jusqu'à", "ce"), ("jusqu’à", "ce"), ("en", "attendant"),
    ("il", "se", "peut"), ("je", "veux"), ("je", "souhaite"), ("nous", "souhaitons"), ("il", "importe"),
    ("je", "doute"), ("bien", "qu"), ("pour", "qu"),
)
ADJECTIFS_SUBJONCTIF = {"nécessaire", "important", "indispensable", "essentiel", "souhaitable", "urgent", "impératif",
                        "préférable", "primordial", "obligatoire", "possible", "impossible", "normal", "dommage",
                        "regrettable", "temps", "utile", "inutile", "vital", "capital"}
SUJETS_SINGULIERS = {"chacun", "personne", "quelqu'un", "quelqu’un", "rien", "tout", "cela", "ceci", "ça"}


def _declenche_subjonctif(ph: Phrase, q: int) -> bool:
    """Le « que » d'indice q suit une locution qui impose le subjonctif."""
    av = [ph.mots[k].bas for k in range(max(0, q - 3), q)]
    for loc in LOCUTIONS_SUBJONCTIF:
        if tuple(av[-len(loc):]) == loc and (q - len(loc) == 0 or ph.mots[q - len(loc) - 1].bas in DEBUT_PROP
                                              or ph.mots[q - len(loc) - 1].upos in ("PUNCT", "CCONJ", "ADV")):
            return True
    # « il est nécessaire que », « il sera indispensable que »
    return (len(av) >= 3 and av[-3] == "il" and av[-2] in ("est", "était", "sera", "serait", "semble", "paraît")
            and av[-1] in ADJECTIFS_SUBJONCTIF)


def _sujet_subjonctif(ph: Phrase, k: int) -> tuple[str, int]:
    """Personne du sujet qui commence au mot k et indice du mot qui le suit ; (« », k) sinon."""
    x = ph[k]
    if x is None:
        return "", k
    if x.bas in SUJETS:
        return SUJETS[x.bas], k + 1
    if x.bas == "tout" and ph[k + 1] is not None and ph.mots[k + 1].bas == "le" and ph[k + 2] is not None \
            and ph.mots[k + 2].bas == "monde":
        return "3s", k + 3
    if x.bas in SUJETS_SINGULIERS:
        return "3s", k + 1
    if x.upos == "DET":
        nb = _nombre_det(x)
        n = ph[k + 1]
        if nb and _nom(n) and ph[k + 2] is not None and (_verbe_fini(ph[k + 2]) or ph.mots[k + 2].bas in CLITIQUES):
            return ("3s" if nb == "s" else "3p"), k + 2
    return "", k


def g24_subjonctif(ph: Phrase) -> Iterator[Signalement]:
    m = ph.mots
    lx = lexique()
    for q, x in enumerate(m):
        if x.bas not in ("que", "qu'", "qu’") or not _declenche_subjonctif(ph, q):
            continue
        pers, k = _sujet_subjonctif(ph, q + 1) if x.bas == "que" else ("", q + 1)
        if x.bas != "que":  # « qu'il », « qu'elle », « qu'on »
            s = ph[q + 1]
            if s is None or s.bas not in ("il", "elle", "on", "ils", "elles"):
                continue
            pers, k = SUJETS[s.bas], q + 2
        if not pers:
            continue
        while ph[k] is not None and m[k].bas in CLITIQUES:
            k += 1
        v = ph[k]
        if not _verbe_fini(v):
            continue
        assert v is not None
        lect = [a for a in v.lect("VER") if a.est_verbe_conjugue]
        if not lect or any(a.mode == "spre" for a in v.lect("VER")):
            continue  # forme déjà compatible avec le subjonctif (« qu'il évite »)
        indicatifs = [a for a in lect if a.mode in ("ipre", "ifut") and a.personne == pers]
        if not indicatifs or not all(a.mode in ("ipre", "ifut", "impe") for a in lect):
            continue
        props = _uniq([f for a in indicatifs for f in lx.flechir(a.lemme, "VER", mode="spre", personne=pers)])
        if props:
            yield Signalement(v.debut, v.fin, props[:3], "G24_SUBJONCTIF", "conjugaison", "Subjonctif",
                              "Cette locution impose le subjonctif.")


# --- G25 : impératif sans « s » (« Offres un café » → « Offre ») et locutions figées fautives ----
# Locutions toujours fautives sous cette forme : (mots en minuscules, correction).
LOCUTIONS_FAUTIVES: tuple[tuple[tuple[str, ...], str, str], ...] = (
    (("à", "jeune"), "à jeun", "« À jeun » : sans avoir mangé (« jeune » est l’adjectif ou le nom)."),
    (("jeu", "d'", "échec"), "jeu d’échecs", "Le jeu se nomme « les échecs » : « jeu d’échecs »."),
    (("jeu", "d’", "échec"), "jeu d’échecs", "Le jeu se nomme « les échecs » : « jeu d’échecs »."),
    (("en", "raisons", "de"), "en raison de", "Locution invariable : « en raison de »."),
    (("plutôt", "que", "prévu"), "plus tôt que prévu", "Comparaison de temps : « plus tôt que prévu »."),
    (("quelque", "soit"), "quel que soit", "« Quel que soit » : « quel » s’accorde avec le sujet de « être »."),
    (("malgré", "que"), "bien que", ""),  # laissé au style (S1) : jamais signalé ici
)
IMPERATIF_E = {"offrir", "ouvrir", "couvrir", "découvrir", "recouvrir", "souffrir", "cueillir", "accueillir",
               "recueillir", "assaillir", "tressaillir"}


def g25_imperatif_locutions(ph: Phrase) -> Iterator[Signalement]:
    m = ph.mots
    bas = [x.bas for x in m]
    for i in range(len(m)):
        for loc, corr, msg in LOCUTIONS_FAUTIVES:
            if not msg or tuple(bas[i:i + len(loc)]) != loc:
                continue
            if loc[0] == "quelque":
                d = ph[i + 2]
                if d is None or d.bas not in ("le", "la", "l'", "l’", "un", "une", "ce", "cet", "cette", "son", "sa",
                                              "mon", "ma", "ton", "ta", "votre", "notre", "leur"):
                    continue
                if d.bas in ("la", "une", "cette", "sa", "ma", "ta"):
                    corr = "quelle que soit"
                elif d.bas in ("le", "un", "ce", "cet", "son", "mon", "ton"):
                    corr = "quel que soit"
                else:
                    n = ph[i + 3]
                    g = {a.genre for a in lexique().analyser(n.texte) if a.cat == "NOM"} if n is not None else set()
                    if g not in ({"m"}, {"f"}):
                        continue
                    corr = "quelle que soit" if g == {"f"} else "quel que soit"
            debut, fin = m[i].debut, m[i + len(loc) - 1].fin
            yield Signalement(debut, fin, [_casse(m[i].texte, corr)], "G25_LOCUTION", "grammaire", "Homophones", msg)
    # Impératif 2e personne du singulier des verbes en -er (et « offrir », « cueillir »…) : sans « s ».
    if len(m) >= 3 and m[-1].texte in (".", "!"):
        v, s = m[0], m[1]
        lect = [a for a in lexique().analyser(v.texte) if a.cat == "VER" and a.est_verbe_conjugue]
        if (v.bas.endswith("es") and lect and all(a.mode in ("ipre", "spre") and a.personne == "2s" for a in lect)
                and all(a.lemme.endswith("er") or a.lemme in IMPERATIF_E for a in lect)
                and (s.upos == "DET" or s.bas in ("à", "au", "aux")
                     and not any(a.cat == "NOM" for a in lexique().analyser(v.texte)))
                and s.jeton.genre == "mot"
                and not any(x.bas in ("tu", "t'", "t’", "-tu") for x in m)):
            forme = v.texte[:-1]
            if lexique().existe(forme.lower()):
                yield Signalement(v.debut, v.fin, [forme], "G25_IMPERATIF", "conjugaison", "Impératif",
                                  "À l’impératif, les verbes en -er (et « offrir », « cueillir »…) ne prennent pas "
                                  "de « s » à la 2e personne du singulier (sauf devant « en » et « y »).")


REGLES: list[Callable[[Phrase], Iterator[Signalement]]] = [
    g1_det_nom, g2_adj, g3_sujet_verbe, g4_aux_participe, g5_infinitif, g6_homophones, g7_quantite, g8_nom_adj,
    g9_sujet_nominal, g10_infinitif_conjugue, g11_infinitif_participe, g12_homophones, g13_attribut,
    g14_participe_cod, g15_quantite_verbe, g16_homophones_structure,
    g17_coordination_pronominaux, g18_participe_les, g19_sujet_inverse,
    g20_tout_adverbe, g21_ce_sont, g22_ce_qui, g23_homophones_grammaticaux,
    g24_subjonctif, g25_imperatif_locutions,
]
