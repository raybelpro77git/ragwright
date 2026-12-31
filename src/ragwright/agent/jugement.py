"""Tire au sort des explications de l'agent, puis crée la page où on les juge.

La règle est dans docs/plan-comparaison.md. Le tirage est écrit une seule fois : une
explication ne peut pas être remplacée après avoir été lue.
"""

import json
import random
from importlib.resources import files
from pathlib import Path
from typing import Literal

from ragwright.agent.dossier import ETATS, ecrire_note
from ragwright.agent.modele import Explication, Journal
from ragwright.decoupage.modele import lire_zone
from ragwright.essais.atelier import Atelier
from ragwright.essais.fichiers import lire_fiches, lire_questions
from ragwright.essais.modele import Modele, PassageNote
from ragwright.mesure.mesurer import BUDGET_PRINCIPAL

FICHIER = "agent/jugement.json"
GRAINE = 2026
NOMBRE = 10
MINIMUM_JUSTES = 8
MARQUE_DONNEES = "/*DONNEES*/"


class Jugement(Modele):
    """Explication tirée au sort, avec l'avis d'une personne.

    Attributes:
        lancement: Nom du lancement de l'agent, par exemple « auto-2 ».
        essai: Essai dont l'agent expliquait l'échec.
        explication: Ce que l'agent a écrit.
        avis: Avis de la personne, ou None si elle n'a pas encore jugé.
        remarque: Pourquoi l'explication est fausse.
    """

    lancement: str
    essai: int
    explication: Explication
    avis: Literal["juste", "fausse"] | None = None
    remarque: str = ""


def tirer_explications(journaux: list[Journal]) -> list[Jugement]:
    """Tire NOMBRE explications parmi toutes celles des journaux."""
    toutes = [
        Jugement(lancement=journal.nom, essai=tour.essai_lu, explication=explication)
        for journal in journaux
        for tour in journal.tours
        for explication in tour.analyse.explications
    ]
    return random.Random(GRAINE).sample(toutes, NOMBRE)


def lire_jugements(essais: Path, noms: list[str]) -> list[Jugement]:
    """Relit le tirage, ou le fait et l'enregistre s'il n'existe pas encore.

    Args:
        essais: Dossier des essais du corpus.
        noms: Lancements qui comptent dans la comparaison.
    """
    chemin = essais / FICHIER
    if chemin.exists():
        lignes = json.loads(chemin.read_text(encoding="utf-8"))
        return [Jugement.model_validate(ligne) for ligne in lignes]
    jugements = tirer_explications(
        [
            Journal.model_validate_json(
                (essais / f"agent/{nom}.json").read_text(encoding="utf-8")
            )
            for nom in noms
        ]
    )
    lignes = [jugement.model_dump(mode="json") for jugement in jugements]
    texte = json.dumps(lignes, ensure_ascii=False, indent=2) + "\n"
    chemin.write_text(texte, encoding="utf-8", newline="\n")
    return jugements


def _colorer(texte: str, marques: dict[str, str]) -> list[list[str]]:
    """Coupe un texte en morceaux : [texte, classe], pour surligner les preuves."""
    morceaux = [[texte, ""]]
    # Les plus longues d'abord : une marque courte peut être dans une longue
    for marque in sorted(marques, key=len, reverse=True):
        suite = []
        for morceau, classe in morceaux:
            if classe or marque not in morceau:
                suite.append([morceau, classe])
                continue
            for i, partie in enumerate(morceau.split(marque)):
                if i:
                    suite.append([marque, marques[marque]])
                if partie:
                    suite.append([partie, ""])
        morceaux = suite
    return morceaux


def preparer_jugement(atelier: Atelier, jugement: Jugement) -> dict[str, object]:
    """Rassemble ce que le code a mesuré pour une explication, sans donner d'avis."""
    fiche = next(f for f in lire_fiches(atelier.essais) if f.numero == jugement.essai)
    vue = atelier.preparer_vue(
        fiche.configuration.tableaux, fiche.configuration.niveaux
    )
    identifiant = jugement.explication.question
    question = next(q for q in vue.questions if q.identifiant == identifiant)
    ligne = next(
        ligne
        for ligne in lire_questions(atelier.essais, fiche.numero)
        if ligne.question == identifiant
    )
    preuves = []
    marques = {}
    for preuve in question.preuves:
        document = vue.documents[preuve.document]
        reponse = lire_zone(document, preuve.reponse)
        contextes = [lire_zone(document, zone) for zone in preuve.contextes]
        preuves.append({"reponse": reponse, "contextes": contextes})
        marques |= {texte.strip(): "contexte" for texte in contextes}
        marques[reponse.strip()] = "reponse"

    def montrer(note: PassageNote, avant: int | None) -> dict[str, object]:
        return {
            "place": note.place,
            "tokens": note.tokens,
            "lus": 0
            if avant is None
            else max(0, min(note.tokens, BUDGET_PRINCIPAL - avant)),
            "rangs": note.rangs,
            "document": vue.documents[note.document].nom,
            "texte": _colorer(ecrire_note(note, vue.documents), marques),
        }

    passages = []
    avant = 0
    for note in ligne.lus:
        passages.append(montrer(note, avant))
        avant += note.tokens
    if ligne.meilleur.place not in {note.place for note in ligne.lus}:
        passages.append(montrer(ligne.meilleur, None))
    return {
        "id": f"{jugement.lancement}, essai {jugement.essai}, {identifiant}",
        "question": question.texte,
        "reglages": fiche.configuration.model_dump(mode="json"),
        "origine": jugement.explication.origine,
        "explication": jugement.explication.explication,
        "etat": ETATS[ligne.etat],
        "bon": ligne.meilleur.place,
        "preuves": preuves,
        "passages": passages,
    }


def creer_page(atelier: Atelier, jugements: list[Jugement], sortie: Path) -> None:
    """Écrit la page où une personne juge chaque explication."""
    donnees = [preparer_jugement(atelier, jugement) for jugement in jugements]
    modele = files("ragwright.agent").joinpath("jugement.html")
    texte = json.dumps(donnees, ensure_ascii=False).replace("<", "\\u003c")
    sortie.parent.mkdir(parents=True, exist_ok=True)
    sortie.write_text(
        modele.read_text(encoding="utf-8").replace(MARQUE_DONNEES, texte),
        encoding="utf-8",
    )
