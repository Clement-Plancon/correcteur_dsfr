"""Moteur linguistique propre (ADR 0018) : lexique, tokenisation, étiquetage, règles, mots inconnus.

Chaque règle est testée sur au moins une phrase fautive (détection et proposition attendues) et
sur sa version correcte ou un contexte piège (aucun signalement : abstention).
"""

import pytest

from correcteur.linguistique import moteur
from correcteur.linguistique.etiqueteur import etiqueteur
from correcteur.linguistique.inconnus import derive_valide, faute_vraisemblable, suggestions_lexique
from correcteur.linguistique.lexique import analyser_tags, lexique
from correcteur.linguistique.tokenisation import jetons, phrases
from correcteur.models import Agreement, Kind, Source
from correcteur.orchestrator.categories import GRAMMALECTE_TYPES
from correcteur.orchestrator.merge import Candidate
from correcteur.orchestrator.policy import apply_policy


def sig(texte: str) -> list[tuple[str, list[str], str]]:
    return [(texte[s.debut:s.fin], s.propositions, s.regle) for s in moteur.signalements(texte)]


# --- Ressources -----------------------------------------------------------------------------
def test_lexique_formes_et_flexions():
    lx = lexique()
    assert lx.existe("maison") and not lx.existe("mainenant")
    assert lx.frequence("maison") > lx.frequence("maisonnette")
    assert lx.flechir("cheval", "NOM", nombre="p") == ["chevaux"]
    # Une étiquette multi-personnes donne une analyse par personne.
    assert {(a.personne, a.mode) for a in lx.analyser("peux")} == {("1s", "ipre"), ("2s", "ipre")}


def test_analyse_des_etiquettes_auxiliaire():
    (a,) = [x for x in analyser_tags("tomber", "v1_it___e_ ppas adj mas sg") if x.cat == "VER"]
    assert (a.mode, a.personne, a.aux, a.genre, a.nombre) == ("ppas", "", "e", "m", "s")


def test_tokenisation_elisions_traits_insecables():
    t = "Aujourd'hui, l'arbre donne-t-il quelqu'un peut-être ?"
    assert [j.texte for j in jetons(t)] == [
        "Aujourd'hui", ",", "l'", "arbre", "donne", "-t-il", "quelqu'un", "peut-être", "?"]
    js = jetons("Le chat.", decalage=10)
    assert (js[1].debut, js[1].fin) == (13, 17)
    assert len(phrases("Il pleut. Elle sort ! Fin")) == 3


def test_etiqueteur():
    assert etiqueteur().etiqueter(["Le", "chat", "mange", "la", "souris", "."]) == [
        "DET", "NOUN", "VERB", "DET", "NOUN", "PUNCT"]


