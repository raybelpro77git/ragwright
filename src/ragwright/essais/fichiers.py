"""Écriture et lecture des fiches. Une fiche n'est jamais modifiée.

Chaque essai a son dossier :
    essais/0001/fiche.json        réglages, contrôles, chiffres
    essais/0001/questions.jsonl   résultat de chaque question
"""

import os
import shutil
from pathlib import Path

from ragwright.essais.modele import Fiche, FicheQuestion, Objectif

FICHIER_OBJECTIF = "objectif.json"


def enregistrer_essai(
    fiche: Fiche, questions: list[FicheQuestion], dossier: Path
) -> Path:
    """Écrit les deux fichiers d'un essai.

    Args:
        fiche: Fiche de l'essai.
        questions: Résultat de chaque question, vide si l'essai s'est arrêté.
        dossier: Dossier de tous les essais.

    Returns:
        Le dossier créé.

    Raises:
        FileExistsError: Si un essai a déjà ce numéro.
    """
    final = dossier / f"{fiche.numero:04d}"
    if final.exists():
        raise FileExistsError(f"L'essai {fiche.numero} existe déjà")

    # Tout est écrit à côté, puis le dossier est renommé d'un coup : un arrêt en
    # plein milieu ne laisse jamais une moitié d'essai
    provisoire = dossier / f".{final.name}"
    shutil.rmtree(provisoire, ignore_errors=True)
    provisoire.mkdir(parents=True)
    _ecrire(provisoire / "fiche.json", fiche.model_dump_json(indent=2))
    lignes = [question.model_dump_json() for question in questions]
    _ecrire(provisoire / "questions.jsonl", "\n".join(lignes))
    os.replace(provisoire, final)
    return final


def _ecrire(chemin: Path, texte: str) -> None:
    """Écrit un texte avec les mêmes fins de ligne sur Windows et Linux."""
    chemin.write_text(texte + "\n" if texte else "", encoding="utf-8", newline="\n")


def lire_fiches(dossier: Path) -> list[Fiche]:
    """Lit toutes les fiches, dans l'ordre des numéros."""
    chemins = sorted(dossier.glob("[0-9]*/fiche.json"))
    return [
        Fiche.model_validate_json(chemin.read_text(encoding="utf-8"))
        for chemin in chemins
    ]


def lire_questions(dossier: Path, numero: int) -> list[FicheQuestion]:
    """Lit le résultat de chaque question d'un essai."""
    chemin = dossier / f"{numero:04d}" / "questions.jsonl"
    lignes = chemin.read_text(encoding="utf-8").splitlines()
    return [FicheQuestion.model_validate_json(ligne) for ligne in lignes]


def lire_objectif(dossier: Path) -> Objectif | None:
    """Lit l'objectif, ou renvoie None s'il n'est pas encore écrit."""
    chemin = dossier / FICHIER_OBJECTIF
    if not chemin.exists():
        return None
    return Objectif.model_validate_json(chemin.read_text(encoding="utf-8"))


def enregistrer_objectif(objectif: Objectif, dossier: Path) -> None:
    """Écrit l'objectif, une seule fois.

    Raises:
        FileExistsError: Si un objectif est déjà écrit.
    """
    chemin = dossier / FICHIER_OBJECTIF
    if chemin.exists():
        raise FileExistsError("L'objectif est déjà écrit : il ne change plus")
    dossier.mkdir(parents=True, exist_ok=True)
    _ecrire(chemin, objectif.model_dump_json(indent=2))
