"""Avis d'une personne sur les questions d'un projet, enregistrés un par un.

Le site de validation tourne seulement sur l'ordinateur de la personne. Chaque clic est
écrit tout de suite dans « avis.jsonl » : on peut fermer la page et reprendre plus tard.
"""

import json
import threading
from collections.abc import Callable
from datetime import datetime
from http.server import ThreadingHTTPServer
from importlib.resources import files
from pathlib import Path

from pydantic import Field

from ragwright.essais.modele import Modele
from ragwright.questions.site import ADRESSE, SiteLocal

# Après cinq minutes sans clic, la personne a sans doute fait une pause
PAUSE_SECONDES = 300


class Avis(Modele):
    """Avis sur une question, avec ce que la personne a changé.

    Attributes:
        id: Identifiant de la question.
        avis: « acceptée », « à corriger » ou « refusée ».
        question: Question, peut-être réécrite.
        attendu: Réponse attendue, peut-être réécrite.
        preuves_retirees: Places des preuves jugées fausses, à partir de 0.
        contextes_retires: Pour chaque preuve, places des contextes inutiles.
        remarque: Raison d'un refus ou d'une correction.
        date: Moment du clic.
    """

    id: str
    avis: str = Field(pattern="^(acceptée|à corriger|refusée)$")
    question: str = Field(min_length=1)
    attendu: str = Field(min_length=1)
    preuves_retirees: list[int] = []
    contextes_retires: dict[int, list[int]] = {}
    remarque: str = ""
    date: datetime


class Correction(Modele):
    """Correction d'une question, décidée après la première validation.

    Les premiers avis ne changent jamais : le premier bilan reste vrai.

    Attributes:
        id: Identifiant de la question.
        refusee: Vrai si la question est finalement refusée.
        question: Nouvelle question, si elle était mal posée. Vide sinon.
        preuves_retirees: Places des autres preuves à retirer, à partir de 0.
        contextes_ajoutes: Pour chaque preuve, zones à ajouter aux contextes.
        raison: Pourquoi cette correction.
    """

    id: str
    refusee: bool = False
    question: str = ""
    preuves_retirees: list[int] = []
    contextes_ajoutes: dict[int, list[tuple[int, int]]] = {}
    raison: str = Field(min_length=1)


def lire_corrections(chemin: Path) -> dict[str, Correction]:
    """Donne les corrections de chaque question, s'il y en a."""
    if not chemin.exists():
        return {}
    lignes = chemin.read_text(encoding="utf-8").splitlines()
    corrections = [Correction.model_validate_json(ligne) for ligne in lignes]
    return {c.id: c for c in corrections}


def corriger(
    fiche: dict, avis: Avis, correction: Correction | None
) -> tuple[dict, Avis]:
    """Donne la fiche et l'avis d'une question après sa correction."""
    if correction is None:
        return fiche, avis
    preuves = [
        {
            **preuve,
            # À la fin, pour ne pas changer la place des contextes déjà jugés
            "contextes": [
                *preuve["contextes"],
                *map(list, correction.contextes_ajoutes.get(place, [])),
            ],
        }
        for place, preuve in enumerate(fiche["preuves"])
    ]
    retirees = sorted({*avis.preuves_retirees, *correction.preuves_retirees})
    decision = "refusée" if correction.refusee else "acceptée"
    return {**fiche, "preuves": preuves}, avis.model_copy(
        update={
            "avis": decision,
            "preuves_retirees": retirees,
            "question": correction.question or avis.question,
        }
    )


def lire_avis(chemin: Path) -> dict[str, Avis]:
    """Donne le dernier avis de chaque question."""
    if not chemin.exists():
        return {}
    lignes = chemin.read_text(encoding="utf-8").splitlines()
    avis = [Avis.model_validate_json(ligne) for ligne in lignes]
    return {a.id: a for a in avis}


def compter_secondes(chemin: Path) -> float:
    """Mesure le temps passé à valider, sans compter les longues pauses."""
    if not chemin.exists():
        return 0
    lignes = chemin.read_text(encoding="utf-8").splitlines()
    dates = [Avis.model_validate_json(ligne).date for ligne in lignes]
    ecarts = [
        (apres - avant).total_seconds()
        for avant, apres in zip(dates, dates[1:], strict=False)
    ]
    return sum(ecart for ecart in ecarts if ecart <= PAUSE_SECONDES)