# --- Règles : détections ----------------------------------------------------------------------
@pytest.mark.parametrize(("texte", "mot", "proposition", "regle"), [
    ("Les chat dorment.", "chat", "chats", "G1_DET_NOM"),
    ("Les enfant du village chantent.", "enfant", "enfants", "G1_DET_NOM"),
    ("Une maison blanches.", "blanches", "blanche", "G2_ADJ"),
    ("Nous mange une pomme.", "mange", "mangeons", "G3_SUJET_VERBE"),
    ("Tu peut venir.", "peut", "peux", "G3_SUJET_VERBE"),
    ("Il partirent tôt.", "Il partirent", "Ils partirent", "G3_SUJET_VERBE"),
    ("Il a mangez une pomme.", "mangez", "mangé", "G4_AUX_PARTICIPE"),
    ("Elle doit mangé.", "mangé", "manger", "G5_INFINITIF"),
    ("Ils son partis.", "son", "sont", "G6_HOMOPHONES"),
    ("Il à raison.", "à", "a", "G6_HOMOPHONES"),
    ("Il y a peut de monde.", "peut", "peu", "G6_HOMOPHONES"),
    ("Quand à moi, je reste.", "Quand", "Quant", "G6_HOMOPHONES"),
    ("Tout les enfants jouent.", "Tout", "Tous", "G6_HOMOPHONES"),
    ("Un grand nombre de personne attend.", "personne", "personnes", "G7_QUANTITE"),
    ("Elle travaille sans moyens financier.", "moyens financier", "moyens financiers", "G8_NOM_ADJ"),
    ("Pour manges, il faut cuisiner.", "manges", "manger", "G10_INFINITIF"),
    ("Il est rouge, voir écarlate.", "voir", "voire", "G12_HOMOPHONES"),
    ("Le dossier envoyer par le service est complet.", "envoyer", "envoyé", "G11_INFINITIF_PARTICIPE"),
    ("Les agents qui travailler ici sont partis.", "travailler", "travaillent", "G11_INFINITIF_PARTICIPE"),
    ("Ce formulaire est a renvoyer.", "a", "à", "G6_HOMOPHONES"),
    ("Elles sont parti hier.", "parti", "parties", "G13_ATTRIBUT"),
    ("Les enfants sont fatigué.", "fatigué", "fatigués", "G13_ATTRIBUT"),
    ("La porte est fermé.", "fermé", "fermée", "G13_ATTRIBUT"),
    # G9 : sujet nominal séparé du verbe par une chaîne de compléments.
    ("La configuration des différents serveurs de l’infrastructure doivent être revue.",
     "doivent", "doit", "G9_SUJET_NOMINAL"),
    ("L’augmentation des concentrations de gaz à effet de serre expliquent le réchauffement.",
     "expliquent", "explique", "G9_SUJET_NOMINAL"),
    ("Le nombre de demandes déposées par les entreprises ont doublé.", "ont", "a",
     "G9_SUJET_NOMINAL"),
    ("La liste des pièces versées au dossier ont été communiquée.", "ont", "a",
     "G9_SUJET_NOMINAL"),
    # G14 : participe passé avec « avoir », COD « que » placé avant.
    ("Les remarques que vous avez fait ont été prises en compte.", "fait", "faites", "G14_PARTICIPE_COD"),
    ("La lettre que j'ai écrit hier est partie.", "écrit", "écrite", "G14_PARTICIPE_COD"),
    ("Les mesures que le gouvernement a annoncé seront appliquées.", "annoncé", "annoncées",
     "G14_PARTICIPE_COD"),
    ("Les erreurs que nous n'avons pas corrigé subsistent.", "corrigé", "corrigées", "G14_PARTICIPE_COD"),
    ("La réponse que vous m'avez adressé est arrivée.", "adressé", "adressée", "G14_PARTICIPE_COD"),
    # G15 : adverbe de quantité + de + nom pluriel, sujet du verbe.
    ("Beaucoup de gens pense que c'est faux.", "pense", "pensent", "G15_QUANTITE_VERBE"),
    ("Peu de communes de la région dispose d'un service.", "dispose", "disposent", "G15_QUANTITE_VERBE"),
    ("La plupart des agents est partie.", "est", "sont", "G15_QUANTITE_VERBE"),
    ("Bon nombre d'agents souhaite partir.", "souhaite", "souhaitent", "G15_QUANTITE_VERBE"),
    # G16 : homophones décidés par la structure de la phrase.
    ("Le service et fermé le samedi.", "et", "est", "G16_HOMOPHONES"),
    ("Nous avons reçu le devis est la facture correspondante.", "est", "et", "G16_HOMOPHONES"),
    ("Il fait froid est humide depuis lundi.", "est", "et", "G16_HOMOPHONES"),
    ("Elle a corrigé ces propres erreurs.", "ces", "ses", "G16_HOMOPHONES"),
    ("Ses documents-ci doivent être signés.", "Ses", "Ces", "G16_HOMOPHONES"),
    ("Chacun peut donner son avis s’en crainte.", "s’en", "sans", "G16_HOMOPHONES"),
    ("Il a posé le dossier sûr la table.", "sûr", "sur", "G16_HOMOPHONES"),
    ("Il faut voir si la salle et libre.", "et", "est", "G16_HOMOPHONES"),
    ("Je crois que le dossier et complet.", "et", "est", "G16_HOMOPHONES"),
    # G23 : homophones grammaticaux.
    ("Je ne sais pas ou il habite.", "ou", "où", "G23_HOMOPHONES"),
    ("Il ne c'est pas trompé.", "c'est", "s’est", "G23_HOMOPHONES"),
    ("Elle c'est levée tôt.", "c'est", "s’est", "G23_HOMOPHONES"),
    ("Mais amis arrivent demain.", "Mais", "Mes", "G23_HOMOPHONES"),
    ("Quelle sont les règles ?", "Quelle", "Quelles", "G23_HOMOPHONES"),
    ("Quel est la date limite ?", "Quel", "Quelle", "G23_HOMOPHONES"),
    # G24 : subjonctif imposé par la locution.
    ("Il est nécessaire que tout le monde peut s’exprimer.", "peut", "puisse", "G24_SUBJONCTIF"),
    ("Il faut que tu viens demain.", "viens", "viennes", "G24_SUBJONCTIF"),
    ("Bien qu'il est malade, il travaille.", "est", "soit", "G24_SUBJONCTIF"),
    ("Il faut que les agents sont informés.", "sont", "soient", "G24_SUBJONCTIF"),
    # G25 : impératif et locutions figées.
    ("Offres un café à nos invités.", "Offres", "Offre", "G25_IMPERATIF"),
    ("Envoies le dossier.", "Envoies", "Envoie", "G25_IMPERATIF"),
    ("Le patient doit rester à jeune.", "à jeune", "à jeun", "G25_LOCUTION"),
    ("Le jeu d’échec se répand.", "jeu d’échec", "jeu d’échecs", "G25_LOCUTION"),
    ("Elle est arrivée plutôt que prévu.", "plutôt que prévu", "plus tôt que prévu", "G25_LOCUTION"),
    ("Quelque soit la décision, nous suivrons.", "Quelque soit", "Quelle que soit", "G25_LOCUTION"),
    # G10 et G15 : adverbes et pronoms intercalés.
    ("Il ne peut donc plus évite le combat.", "évite", "éviter", "G10_INFINITIF"),
    ("Bon nombre d’habitants s’oppose au projet.", "oppose", "opposent", "G15_QUANTITE_VERBE"),
    # G17 : coordination avec un pronom, « chacun des », participes des pronominaux.
    ("Ma collègue et moi sont disponibles jeudi.", "sont", "sommes", "G17_COORDINATION"),
    ("Vous et votre équipe sont invités à la présentation.", "sont", "êtes", "G17_COORDINATION"),
    ("Chacun des élèves doivent présenter un exposé.", "doivent", "doit", "G17_CHACUN"),
    ("Les parties se sont engagé à garder le secret.", "engagé", "engagées", "G17_PRONOMINAL"),
    ("Les élèves se sont inscrit en ligne.", "inscrit", "inscrits", "G17_PRONOMINAL"),
    # G18 : participe avec « avoir » après le pronom COD « les ».
    ("Ces documents, je les ai lu hier.", "lu", "lus", "G18_PARTICIPE_LES"),
    ("Je ne les ai pas trouvé.", "trouvé", "trouvées", "G18_PARTICIPE_LES"),
    # G19 : sujet inversé après un complément circonstanciel.
    ("Dans ce répertoire se trouve les fichiers de configuration.", "trouve", "trouvent",
     "G19_SUJET_INVERSE"),
    ("Parmi les invités figurait les représentants des syndicats.", "figurait", "figuraient",
     "G19_SUJET_INVERSE"),
    # G20 : « tout » adverbe variable devant un adjectif féminin à initiale consonantique.
    ("Les filles sont tout surprises de la nouvelle.", "tout", "toutes", "G20_TOUT_ADVERBE"),
    ("Elle est tout contente.", "tout", "toute", "G20_TOUT_ADVERBE"),
    # G21 : « ce sont » devant un groupe singulier.
    ("Ce sont mon frère qui m’a conseillé ce livre.", "Ce sont", "C’est", "G21_CE_SONT"),
    # G22 : « ce qui » ; G1/G2 étendues (adjectif antéposé, intensif).
    ("Les occlusives sont aspirées, ce qui portent le nombre à dix.", "portent", "porte", "G22_CE_QUI"),
    ("Il implique de nombreuses propriétés très utile.", "utile", "utiles", "G2_ADJ"),
    ("Les jeunes fille dansent.", "fille", "filles", "G1_DET_NOM"),
])
def test_regle_detecte(texte, mot, proposition, regle):
    trouves = sig(texte)
    assert any(m == mot and proposition in p and r == regle for m, p, r in trouves), trouves


