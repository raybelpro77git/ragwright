"""Écran Projets : où en est un projet, et ses actions.

L'avancement est lu dans les fichiers du projet. On peut donc fermer la page, arrêter
l'interface, ou passer par le terminal, puis reprendre ici.
"""

import json
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Literal

import pdfplumber
from pydantic import Field

from ragwright.agent.llm import MODELE_LLM, NOM_LLM
from ragwright.essais.corpus import CORPUS, DOSSIER_EXTRAITS, SOURCES, lire_extraits
from ragwright.essais.fichiers import (
    enregistrer_objectif,
    lire_fiches,
    lire_objectif,
)
from ragwright.essais.modele import Modele, Objectif
from ragwright.essais.projets import Projet, lire_projet
from ragwright.preparation import (
    A_VALIDER,
    FICHIERS,
    LECTURE,
    DocumentLu,
    choisir_nom,
    detailler,
    enregistrer_acceptees,
    lire_a_valider,
    preparer_projet,
)
from ragwright.questions.avis import Validation, lire_avis
from ragwright.questions.tirer import LOTS

ACCORD = "creation/accord.json"
TAILLE_MAXIMUM = 100_000_000
PAGES_MAXIMUM = 400

Etape = Literal[
    "lecture", "accord", "questions", "validation", "essai", "objectif", "pret"
]


class NouveauProjet(Modele):
    """Ce que la personne choisit en déposant un PDF. Les nombres sont par lot."""

    titre: str = Field(min_length=2, max_length=80)
    langue: Literal["french", "english"] = "french"
    tableaux: int = Field(ge=0, le=30)
    textes: int = Field(ge=0, le=30)


class Accord(Modele):
    """Accord donné pour envoyer des passages de ce projet au modèle.

    Attributes:
        date: Moment de l'accord.
        documents: Empreinte de chaque PDF. Un autre PDF demande un autre accord.
        modele: Modèle qui reçoit les passages. Les premiers accords ne le notaient pas.
    """

    date: datetime
    documents: dict[str, str]
    modele: str = ""


class DemandeAccord(Modele):
    """Accord donné dans la page. Rien ne part sans cette valeur."""

    accord: Literal[True]


class DemandeObjectif(Modele):
    """Objectif écrit dans la page."""

    trouvees: int = Field(ge=1)
    essais: int = Field(ge=1, le=20)
    raison: str = Field(min_length=3, max_length=1000)


class EtatProjet(Modele):
    """Avancement d'un projet.

    Attributes:
        nom: Nom du dossier.
        titre: Nom lisible.
        etape: Prochaine chose à faire.
        documents: Ce que la lecture a compris, ou vide avant.
        voulues: Questions à écrire, dans les deux lots.
        ecrites: Questions à valider.
        jugees: Avis déjà donnés.
        refusees: Questions refusées, qu'on peut remplacer.
        a_revoir: Questions notées « à revoir », pas utilisées.
        travail: Questions acceptées pour régler le système.
        cachees: Questions acceptées, gardées pour la mesure finale.
        premier: Questions trouvées par le premier essai, ou None.
        llm: Nom du modèle qui écrit les questions.
    """

    nom: str
    titre: str
    etape: Etape
    documents: list[DocumentLu]
    voulues: int
    ecrites: int
    jugees: int
    refusees: int
    a_revoir: int
    travail: int
    cachees: int
    premier: int | None
    llm: str


def _compter_lignes(chemin: Path) -> int:
    """Compte les fiches d'un fichier, ou 0 s'il n'existe pas."""
    if not chemin.exists():
        return 0
    return len(chemin.read_text(encoding="utf-8").splitlines())


def _lire_sources(racine: Path, projet: Projet) -> dict[str, dict]:
    """Donne les PDF d'un projet, rangés par identifiant."""
    sources = json.loads((racine / SOURCES[projet.nom]).read_text(encoding="utf-8"))
    return {source["identifiant"]: source for source in sources}


