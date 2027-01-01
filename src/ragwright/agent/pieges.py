"""Fait écrire des questions sans réponse, pour voir si un LLM invente.

Le hasard choisit le sujet. L'agent rédacteur écrit la question, puis l'agent relecteur
cherche sa réponse dans les passages les plus proches. S'il en trouve une, la question
est retirée. Une personne valide celles qui restent.
"""

import random
from importlib.resources import files
from typing import Literal

from ragwright.agent.llm import Llm
from ragwright.agent.modele import Appel
from ragwright.agent.questions import (
    EndroitTire,
    Relecture,
    montrer_autour,
    tirer_endroits,
)
from ragwright.documents.modele import Document
from ragwright.essais.modele import Modele
from ragwright.essais.projets import Projet
from ragwright.questions.modele import Question

CONSIGNE_PIEGES = (
    files("ragwright.agent").joinpath("consigne_pieges.md").read_text(encoding="utf-8")
)
GENRES = ("détail absent", "cas voisin")
INTROUVABLE = "introuvable"


class Sujet(Modele):
    """Sujet tiré au sort pour une question sans réponse."""

    id: str
    genre: Literal["détail absent", "cas voisin"]
    endroit: EndroitTire


class ReponsePiege(Modele):
    """Réponse du LLM qui écrit la question."""

    possible: bool
    question: str
    manque: str


class Piege(Modele):
    """Question sans réponse, ou raison pour laquelle le sujet n'en permet pas.

    Attributes:
        sujet: Sujet tiré au sort.
        question: Question écrite, ou rien.
        manque: Ce que le document dit et ne dit pas sur ce sujet.
        appels: Appels du LLM.
    """

    sujet: Sujet
    question: str
    manque: str
    appels: list[Appel]


def tirer_sujets(documents: dict[str, Document], corpus: str) -> list[Sujet]:
    """Tire des sujets, en passant d'un document et d'un type à l'autre.

    Returns:
        Tous les sujets, dans l'ordre du tirage. On prend le suivant si l'un ne convient
        pas.
    """
    projet = Projet(nom=f"{corpus}-sans-reponse", langue="french", tableaux=0, textes=0)
    hasard = random.Random(f"{projet.graine}-{projet.nom}")
    groupes: dict[tuple[str, str], list[EndroitTire]] = {}
    for endroit in tirer_endroits(documents, projet):
        groupes.setdefault((endroit.type, endroit.document), []).append(endroit)
    sujets = []
    rang = 0
    while any(groupes.values()):
        # Un endroit de chaque groupe, puis on recommence
        for cle in sorted(groupes, key=lambda c: (c[1], c[0])):
            if groupes[cle]:
                rang += 1
                sujets.append(
                    Sujet(
                        id=f"s{rang:03}",
                        genre=hasard.choice(GENRES),
                        endroit=groupes[cle].pop(0),
                    )
                )
    return sujets


def ecrire_piege(llm: Llm, document: Document, sujet: Sujet) -> Piege:
    """Demande une question proche d'un endroit, mais sans réponse."""
    texte, _, _ = montrer_autour(document, sujet.endroit)
    message = (
        f"# Extrait de « {document.nom} »\n\n{texte}\n\n"
        f"# Genre demandé\n\n{sujet.genre}"
    )
    reponse = llm(CONSIGNE_PIEGES, message, ReponsePiege.model_json_schema())
    ecrite = ReponsePiege.model_validate(reponse.contenu)
    return Piege(
        sujet=sujet,
        question=ecrite.question.strip() if ecrite.possible else "",
        manque=ecrite.manque.strip(),
        appels=[reponse.appel],
    )


def convertir(piege: Piege) -> Question:
    """Donne la question d'un piège : elle n'a aucune preuve."""
    return Question(
        identifiant=piege.sujet.id,
        type="sans réponse",
        difficulte=piege.sujet.genre,
        texte=piege.question,
        preuves=(),
    )


def est_sans_reponse(relecture: Relecture) -> bool:
    """Dit si l'agent relecteur n'a trouvé aucune réponse."""
    return not relecture.lignes and INTROUVABLE in relecture.reponse.lower()