# --- Règles : abstention (phrases correctes ou contextes pièges) -------------------------------
@pytest.mark.parametrize("texte", [
    "Les chats dorment.",
    "Une maison blanche.",
    "Nous mangeons une pomme.",
    "Le directeur nous parle.",  # « nous » complément
    "Il a mangé une pomme.",
    "Elle doit manger.",
    "Ils sont partis.",
    "Il a raison.",
    "Tu peux venir.",
    "Il y a peu de monde.",
    "Il peut de nouveau venir.",
    "Il n'y a personne.",
    "Quant à moi, je reste.",
    "Tous les enfants jouent.",
    "Un grand nombre de personnes attend.",
    "Le groupe d'édition publie.",  # nom collectif non quantitatif
    "Le chat et le chien dorment.",  # sujets coordonnés
    "Les enfants du village chantent.",
    "Pour manger, il faut cuisiner.",
    "Il est rouge, voire écarlate.",
    "Va voir ci-dessous.",
    "Le livre est lu par les élèves.",
    "Ils sont très heureux.",
    "Elle n'est pas prête.",
    "Il est arrivé une chose.",
    "La plupart sont partis.",
    "La France est devenue riche.",
    "Elle est fonction de la taille.",
    "Vous qui connaissez bien la région, que nous conseillez-vous ?",  # sujet inversé
    "Je vous remercie et vous souhaite une bonne journée.",  # « vous » complément
    "Les remarques que vous avez faites ont été prises en compte.",  # « faites » participe
    "Nos concurrents excellent aussi.",  # verbe homographe d'un adjectif
    "Le spectacle dure deux heures.",
    "La liste des pièces versées au dossier a été communiquée.",
    "Les résultats des analyses menées par le laboratoire montrent une baisse.",
    "Le directeur des services et ses adjoints sont arrivés.",  # coordination
    "Un grand nombre de demandes ont été déposées.",  # collectif indéfini : accord libre
    "L’ensemble des agents ont voté.",  # accord par le sens admis
    "L’un des agents a signé.",
    "Le président de la commission des finances a salué le travail.",
    "Les documents que le service a transmis sont incomplets.",
    "Les heures que j'ai dormi m'ont reposé.",  # verbe intransitif
    "La chanson que j'ai entendu chanter était belle.",  # participe suivi d'un infinitif
    "Les lettres que j'ai fait envoyer sont arrivées.",
    "Les efforts qu'il a fallu sont importants.",
    "La liste des agents que nous avons reçus est longue.",  # antécédent ambigu
    "L'idée que vous avez eu raison me plaît.",  # « que » conjonction
    "Plus de livres que je n'en ai lu.",  # COD « en »
    "La somme que ce bien a coûté est élevée.",
    "La personne que j'ai cru honnête m'a trompé.",
    "Beaucoup de temps est perdu.",  # nom singulier
    "Peu de monde est venu.",
    "Beaucoup de gens pensent que c'est faux.",
    "Combien de personnes attend-on ?",
    "Beaucoup de gens que je connais pensent ainsi.",
    "Le rapport qu'il a rédigé est clair.",
    "Ce que nous avons vu est la preuve.",
    "Il pense que le budget est la priorité.",
    "Le rouge et noir.",
    "Bien sûr les enfants viendront.",
    "Il s’en va demain.",
    "Pour s’en servir, il faut lire la notice.",
    "Ils sont partis quand la nuit est tombée.",
    "Le filtre était actif → tout mot à majuscule est protégé.",
    "Ma collègue et moi sommes disponibles jeudi.",
    "Pierre et moi partons demain.",
    "Chacun des élèves doit présenter un exposé.",
    "Elle s'est lavé les mains.",  # complément d'objet après le participe
    "Ils se sont parlé longtemps.",  # réfléchi complément indirect
    "Elles se sont succédé à la tribune.",
    "Ils se sont demandé si tout irait bien.",
    "La directrice s'est rendu compte de l'erreur.",
    "Les ministres se sont réunis hier.",
    "Je les ai vu partir.",  # participe suivi d'un infinitif
    "Traité comme une césure et retiré.",  # G16 : comparaison
    "La maison et le jardin sont vendus.",
    "Tu viens ou tu restes ?",  # G23 : alternative
    "Je sais ou je crois savoir.",
    "Qui c'est ?",
    "Il dit que c'est fini.",
    "Mais enfin, que faites-vous ?",
    "Quels sont les délais ?",
    "Quelle est la règle ?",
    "Il faut que nous partions.",  # G24 : subjonctif correct
    "Je pense que tu viens demain.",  # G24 : indicatif après « penser que »
    "Il est clair que tu viens.",
    "Il faut qu'on fasse vite.",
    "Postes à pourvoir.",  # G25 : titre nominal
    "Offres d'emploi publiées.",
    "Tu manges une pomme.",
    "Donnes-en un peu.",
    "Il ne peut pas tout dire.",  # G10
    "Il doit bien le savoir.",
    "Elle travaille sans moyens financiers.",  # G8 : accord correct
    "Les traits d'union insécables sont conservés.",  # G8 : l'adjectif qualifie le nom tête
    "Le dossier envoyé par le service est complet.",  # G11 : participe correct
    "Il faut le faire valider par la direction.",  # G11 : infinitif après un verbe
    "Je les ai fait venir.",
    "Il les a aidé à partir.",
    "Ces documents, je les ai lus hier.",
    "Dans ce cas, envoie les documents.",  # impératif et complément d'objet
    "Dans ce cas, pousse les cartons.",
    "Dans ce dossier, il manque les pièces.",
    "Au fond du couloir se trouve le bureau.",
    "Elles sont tout étonnées.",  # devant voyelle : invariable
    "Elle est tout entière à son travail.",
    "Ils sont tout petits.",
    "C'est tout bête.",
    "Ce sont mon frère et ma sœur qui viennent.",  # antécédent coordonné de « qui » (G9, G21)
    "Ce sont mon père, ma mère et mon frère qui décident.",
    "Ce sont des choses qui arrivent.",
    "Tout ce qui brille n'est pas or.",
    "Ils résolvent les incidents grâce à une procédure éprouvée.",
    "Le modèle masqué ne les traite pas.",  # « les » pronom devant un verbe
    "La précision par accord des moteurs stable.",  # adjectif rapporté au nom tête
])
def test_regle_s_abstient(texte):
    assert sig(texte) == []


