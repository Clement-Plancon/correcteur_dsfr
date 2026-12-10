#!/usr/bin/env python3
"""Inventaire et retrait ciblé du cache de construction Docker propre à ce projet.

La validation de publication reconstruit toutes les images sans cache : chaque exécution ajoute
plusieurs gigaoctets au cache de construction (BuildKit) de l'hôte. Sur un hôte partagé, une
purge globale (`docker builder prune`) supprimerait aussi le cache des autres projets.

Ce script ne retient que les entrées produites par une instruction (RUN, COPY, ADD) d'un
Dockerfile de ce dépôt, dans n'importe quelle version de son historique Git, et les retire une à
une par identifiant. Il ne retire jamais : les images de base téléchargées, les contextes de
construction, les entrées utilisées par une image ou un conteneur (non récupérables), ni aucune
entrée dont l'instruction n'appartient pas à ce dépôt.

    python3 scripts/cache-construction.py               inventaire (rien n'est supprimé)
    python3 scripts/cache-construction.py --appliquer   retrait des entrées retenues
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
DOCKERFILES = (
    "backend/Dockerfile",
    "frontend/Dockerfile",
    "services/convertisseur/Dockerfile",
    "services/grammalecte/Dockerfile",
    "services/ia/Dockerfile",
    "services/languagetool/Dockerfile",
)
# Longueur comparée : assez pour distinguer une instruction, sans dépendre d'une troncature.
PREFIXE = 60
# Une instruction courte et générique (« COPY . . », « COPY package.json … ») pourrait venir
# d'un autre projet : n'est retenue qu'une instruction longue ou citant un chemin du projet.
LONGUEUR_SPECIFIQUE = 40
MARQUEURS = ("correcteur", "languagetool", "grammalecte", "lt-config", "bibliotheques",
             "/opt/service", "/opt/llama", "/opt/venv", "nginx/", "vendor/", "build_ca",
             "server.properties", "tessdata", "libreoffice")


def normaliser(texte: str) -> str:
    return re.sub(r"\s+", " ", texte).strip()


def _versions(chemin: str) -> list[str]:
    """Contenu actuel du Dockerfile, et toutes ses versions si l'on est à la racine d'un dépôt Git."""
    textes = []
    fichier = RACINE / chemin
    if fichier.is_file():
        textes.append(fichier.read_text(encoding="utf-8", errors="replace"))
    racine_git = subprocess.run(["git", "-C", str(RACINE), "rev-parse", "--show-toplevel"],
                                check=False, capture_output=True, text=True).stdout.strip()
    if racine_git and Path(racine_git).resolve() == RACINE:
        revs = subprocess.run(["git", "-C", str(RACINE), "log", "--all", "--format=%H", "--", chemin],
                              check=False, capture_output=True, text=True).stdout.split()
        for rev in revs:
            r = subprocess.run(["git", "-C", str(RACINE), "show", f"{rev}:{chemin}"],
                               check=False, capture_output=True, text=True)
            if r.returncode == 0:
                textes.append(r.stdout)
    return textes


def instructions_du_projet() -> set[str]:
    """Début normalisé de chaque instruction RUN, COPY et ADD des Dockerfile (et de leur historique)."""
    vus: set[str] = set()
    for chemin in DOCKERFILES:
        for brut in _versions(chemin):
            texte = re.sub(r"\\\n", " ", brut)
            for ligne in texte.splitlines():
                m = re.match(r"\s*(RUN|COPY|ADD)\s+(.*)", ligne)
                if not m:
                    continue
                corps = m.group(2)
                # Options de RUN (--mount=…, --network=…) absentes de la commande exécutée.
                commande = re.sub(r"^(--\S+\s+)*", "", corps) if m.group(1) == "RUN" else corps
                vus.add(normaliser(f"{m.group(1)} {corps}")[:PREFIXE])
                vus.add(normaliser(commande)[:PREFIXE])
    return {i for i in vus
            if len(i) >= LONGUEUR_SPECIFIQUE or any(m in i.lower() for m in MARQUEURS)}


def entrees_du_cache() -> list[dict]:
    sortie = subprocess.run(["docker", "buildx", "du", "--verbose"],
                            capture_output=True, text=True, check=True).stdout
    entrees: list[dict] = []
    cur: dict = {}
    for ligne in sortie.splitlines():
        if not ligne.strip():
            if cur:
                entrees.append(cur)
            cur = {}
        elif ligne.startswith(" - "):  # élément de la liste « Parents: »
            cur.setdefault("parents", []).append(ligne[3:].strip())
        elif ":" in ligne:
            cle, valeur = ligne.split(":", 1)
            cur[cle.strip()] = valeur.strip()
    if cur:
        entrees.append(cur)
    return [e for e in entrees if "ID" in e]


def taille(texte: str) -> float:
    m = re.match(r"([\d.]+)\s*([kMGT]?)B", texte or "")
    return float(m.group(1)) * {"": 1, "k": 1e3, "M": 1e6, "G": 1e9, "T": 1e12}[m.group(2)] if m else 0.0


def appartient(description: str, instructions: set[str]) -> bool:
    d = normaliser(description)
    d = re.sub(r"^\[[^\]]*\]\s*", "", d)  # « [api 3/7] RUN … »
    d = re.sub(r"^mount / from exec /bin/sh -c\s*", "", d)  # couche produite par un RUN
    return bool(d) and d[:PREFIXE] in instructions


def selection(entrees: list[dict], instructions: set[str]) -> list[dict]:
    """Entrées du projet, dans un ordre de retrait des feuilles vers les racines.

    Est attribuée au projet une entrée produite par une instruction de ses Dockerfile, ou
    construite (directement ou non) au-dessus d'une telle entrée. Une entrée n'est retirée que si
    elle est récupérable et qu'aucune entrée conservée ne s'appuie sur elle.
    """
    par_id = {e["ID"]: e for e in entrees}
    enfants: dict[str, list[str]] = {}
    for e in entrees:
        for parent in e.get("parents", []):
            enfants.setdefault(parent, []).append(e["ID"])
    projet = {e["ID"] for e in entrees if appartient(e.get("Description", ""), instructions)}
    a_traiter = list(projet)
    while a_traiter:  # descendants des entrées du projet
        for enfant in enfants.get(a_traiter.pop(), []):
            if enfant not in projet:
                projet.add(enfant)
                a_traiter.append(enfant)
    candidats = {i for i in projet if par_id[i].get("Reclaimable") == "true"}
    changement = True
    while changement:  # une entrée qui porte une entrée conservée est conservée
        changement = False
        for i in list(candidats):
            if any(enfant not in candidats for enfant in enfants.get(i, [])):
                candidats.discard(i)
                changement = True
    ordre: list[dict] = []
    retires: set[str] = set()
    while len(retires) < len(candidats):
        for i in sorted(candidats - retires):
            if all(enfant in retires for enfant in enfants.get(i, [])):
                ordre.append(par_id[i])
                retires.add(i)
    return ordre


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--appliquer", action="store_true", help="retirer les entrées retenues")
    args = p.parse_args()
    instructions = instructions_du_projet()
    entrees = entrees_du_cache()
    retenues = selection(entrees, instructions)
    total = sum(taille(e.get("Size", "")) for e in entrees)
    part = sum(taille(e.get("Size", "")) for e in retenues)
    print(f"Cache de construction : {len(entrees)} entrées, {total / 1e9:.2f} Go.")
    print(f"Entrées issues des Dockerfile de ce dépôt et récupérables : {len(retenues)}, {part / 1e9:.2f} Go.")
    print(f"Autres entrées, conservées : {len(entrees) - len(retenues)}.")
    if not args.appliquer:
        print("Inventaire seulement ; --appliquer pour retirer ces entrées.")
        return 0
    echecs = 0
    for e in retenues:
        r = subprocess.run(["docker", "buildx", "prune", "--force", "--filter", f"id={e['ID']}"],
                           check=False, capture_output=True, text=True)
        echecs += r.returncode != 0
    apres = entrees_du_cache()
    restantes = {e["ID"] for e in apres} & {e["ID"] for e in retenues}
    libere = total - sum(taille(e.get("Size", "")) for e in apres)
    print(f"Retirées : {len(retenues) - len(restantes)} entrées, {libere / 1e9:.2f} Go libérés ; "
          f"{len(restantes)} encore partagées avec d'autres couches, laissées en place ; "
          f"{echecs} échec(s).")
    return 1 if echecs else 0


if __name__ == "__main__":
    sys.exit(main())