def _lire_empreintes(racine: Path, projet: Projet) -> dict[str, str]:
    """Donne l'empreinte de chaque PDF d'un projet."""
    sources = _lire_sources(racine, projet)
    return {nom: source["empreinte"] for nom, source in sources.items()}


def _a_accord(racine: Path, projet: Projet) -> bool:
    """Dit si la personne a accepté d'envoyer ces PDF, et pas d'autres."""
    chemin = racine / projet.dossier / ACCORD
    if not chemin.exists():
        return False
    accord = Accord.model_validate_json(chemin.read_text(encoding="utf-8"))
    return accord.documents == _lire_empreintes(racine, projet)


def decrire_projet(racine: Path, nom: str) -> EtatProjet:
    """Dit où en est un projet.

    Raises:
        ValueError: Si le projet n'existe pas.
    """
    projet = lire_projet(racine, nom)
    dossier = racine / projet.dossier
    sources = _lire_sources(racine, projet)
    fiches = lire_fiches(racine / CORPUS[nom].essais)
    lecture = dossier / LECTURE
    lus = json.loads(lecture.read_text(encoding="utf-8")) if lecture.exists() else []
    a_valider = dossier / A_VALIDER
    noms = set(lire_a_valider(a_valider)) if a_valider.exists() else set()
    avis = Counter(
        a.avis for a in lire_avis(dossier / "avis.jsonl").values() if a.id in noms
    )
    pretes = {
        lot: _compter_lignes(dossier / fichier) for lot, fichier in FICHIERS.items()
    }
    voulues = len(LOTS) * (projet.tableaux + projet.textes)

    extraits = racine / DOSSIER_EXTRAITS
    if not all((extraits / f"{source}.json").exists() for source in sources):
        etape = "lecture"
    elif fiches:
        etape = "pret" if lire_objectif(racine / CORPUS[nom].essais) else "objectif"
    elif not noms:
        etape = "questions" if _a_accord(racine, projet) else "accord"
    elif avis.total() < len(noms) or not pretes["travail"]:
        etape = "validation"
    else:
        etape = "essai"
    premier = fiches[0].resultats if fiches else None
    return EtatProjet(
        nom=nom,
        titre=" et ".join(source["nom"] for source in sources.values()),
        etape=etape,
        documents=lus,
        voulues=voulues,
        ecrites=len(noms),
        jugees=avis.total(),
        refusees=avis["refusée"],
        a_revoir=avis["à corriger"],
        travail=pretes["travail"],
        cachees=pretes["cache"],
        premier=premier.trouvees[1000] if premier else None,
        llm=NOM_LLM,
    )


def creer(racine: Path, demande: NouveauProjet, pdf: Path) -> Projet:
    """Crée un projet à partir d'un PDF déposé dans la page.

    Raises:
        ValueError: Si le fichier n'est pas un PDF lisible, ou si le nom est pris.
    """
    if not demande.tableaux + demande.textes:
        raise ValueError("Choisis au moins une question")
    with pdf.open("rb") as fichier:
        if b"%PDF-" not in fichier.read(1024):
            raise ValueError("Ce fichier n'est pas un PDF")
    try:
        with pdfplumber.open(pdf) as ouvert:
            pages = len(ouvert.pages)
            debut = "".join(p.extract_text() or "" for p in ouvert.pages[:5])
    except Exception as erreur:
        # La bibliothèque lève des erreurs très différentes selon le défaut du PDF
        raise ValueError(
            "Ce PDF ne s'ouvre pas : il est abîmé ou protégé par un mot de passe"
        ) from erreur
    if pages > PAGES_MAXIMUM:
        raise ValueError(f"Ce PDF a {pages} pages : la limite est {PAGES_MAXIMUM}")
    if not debut.strip():
        raise ValueError(
            "Ce PDF ne contient que des images : ragwright ne sait pas le lire"
        )
    projet = Projet(
        nom=choisir_nom(demande.titre),
        langue=demande.langue,
        tableaux=demande.tableaux,
        textes=demande.textes,
    )
    preparer_projet(racine, projet, [(pdf, projet.nom, demande.titre.strip())])
    return projet