def test_desactivation_et_positions():
    t = "Bonjour. Les chat dorment."
    (s,) = moteur.signalements(t)
    assert t[s.debut:s.fin] == "chat"
    assert moteur.signalements(t, regles_desactivees={"G1_DET_NOM"}) == []
    (c,) = moteur.scan(t)
    assert c.sources[0].engine == "propre" and c.replacements == ["chats"]


# --- Mots inconnus (politique P7) ----------------------------------------------------------
def test_inconnus_derivation_et_suggestions():
    assert derive_valide("anticonstitutionnel")
    assert not derive_valide("xqzt")
    assert suggestions_lexique("toujour") == ("toujours",)
    assert suggestions_lexique("mainenant") == ("maintenant",)
    assert faute_vraisemblable("mainenant", ["maintenant"])
    assert not faute_vraisemblable("mainenant", [])


def _cand(texte: str, mot: str, props: list[str]) -> Candidate:
    s = texte.index(mot)
    return Candidate(s, s + len(mot), mot, props, GRAMMALECTE_TYPES["spell"], "",
                     [Source(engine=e, rule_id="R") for e in ("languagetool", "grammalecte")], "R",
                     Agreement.UNANIME)


def test_p7_faute_probable_reste_erreur_mot_rare_devient_suggestion():
    t = "Il viendra mainenant avec son hyperconnectivité."
    moteurs = {"languagetool", "grammalecte"}
    (faute,) = apply_policy(t, [_cand(t, "mainenant", ["mainte nant"])], moteurs)
    assert faute.cls.kind == Kind.ERREUR and faute.replacements[0] == "maintenant"
    (rare,) = apply_policy(t, [_cand(t, "hyperconnectivité", ["hyper connectivité"])], moteurs)
    assert rare.cls.kind == Kind.SUGGESTION and rare.cls.subcategory == "Formation régulière (à vérifier)"


