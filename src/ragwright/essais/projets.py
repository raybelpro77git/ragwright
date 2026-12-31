"""Projets : les documents d'une personne, avec leurs questions et leurs essais.

Un projet est un dossier « projets/<nom>/ ». Une fois lu, il s'utilise comme les corpus
fournis avec ragwright. Le texte des documents n'y est jamais : il reste dans
data/documents/, hors de Git.
"""

import json
import re
from dataclasses import asdict
from functools import partial
from pathlib import Path
from typing import Literal

from pydantic import Field

from ragwright.documents.fichiers import Source
from ragwright.essais.corpus import (
    CACHEES,
    CORPUS,
    PROPOSITIONS,
    SOURCES,
    Corpus,
    lire_extraits,
)
from ragwright.essais.modele import Modele

DOSSIER_PROJETS = Path("projets")
MOTIF_NOM = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")


class Projet(Modele):
    """Réglages d'un projet.

    Attributes:
        nom: Nom du dossier, utilisé dans les commandes.
        langue: Langue des documents et des questions.
        tableaux: Questions à écrire sur des tableaux, dans chaque lot.
        textes: Questions à écrire sur du texte, dans chaque lot.
        graine: Même graine, même tirage au sort.
    """

    nom: str
    langue: Literal["french", "english"]
    tableaux: int = Field(ge=0)
    textes: int = Field(ge=0)
    graine: int = 2026

    @property
    def dossier(self) -> Path:
        """Dossier du projet."""
        return DOSSIER_PROJETS / self.nom


def _inscrire(projet: Projet) -> None:
    """Ajoute un projet aux corpus que les commandes connaissent."""
    dossier = projet.dossier
    SOURCES[projet.nom] = dossier / "sources.json"
    PROPOSITIONS[projet.nom] = dossier / "questions.jsonl"
    CACHEES[projet.nom] = dossier / "cachees.jsonl"
    CORPUS[projet.nom] = Corpus(
        nom=projet.nom,
        langue=projet.langue,
        lire_documents=partial(lire_extraits, groupe=projet.nom),
        questions=dossier / "questions.jsonl",
        essais=dossier / "essais",
        carte=Path(f"cartes/carte-{projet.nom}.html"),
        objectif=True,
        avis_demande=True,
    )


def lire_projet(racine: Path, nom: str) -> Projet:
    """Relit les réglages d'un projet.

    Raises:
        ValueError: Si le projet n'existe pas.
    """
    chemin = racine / DOSSIER_PROJETS / nom / "projet.json"
    if not chemin.exists():
        raise ValueError(f"Projet inconnu : {nom}")
    return Projet.model_validate_json(chemin.read_text(encoding="utf-8"))


def charger_projets(racine: Path) -> list[str]:
    """Rend tous les projets utilisables dans les commandes."""
    chemins = sorted((racine / DOSSIER_PROJETS).glob("*/projet.json"))
    noms = [chemin.parent.name for chemin in chemins]
    for nom in noms:
        _inscrire(lire_projet(racine, nom))
    return noms


def creer_projet(racine: Path, projet: Projet, sources: list[Source]) -> None:
    """Écrit un nouveau projet.

    Raises:
        ValueError: Si le nom est déjà pris ou ne convient pas à un dossier.
    """
    if not MOTIF_NOM.fullmatch(projet.nom):
        raise ValueError("Le nom doit être en minuscules, sans espace ni accent")
    dossier = racine / projet.dossier
    if projet.nom in CORPUS or dossier.exists():
        raise ValueError(f"Le nom {projet.nom} est déjà utilisé")
    dossier.mkdir(parents=True)
    fiches = [asdict(source) for source in sources]
    for nom, texte in (
        ("projet.json", projet.model_dump_json(indent=2)),
        ("sources.json", json.dumps(fiches, ensure_ascii=False, indent=2)),
    ):
        (dossier / nom).write_text(texte + "\n", encoding="utf-8", newline="\n")
    _inscrire(projet)
