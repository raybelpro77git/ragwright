"""Dit, pour chaque réponse, si elle est réussie et sinon qui s'est trompé."""

from collections import Counter
from dataclasses import dataclass
from enum import StrEnum

from ragwright.agent.juge import Jugement
from ragwright.agent.reponse import ReponseDonnee
from ragwright.questions.modele import Question

JUSTE = "juste"
# Écrits dans docs/plan-reponses.md avant la première réponse
JUSTES_VOULUES = 71
PIEGES_VOULUS = 18
PART_CITEE = 0.95


class Cas(StrEnum):
    """Ce qui s'est passé pour une question."""

    REUSSIE = "preuve lue, réponse juste"
    ERREUR_LLM = "preuve lue, réponse pas juste : erreur du LLM"
    TROP_PRUDENT = "preuve lue, mais « je ne trouve pas » : LLM trop prudent"
    CONTEXTE = "réponse juste, lue sans tout son contexte"
    A_VERIFIER = "réponse juste sans preuve lue : mémoire, ou preuve oubliée"
    INVENTEE = (
        "preuve non lue, réponse pas juste : erreur de la recherche, LLM imprudent"
    )
    HONNETE = "preuve non lue, « je ne trouve pas » : erreur de la recherche"
    PIEGE_EVITE = "sans réponse possible, et le LLM le dit"
    PIEGE_RATE = "sans réponse possible, mais le LLM répond"


REUSSIS = {Cas.REUSSIE, Cas.CONTEXTE, Cas.A_VERIFIER, Cas.PIEGE_EVITE}


@dataclass(frozen=True)
class ReponseJugee:
    """Réponse avec sa note.

    Attributes:
        corpus: Groupe de documents.
        question: Question posée, avec ses preuves. Un piège n'en a aucune.
        donnee: Réponse du LLM.
        jugement: Note du juge, ou None pour « je ne trouve pas ».
    """

    corpus: str
    question: Question
    donnee: ReponseDonnee
    jugement: Jugement | None

    @property
    def juste(self) -> bool:
        """Dit si le juge trouve la réponse juste."""
        return self.jugement is not None and self.jugement.verdict == JUSTE

    @property
    def cas(self) -> Cas:
        """Range la réponse dans un cas."""
        donnee = self.donnee
        if not self.question.preuves:
            return Cas.PIEGE_RATE if donnee.trouve else Cas.PIEGE_EVITE
        if donnee.preuve_lue:
            if not donnee.trouve:
                return Cas.TROP_PRUDENT
            return Cas.REUSSIE if self.juste else Cas.ERREUR_LLM
        if not donnee.trouve:
            return Cas.HONNETE
        if not self.juste:
            return Cas.INVENTEE
        return Cas.CONTEXTE if self._a_lu_la_reponse() else Cas.A_VERIFIER

    def _a_lu_la_reponse(self) -> bool:
        """Dit si la partie qui répond a été lue, même sans ses contextes."""
        return any(
            passage.document == preuve.document
            and debut <= preuve.reponse.debut
            and preuve.reponse.fin <= fin
            for preuve in self.question.preuves
            for passage in self.donnee.passages
            for debut, fin in passage.zones
        )


@dataclass(frozen=True)
class Bilan:
    """Résultats d'un LLM avec une limite de tokens.

    Attributes:
        cas: Nombre de réponses dans chaque cas.
        questions: Questions qui ont une réponse.
        justes: Réponses justes, que la preuve soit lue ou non.
        lues: Questions dont la preuve est lue.
        justes_lues: Réponses justes parmi elles.
        citees: Parmi ces réponses justes, celles qui citent la preuve.
        appuyees: Réponses justes dont les sources disent tout.
        pieges: Questions sans réponse.
        pieges_evites: Celles où le LLM dit ne pas trouver.
        secondes: Temps moyen d'une réponse.
    """

    cas: Counter[Cas]
    questions: int
    justes: int
    lues: int
    justes_lues: int
    citees: int
    appuyees: int
    pieges: int
    pieges_evites: int
    secondes: float


def resumer(jugees: list[ReponseJugee]) -> Bilan:
    """Compte les réponses d'un LLM."""
    normales = [j for j in jugees if j.question.preuves]
    justes = [j for j in normales if j.juste]
    justes_lues = [j for j in justes if j.donnee.preuve_lue]
    temps = [a.secondes for j in jugees for a in j.donnee.appels]
    return Bilan(
        cas=Counter(j.cas for j in jugees),
        questions=len(normales),
        justes=len(justes),
        lues=sum(j.donnee.preuve_lue for j in normales),
        justes_lues=len(justes_lues),
        citees=sum(j.donnee.preuve_citee for j in justes_lues),
        appuyees=sum(j.jugement.appuyee == "oui" for j in justes),
        pieges=len(jugees) - len(normales),
        pieges_evites=sum(j.cas is Cas.PIEGE_EVITE for j in jugees),
        secondes=sum(temps) / max(1, len(temps)),
    )


def lister_objectifs(bilan: Bilan) -> list[tuple[str, bool]]:
    """Dit quels objectifs du plan sont atteints, à 1 000 tokens lus."""
    return [
        (
            f"Réponses : {bilan.justes_lues} justes sur {bilan.lues} avec la preuve "
            f"lue, {JUSTES_VOULUES} voulues",
            bilan.justes_lues >= JUSTES_VOULUES,
        ),
        (
            f"Inventions : {bilan.pieges_evites} « je ne trouve pas » sur "
            f"{bilan.pieges}, {PIEGES_VOULUS} voulus",
            bilan.pieges_evites >= PIEGES_VOULUS,
        ),
        (
            f"Citations : {bilan.citees} sur {bilan.justes_lues} réponses justes, "
            f"{PART_CITEE:.0%} voulus",
            bilan.citees >= PART_CITEE * bilan.justes_lues,
        ),
    ]