def test_p7_majuscule_de_nom_propre_reste_erreur():
    t = "Le plan vigipirate est renforcé."
    (c,) = apply_policy(t, [_cand(t, "vigipirate", ["Vigipirate"])], {"languagetool", "grammalecte"})
    assert c.cls.kind == Kind.ERREUR and c.replacements[0] == "Vigipirate"


# --- Style (remarques facultatives) ---------------------------------------------------------
@pytest.mark.parametrize(("texte", "empan", "proposition", "sous_categorie"), [
    ("Prenez l’ascenseur pour monter en haut.", "monter en haut", "monter", "Pléonasmes"),
    ("Ils montaient en haut chaque soir.", "montaient en haut", "montaient", "Pléonasmes"),
    ("Au jour d’aujourd’hui, rien n’est fait.", "Au jour d’aujourd’hui", "Aujourd’hui", "Pléonasmes"),
    ("Les collègues doivent s’entraider mutuellement.", "s’entraider mutuellement", "s’entraider", "Pléonasmes"),
    ("Ces pannes impactent les services.", "impactent", "affectent", "Anglicismes"),
    ("La deadline est fixée à vendredi.", "deadline", "date limite", "Anglicismes"),
    ("Malgré qu’il pleuve, le marché aura lieu.", "Malgré qu’il", "Bien qu’il", "Tours critiqués"),
    ("Il faut pallier à ce manque.", "pallier à", "pallier", "Tours critiqués"),
])
def test_style_motifs(texte, empan, proposition, sous_categorie):
    sigs = [s for s in moteur.signalements(texte) if s.categorie == "style"]
    assert any(texte[s.debut:s.fin] == empan and proposition in s.propositions and s.sous_categorie == sous_categorie
               for s in sigs), [(texte[s.debut:s.fin], s.propositions) for s in sigs]


