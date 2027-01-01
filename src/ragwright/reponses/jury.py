"""Réunit les réponses des LLM et les notes du juge.

Les commandes du terminal et l'interface lisent la même chose.
"""

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from ragwright.agent.juge import Jugement, juger
from ragwright.agent.juge import calculer_demande as demander_juge
from ragwright.agent.llm import (
    APPELS_EN_MEME_TEMPS,
    NOM_LLM,
    Llm,
    creer_llm,
    traiter_ensemble,
)
from ragwright.agent.ollama import creer_ollama
from ragwright.agent.reponse import ReponseDonnee, calculer_demande
from ragwright.documents.modele import Document
from ragwright.essais.corpus import CORPUS
from ragwright.preparation import Etape
from ragwright.reponses.bilan import ReponseJugee
from ragwright.reponses.notes import (
    DOSSIER,
    RECHERCHES,
    Attendue,
    ecrire_message_donnee,
    lire_attendues,
)
from ragwright.reponses.passages import Lecture


@dataclass(frozen=True)
class Repondeur:
    """LLM qui peut répondre.

    Attributes:
        nom: Nom montré à la personne.
        creer: Prépare le LLM.
        ensemble: Nombre d'appels en même temps.
        local: Vrai si les passages restent sur l'ordinateur.
    """

    nom: str
    creer: Callable[[], Llm]
    ensemble: int
    local: bool


REPONDEURS = {
    "ministral": Repondeur("Ministral 3 8B", creer_ollama, 1, True),
    "claude": Repondeur(NOM_LLM, creer_llm, APPELS_EN_MEME_TEMPS, False),
}


def trouver_reponses(racine: Path, corpus: str, essai: int, nom: str) -> Path:
    """Donne le fichier des réponses d'un LLM, pour les passages d'un essai."""
    dossier = racine / CORPUS[corpus].essais / "reponses" / f"{essai:04d}"
    return dossier / f"{nom}.jsonl"


def garder_actuelles(
    donnees: list[ReponseDonnee], lectures: list[Lecture], limite: int
) -> dict[str, ReponseDonnee]:
    """Garde les réponses faites avec la même consigne et les mêmes passages."""
    demandes = {lec.question: calculer_demande(lec, limite) for lec in lectures}
    return {
        d.question: d
        for d in donnees
        if d.limite == limite and demandes.get(d.question) == d.demande
    }


def lire_groupe(
    racine: Path, corpus: str
) -> tuple[dict[str, Attendue], dict[str, Document]]:
    """Lit les questions d'un groupe et leurs réponses attendues, et ses documents."""
    documents = {d.identifiant: d for d in CORPUS[corpus].lire_documents(racine)}
    return lire_attendues(racine, corpus, documents), documents


def lire_toutes(racine: Path) -> dict[str, dict[str, Attendue]]:
    """Lit les questions de tous les groupes, avec leurs réponses attendues."""
    return {corpus: lire_groupe(racine, corpus)[0] for corpus in RECHERCHES}


@dataclass(frozen=True)
class AJuger:
    """Réponse que le juge n'a pas encore notée.

    Attributes:
        nom: Identifiant écrit avec la note.
        message: Ce que le juge lira.
    """

    nom: str
    message: str


def associer(
    corpus: str,
    attendues: dict[str, Attendue],
    donnees: dict[str, ReponseDonnee],
    jugements: list[Jugement],
) -> tuple[list[ReponseJugee], list[AJuger]]:
    """Donne sa note à chaque réponse, et les réponses qui n'en ont pas encore.

    Une réponse « je ne trouve pas » n'a pas besoin de note.
    """
    gardees = {j.demande: j for j in jugements}
    jugees, reste = [], []
    # Toujours dans l'ordre des questions, et pas dans celui des réponses
    for nom, attendue in attendues.items():
        if (donnee := donnees.get(nom)) is None:
            continue
        jugement = None
        if donnee.trouve:
            message = ecrire_message_donnee(donnee, attendue)
            jugement = gardees.get(demander_juge(message))
            if jugement is None:
                reste.append(AJuger(nom, message))
                continue
        jugees.append(ReponseJugee(corpus, attendue.question, donnee, jugement))
    return jugees, reste


def rassembler(
    racine: Path,
    corpus: str,
    attendues: dict[str, Attendue],
    modele: str,
    limite: int,
) -> tuple[list[ReponseJugee], list[AJuger], int]:
    """Réunit les réponses d'un LLM pour un groupe, avec leurs notes.

    Returns:
        Les réponses notées, celles qui restent à noter, et le nombre de réponses que le
        LLM n'a pas encore données.
    """
    # Les notes de la vérification servent aussi : la demande était la même
    notes = Etape(racine / DOSSIER / "jugements.jsonl", Jugement).faits
    chemin = trouver_reponses(racine, corpus, RECHERCHES[corpus], modele)
    lectures = [a.lecture for a in attendues.values()]
    actuelles = garder_actuelles(Etape(chemin, ReponseDonnee).faits, lectures, limite)
    jugees, reste = associer(corpus, attendues, actuelles, notes)
    nommees = [AJuger(f"{corpus}-{a.nom}-{modele}-{limite}", a.message) for a in reste]
    return jugees, nommees, len(lectures) - len(actuelles)


def juger_tout(
    racine: Path,
    attendues: dict[str, dict[str, Attendue]],
    modele: str,
    limite: int,
    creer: Callable[[int], Llm | None],
) -> list[ReponseJugee] | None:
    """Fait noter toutes les réponses d'un LLM. Une note déjà donnée est gardée.

    Args:
        racine: Dossier du projet.
        attendues: Questions de tous les groupes.
        modele: LLM qui a répondu.
        limite: Nombre maximal de tokens lus.
        creer: Prépare le juge pour un nombre de réponses, ou None sans accord.

    Returns:
        Les réponses notées, ou None si la personne n'a pas donné son accord.

    Raises:
        ValueError: S'il manque des réponses.
    """

    def lire() -> dict[str, tuple[list[ReponseJugee], list[AJuger], int]]:
        return {
            corpus: rassembler(racine, corpus, liste, modele, limite)
            for corpus, liste in attendues.items()
        }

    lus = lire()
    for corpus, (_, _, manque) in lus.items():
        if manque:
            raise ValueError(
                f"Il manque {manque} réponses de {REPONDEURS[modele].nom} pour "
                f"« {corpus} » avec {limite} tokens : lance d'abord ragwright repondre"
            )
    travail = [a for _, reste, _ in lus.values() for a in reste]
    if travail:
        llm = creer(len(travail))
        if llm is None:
            return None
        etape = Etape(racine / DOSSIER / "jugements.jsonl", Jugement)
        for fait, jugement in enumerate(
            traiter_ensemble(lambda a: juger(llm, a.nom, a.message), travail), start=1
        ):
            etape.ajouter(jugement)
            if fait % 10 == 0 or fait == len(travail):
                print(f"  {fait} notées sur {len(travail)}", flush=True)
        lus = lire()
    return [jugee for jugees, _, _ in lus.values() for jugee in jugees]