def appliquer_avis(fiche: dict, avis: Avis) -> dict:
    """Donne la fiche d'une question acceptée, avec les changements de la personne.

    Raises:
        ValueError: Si toutes les preuves ont été retirées.
    """
    preuves = []
    for place, preuve in enumerate(fiche["preuves"]):
        if place in avis.preuves_retirees:
            continue
        retires = avis.contextes_retires.get(place, [])
        contextes = [c for i, c in enumerate(preuve["contextes"]) if i not in retires]
        preuves.append({**preuve, "contextes": contextes})
    if not preuves:
        raise ValueError(f"{avis.id} n'a plus aucune preuve : refuse-la plutôt")
    return {
        **fiche,
        "question": avis.question,
        "attendu": avis.attendu,
        "preuves": preuves,
        "avis": "acceptée",
    }


def est_intacte(fiche: dict, avis: Avis) -> bool:
    """Dit si la question a été acceptée sans rien changer d'important.

    Retirer une preuve ajoutée ensuite n'est pas une correction : elle était proposée
    pour être triée.
    """
    return (
        avis.avis == "acceptée"
        and avis.question == fiche["question"]
        and avis.attendu == fiche["attendu"]
        and 0 not in avis.preuves_retirees
        and not avis.contextes_retires.get(0)
    )


class Validation:
    """Questions à juger, et avis déjà donnés. Le terminal et l'interface l'utilisent.

    Attributes:
        page: Page HTML, en octets.
    """

    page = files("ragwright.questions").joinpath("avis.html").read_bytes()

    def __init__(
        self, noms: list[str], detailler: Callable[[str], dict], chemin: Path
    ) -> None:
        """Prépare la validation.

        Args:
            noms: Identifiant de chaque question, dans l'ordre.
            detailler: Donne tout ce qu'il faut montrer pour une question.
            chemin: Fichier des avis.
        """
        self.noms = noms
        self.chemin = chemin
        self._detailler = detailler
        self._verrou = threading.Lock()
        self._details: dict[str, dict] = {}

    def lister(self) -> list[dict]:
        """Donne chaque question avec son dernier avis, ou None."""
        avis = lire_avis(self.chemin)
        return [
            {
                "id": nom,
                "avis": avis[nom].model_dump(mode="json") if nom in avis else None,
            }
            for nom in self.noms
        ]

    def lire(self, nom: str) -> dict:
        """Donne une question en entier.

        Raises:
            KeyError: Si la question n'existe pas.
        """
        if nom not in self.noms:
            raise KeyError(nom)
        # La lecture d'un PDF ne se fait qu'une à la fois
        with self._verrou:
            if nom not in self._details:
                self._details[nom] = self._detailler(nom)
            return self._details[nom]

    def juger(self, recu: dict) -> None:
        """Enregistre un avis.

        Raises:
            KeyError: Si la question n'existe pas.
            ValueError: Si l'avis n'a pas la bonne forme.
        """
        try:
            avis = Avis(**{**recu, "date": datetime.now().astimezone()})
        except TypeError as erreur:
            raise ValueError(str(erreur)) from erreur
        if avis.id not in self.noms:
            raise KeyError(avis.id)
        with (
            self._verrou,
            self.chemin.open("a", encoding="utf-8", newline="\n") as fichier,
        ):
            fichier.write(avis.model_dump_json() + "\n")


def creer_serveur(
    resumes: list[dict], detailler: Callable[[str], dict], chemin: Path, port: int
) -> ThreadingHTTPServer:
    """Prépare le site de validation du terminal, ouvert seulement sur cet ordinateur.

    Args:
        resumes: Identifiant de chaque question, dans l'ordre.
        detailler: Donne tout ce qu'il faut montrer pour une question.
        chemin: Fichier des avis.
        port: Port à utiliser, ou 0 pour en choisir un libre.
    """
    validation = Validation([r["id"] for r in resumes], detailler, chemin)

    class Site(SiteLocal):
        """Répond à la page de validation."""

        def do_GET(self) -> None:
            """Donne la page, la liste des questions ou une question."""
            if not self.est_local():
                self.envoyer({"erreur": "refusé"}, 403)
            elif self.path == "/":
                self.repondre(200, validation.page, "text/html; charset=utf-8")
            elif self.path == "/questions":
                self.envoyer(validation.lister())
            elif self.path.removeprefix("/question/") in validation.noms:
                self.envoyer(validation.lire(self.path.removeprefix("/question/")))
            else:
                self.envoyer({"erreur": "inconnu"}, 404)

        def do_POST(self) -> None:
            """Enregistre un avis, ou arrête le site."""
            corps = self.lire_corps()
            if corps is None:
                return
            if self.path == "/fin":
                self.arreter()
                return
            try:
                validation.juger(json.loads(corps))
            except KeyError:
                self.envoyer({"erreur": "inconnu"}, 404)
            except ValueError as erreur:
                self.envoyer({"erreur": str(erreur)}, 400)
            else:
                self.envoyer({"ok": True})

    return ThreadingHTTPServer((ADRESSE, port), Site)