@pytest.mark.parametrize("texte", [
    "Ils montent en haut de la tour.",  # complément de lieu
    "Les empreintes digitales sont relevées.",
    "Le manager de l'équipe est parti.",  # nom, pas le verbe
    "Il monte l'escalier.",
])
def test_style_abstention(texte):
    assert [s for s in moteur.signalements(texte) if s.categorie == "style"] == []


def test_style_repetition_et_phrase_longue():
    t = "Le rapport présente le rapport annuel."
    assert [s.regle for s in moteur.signalements(t)] == ["S2_REPETITION"]
    longue = "Il court " + " ".join(["vite"] * 45) + "."
    assert any(s.regle == "S3_PHRASE_LONGUE" for s in moteur.signalements(longue))
    (c,) = [c for c in moteur.scan(t)]
    assert c.cls.kind == Kind.SUGGESTION and c.cls.subcategory == "Répétitions"


# --- C1 : classifieur de confusions d'homophones ----------------------------------------------
@pytest.mark.parametrize(("texte", "mot", "proposition"), [
    ("Les enfants on faim.", "on", "ont"),
    ("Elle a mis sont manteau.", "sont", "son"),
    ("On a du partir tôt.", "du", "dû"),
])
def test_confusion_detection(texte, mot, proposition):
    assert (mot, [proposition], "C1_CONFUSION") in sig(texte)


@pytest.mark.parametrize("texte", [
    "Les enfants ont faim.", "Elle a mis son manteau.", "On a dû partir tôt.", "Je sais où il habite.",
    "Il a mangé du pain.", "La Défense est un quartier d'affaires.",
])
def test_confusion_abstention(texte):
    assert [s for s in sig(texte) if s[2] == "C1_CONFUSION"] == []