def donner_accord(racine: Path, projet: Projet) -> None:
    """Note l'accord de la personne, avec la date et les PDF concernés."""
    if _a_accord(racine, projet):
        return
    accord = Accord(
        date=datetime.now().astimezone(),
        documents=_lire_empreintes(racine, projet),
        modele=MODELE_LLM,
    )
    chemin = racine / projet.dossier / ACCORD
    chemin.parent.mkdir(parents=True, exist_ok=True)
    texte = accord.model_dump_json(indent=2) + "\n"
    chemin.write_text(texte, encoding="utf-8", newline="\n")


def verifier_ecriture(racine: Path, projet: Projet) -> None:
    """Vérifie qu'on peut envoyer des passages au modèle et changer les questions.

    Raises:
        ValueError: Sans accord pour ces PDF, avant leur lecture, ou après un essai.
    """
    etat = decrire_projet(racine, projet.nom)
    if etat.etape == "lecture":
        raise ValueError("Le PDF n'est pas encore lu")
    if etat.premier is not None:
        raise ValueError("Ce projet a déjà un essai : ses questions ne changent plus")
    if not _a_accord(racine, projet):
        raise ValueError("Donne d'abord ton accord pour envoyer des passages au modèle")
    voulus = {"tableau": projet.tableaux, "texte": projet.textes}
    if not any(
        lu.places.get(sorte)
        for lu in etat.documents
        for sorte in voulus
        if voulus[sorte]
    ):
        raise ValueError("Aucun passage n'est assez long pour écrire une question")


def preparer_validation(racine: Path, nom: str) -> Validation:
    """Prépare la page où une personne juge les questions.

    Raises:
        ValueError: Si les questions ne sont pas encore écrites.
    """
    projet = lire_projet(racine, nom)
    chemin = racine / projet.dossier / A_VALIDER
    if not chemin.exists():
        raise ValueError("Les questions ne sont pas encore écrites")
    fiches = lire_a_valider(chemin)
    documents = {d.identifiant: d for d in lire_extraits(racine, nom)}
    return Validation(
        list(fiches),
        lambda question: detailler(racine, fiches[question], documents),
        racine / projet.dossier / "avis.jsonl",
    )


def finir_validation(racine: Path, nom: str) -> dict[str, int]:
    """Enregistre les questions acceptées.

    Raises:
        ValueError: Si le projet a déjà un essai. Changer ses questions rendrait les
            essais incomparables.
    """
    projet = lire_projet(racine, nom)
    if lire_fiches(racine / CORPUS[nom].essais):
        raise ValueError("Ce projet a déjà un essai : ses questions ne changent plus")
    dossier = racine / projet.dossier
    return enregistrer_acceptees(dossier, lire_a_valider(dossier / A_VALIDER))


def ecrire_objectif(racine: Path, nom: str, demande: DemandeObjectif) -> None:
    """Écrit l'objectif d'un projet, une seule fois.

    Raises:
        ValueError: S'il est déjà écrit, trop haut, ou écrit avant le premier essai.
    """
    lire_projet(racine, nom)
    dossier = racine / CORPUS[nom].essais
    fiches = lire_fiches(dossier)
    if not fiches or not fiches[0].resultats:
        raise ValueError("Lance d'abord un premier essai")
    questions = fiches[0].resultats.questions
    if demande.trouvees > questions:
        raise ValueError(f"L'objectif ne peut pas dépasser {questions} questions")
    objectif = Objectif(
        **demande.model_dump(),
        date=datetime.now().astimezone(),
        essais_connus=[fiche.numero for fiche in fiches],
    )
    try:
        enregistrer_objectif(objectif, dossier)
    except FileExistsError as erreur:
        raise ValueError(str(erreur)) from erreur
