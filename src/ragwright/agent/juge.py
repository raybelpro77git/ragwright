"""Agent juge : il note une réponse avec la même grille qu'une personne."""

import hashlib
from importlib.resources import files
from typing import Literal

from ragwright.agent.llm import Llm
from ragwright.agent.modele import Appel
from ragwright.essais.modele import Modele

_LU = [
    files("ragwright").joinpath(chemin).read_text(encoding="utf-8").strip()
    for chemin in ("agent/consigne_juge.md", "reponses/grille.md")
]
CONSIGNE_JUGE = _LU[0].replace("{grille}", _LU[1])


class ReponseJuge(Modele):
    """Forme demandée au juge. Il analyse avant de donner ses notes."""

    analyse: str
    verdict: Literal["juste", "incomplète", "fausse"]
    appuyee: Literal["oui", "non"]


class Jugement(Modele):
    """Notes du juge pour une réponse.

    Attributes:
        id: Identifiant de la réponse notée.
        verdict: « juste », « incomplète » ou « fausse ».
        appuyee: « oui » si ses sources disent tout ce qu'elle affirme.
        analyse: Raison donnée par le juge.
        demande: Empreinte de la consigne et du message, pour savoir s'ils ont changé.
        appel: Appel du LLM.
    """

    id: str
    verdict: Literal["juste", "incomplète", "fausse"]
    appuyee: Literal["oui", "non"]
    analyse: str
    demande: str
    appel: Appel


def ecrire_message(
    question: str, attendu: str, reponse: str, sources: dict[int, str]
) -> str:
    """Écrit ce que le juge lit. Le nom du modèle qui a répondu n'y est jamais.

    Args:
        question: Question posée.
        attendu: Réponse attendue.
        reponse: Réponse à noter.
        sources: Passages cités, rangés par numéro.
    """
    passages = "\n\n".join(f"[{n}] {texte}" for n, texte in sources.items())
    return (
        f"# Question\n\n{question}\n\n# Réponse attendue\n\n{attendu}\n\n"
        f"# Réponse à noter\n\n{reponse}\n\n"
        f"# Passages cités\n\n{passages or 'aucun'}"
    )


def calculer_demande(message: str) -> str:
    """Résume tout ce que le juge reçoit en 16 caractères."""
    return hashlib.sha256(f"{CONSIGNE_JUGE}\n{message}".encode()).hexdigest()[:16]


def juger(llm: Llm, identifiant: str, message: str) -> Jugement:
    """Demande les deux notes d'une réponse."""
    brute = llm(CONSIGNE_JUGE, message, ReponseJuge.model_json_schema())
    note = ReponseJuge.model_validate(brute.contenu)
    return Jugement(
        id=identifiant,
        **note.model_dump(),
        demande=calculer_demande(message),
        appel=brute.appel,
    )
