"""Crée la carte des résultats à partir des fiches d'essai.

La page contient les textes des documents : elle reste sur l'ordinateur, dans un
dossier ignoré par Git.
"""

import json
from collections import Counter
from importlib.resources import files
from pathlib import Path

import numpy as np

from ragwright.decoupage.modele import Strategie
from ragwright.decoupage.tableaux import Tableaux
from ragwright.essais.atelier import Atelier, Vue
from ragwright.essais.fichiers import lire_fiches, lire_objectif, lire_questions
from ragwright.essais.modele import NOMS_STRATEGIES, Fiche, FicheQuestion
from ragwright.mesure.mesurer import BUDGET_PRINCIPAL, Etat
from ragwright.mesure.tirages import (
    SEUIL,
    calculer_intervalle,
    calculer_parts_premier,
)

MARQUE_DONNEES = "/*DONNEES*/"


def garder_comparables(fiches: list[Fiche]) -> list[Fiche]:
    """Garde les essais qu'on a le droit de comparer.

    Un essai est comparable s'il est allé au bout, avec les mêmes documents, les
    mêmes questions et la même règle de mesure que le dernier essai. Son modèle
    d'embeddings peut être différent, car c'est un réglage comme un autre. Mais un
    modèle qui a changé de version rend ses anciens essais incomparables. Si une
    configuration a été lancée plusieurs fois, seule la dernière
    compte.
    """
    finis = [fiche for fiche in fiches if fiche.resultats]
    if not finis:
        return []

    def lire_base(fiche: Fiche) -> tuple:
        versions = fiche.versions
        return (
            versions.documents,
            versions.questions,
            versions.mesure,
        )

    base = lire_base(finis[-1])
    finis = [fiche for fiche in finis if lire_base(fiche) == base]
    versions = {f.configuration.embeddings: f.versions.modele for f in finis}
    derniers = {
        f.configuration: f
        for f in finis
        if f.versions.modele == versions[f.configuration.embeddings]
    }
    return sorted(derniers.values(), key=lambda fiche: fiche.numero)


def _nommer_vue(fiche: Fiche) -> str:
    """Dit dans quel texte lire les positions d'un essai."""
    reecrit = fiche.configuration.tableaux is Tableaux.LIGNES
    return "lignes" if reecrit else "origine"


def _resumer_essai(fiche: Fiche) -> dict:
    """Prépare les informations d'un essai pour la page."""
    return {
        "numero": fiche.numero,
        "nom": fiche.configuration.nom,
        "date": fiche.date.strftime("%d/%m/%Y %H:%M"),
        "precedent": fiche.precedent,
        "changement": fiche.changement,
        "raison": fiche.raison,
        "passages": fiche.passages,
        "controles": [controle.model_dump() for controle in fiche.controles],
        "arret": fiche.arret,
        "resultats": fiche.resultats.model_dump(mode="json")
        if fiche.resultats
        else None,
        "comparable": False,
        "vue": _nommer_vue(fiche),
        "code_modifie": fiche.versions.code_modifie,
    }


def _resumer_question(fiche: FicheQuestion) -> dict:
    """Prépare le résultat d'une question, avec des noms courts."""

    def noter(note) -> list:
        return [
            note.place,
            note.score,
            note.tokens,
            note.document,
            note.zones,
            note.contextes,
            note.entetes,
        ]

    return {
        "etat": fiche.etat,
        "place": fiche.place,
        "tokens": fiche.tokens,
        "lus": [noter(note) for note in fiche.lus],
        "meilleur": noter(fiche.meilleur),
    }


def _preparer_vue(vue: Vue) -> dict:
    """Prépare les textes et les preuves où lire les positions des passages."""
    return {
        "documents": {
            nom: {"nom": document.nom, "texte": document.texte}
            for nom, document in vue.documents.items()
        },
        "preuves": {
            question.identifiant: [
                {
                    "document": p.document,
                    "reponse": [p.reponse.debut, p.reponse.fin],
                    "contextes": [[z.debut, z.fin] for z in p.contextes],
                }
                for p in question.preuves
            ]
            for question in vue.questions
        },
    }


def preparer_donnees(atelier: Atelier) -> dict:
    """Réunit les fiches, les questions et les textes à afficher.

    Args:
        atelier: Documents, questions et dossier des essais.
    """
    dossier, questions = atelier.essais, atelier.questions
    fiches = lire_fiches(dossier)
    essais = {fiche.numero: _resumer_essai(fiche) for fiche in fiches}
    comparables = garder_comparables(fiches)

    resultats = {}
    colonnes = []
    # Part des tirages où le premier essai utilise chaque stratégie
    strategies: Counter[str] = Counter()
    for fiche in comparables:
        lignes = {
            ligne.question: ligne for ligne in lire_questions(dossier, fiche.numero)
        }
        resultats[fiche.numero] = {
            nom: _resumer_question(ligne) for nom, ligne in lignes.items()
        }
        colonnes.append([lignes[q.identifiant].etat is Etat.TROUVEE for q in questions])
    if colonnes:
        reussites = np.array(colonnes, dtype=np.int64).T
        for i, fiche in enumerate(comparables):
            essais[fiche.numero] |= {
                "comparable": True,
                "part_premier": None,
                "intervalle": calculer_intervalle(reussites[:, i]),
            }
        # Le repère a été écrit pour ces documents : il n'est pas un concurrent. Un
        # essai avec une autre recherche ne dit rien sur le découpage
        concurrents = [
            i
            for i, fiche in enumerate(comparables)
            if fiche.configuration.strategie is not Strategie.REPERE
            and fiche.configuration.recherche_de_base
        ]
        if concurrents:
            parts = calculer_parts_premier(reussites[:, concurrents])
            for i, part in zip(concurrents, parts, strict=True):
                configuration = comparables[i].configuration
                essais[comparables[i].numero]["part_premier"] = float(part)
                strategies[NOMS_STRATEGIES[configuration.strategie]] += float(part)

    vues = {"origine": _preparer_vue(atelier.preparer_vue(Tableaux.TEL_QUEL))}
    if any(_nommer_vue(fiche) == "lignes" for fiche in comparables):
        vues["lignes"] = _preparer_vue(atelier.preparer_vue(Tableaux.LIGNES))

    objectif = lire_objectif(dossier)
    return {
        "budget": BUDGET_PRINCIPAL,
        "seuil": SEUIL,
        "objectif": objectif.model_dump(mode="json") if objectif else None,
        "strategies": dict(strategies),
        "essais": list(essais.values()),
        "resultats": resultats,
        "questions": [
            {
                "id": q.identifiant,
                "type": q.type,
                "difficulte": q.difficulte,
                "texte": q.texte,
                "document": q.preuves[0].document,
            }
            for q in questions
        ],
        "vues": vues,
    }


def creer_carte(donnees: dict, sortie: Path) -> None:
    """Écrit la page HTML, avec toutes ses données à l'intérieur.

    Args:
        donnees: Données renvoyées par preparer_donnees.
        sortie: Fichier HTML à écrire.
    """
    page = files("ragwright.carte").joinpath("modele.html").read_text(encoding="utf-8")
    texte = json.dumps(donnees, ensure_ascii=False, separators=(",", ":"))
    # Un « </script> » dans un document fermerait la balise trop tôt
    texte = texte.replace("<", "\\u003c")
    sortie.parent.mkdir(parents=True, exist_ok=True)
    sortie.write_text(page.replace(MARQUE_DONNEES, texte), encoding="utf-8")
