"""Relit le découpage écrit à la main pour rag-medicaments.

Ce découpage sert de repère. Il a été écrit pour les RCP : il est avantagé, et
ce n'est donc pas un concurrent des trois stratégies.
"""

import json
import re
from pathlib import Path

from ragwright.decoupage.modele import Passage, lire_zone, nettoyer_titre
from ragwright.documents.modele import Document
from ragwright.questions.modele import Zone


def _trouver_titres(document: Document, chemin: list[str], limite: int) -> list[Zone]:
    """Retrouve la ligne de chaque titre d'un chemin, juste avant une position."""
    zones: list[Zone] = []
    for titre in reversed(chemin):
        for bloc in reversed(document.blocs):
            zone = Zone(bloc.debut, bloc.fin)
            ligne = lire_zone(document, nettoyer_titre(document, zone))
            if bloc.debut < limite and ligne == titre.rstrip(" :"):
                zones.append(zone)
                limite = bloc.debut
                break
        else:
            raise ValueError(f"Titre introuvable dans {document.identifiant} : {titre}")
    return zones[::-1]


def _lister_places(texte: str, ligne: str, section: Zone) -> list[int]:
    """Donne toutes les places où une ligne entière est écrite.

    Un sujet sans texte a gardé son titre comme texte, sans les marques « ## » :
    on accepte donc une ligne écrite juste après ces marques.
    """
    motif = rf"^[#+ ]*({re.escape(ligne)})[ :]*$"
    lignes = re.compile(motif, re.MULTILINE)
    return [m.start(1) for m in lignes.finditer(texte, section.debut, section.fin)]


def _trouver_zones(texte: str, passage: str, section: Zone, progres: int) -> list[Zone]:
    """Retrouve les zones d'un passage dans sa section.

    Une même ligne peut être écrite à plusieurs endroits. On garde la suite de
    places qui fait le moins de sauts et qui relit le moins de texte déjà vu.

    Args:
        texte: Texte du document.
        passage: Texte du passage.
        section: Section du passage.
        progres: Fin du texte déjà vu dans les passages précédents.
    """
    lignes = [ligne for ligne in passage.split("\n") if ligne.strip()]
    # Pour chaque place de la ligne en cours : coût total et chemin suivi
    chemins: dict[int, tuple[float, list[int]]] = {}
    for i, ligne in enumerate(lignes):
        places = _lister_places(texte, ligne, section)
        suivants = {}
        for place in places:
            cout = 0.1 if place < progres else 0.0
            # À égalité, la place la plus proche du texte déjà vu
            cout += abs(place - progres) / 1e7
            if i == 0:
                suivants[place] = (cout, [place])
                continue
            longueur = len(lignes[i - 1])
            choix = [
                (total + bool(texte[avant + longueur : place].strip()), trajet)
                for avant, (total, trajet) in chemins.items()
                if avant + longueur <= place
            ]
            if choix:
                total, trajet = min(choix)
                suivants[place] = (total + cout, [*trajet, place])
        chemins = suivants
    if not chemins:
        raise ValueError(f"Texte introuvable : {passage[:80]}")

    zones: list[Zone] = []
    for ligne, place in zip(lignes, min(chemins.values())[1], strict=True):
        if zones and not texte[zones[-1].fin : place].strip():
            zones[-1] = Zone(zones[-1].debut, place + len(ligne))
        else:
            zones.append(Zone(place, place + len(ligne)))
    return zones


def lire_repere(
    chemin: Path, documents: dict[str, Document]
) -> dict[str, list[Passage]]:
    """Lit les passages du premier projet et retrouve leurs positions.

    Args:
        chemin: Fichier passages.jsonl de rag-medicaments.
        documents: Documents découpés, rangés par identifiant.

    Returns:
        Les passages de chaque document, dans l'ordre du texte.

    Raises:
        ValueError: Si un titre ou un texte n'existe pas dans le document.
    """
    passages: dict[str, list[Passage]] = {nom: [] for nom in documents}
    vus: dict[str, int] = {}  # fin du texte déjà lu dans chaque document

    with chemin.open(encoding="utf-8") as fichier:
        for ligne in fichier:
            fiche = json.loads(ligne)
            document = documents[fiche["code_cis"]]
            section = next(
                Zone(titre.debut, titre.fin)
                for titre in document.titres
                if titre.niveau == 1 and titre.texte.startswith(fiche["numero"] + " ")
            )
            progres = max(section.debut, vus.get(document.identifiant, 0))
            zones = _trouver_zones(document.texte, fiche["texte"], section, progres)
            vus[document.identifiant] = max(progres, zones[-1].fin)

            titres = fiche["contexte"].removeprefix(document.nom + " > ").split(" > ")
            passages[document.identifiant].append(
                Passage(
                    document.identifiant,
                    tuple(zones),
                    tuple(_trouver_titres(document, titres, zones[-1].debut)),
                )
            )
    return passages
