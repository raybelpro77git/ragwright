"""Compare les notes du juge à celles d'une personne."""

from dataclasses import dataclass

from ragwright.agent.juge import Jugement
from ragwright.reponses.fiches import AvisDonne
from ragwright.reponses.notes import ReponseTiree

JUSTE = "juste"
# Écrits dans docs/plan-reponses.md avant la première note
ACCORDS_VOULUS = 36
PART_REPEREE = 0.8
MAUVAISES_MINIMUM = 10


@dataclass(frozen=True)
class Accord:
    """Ressemblance entre le juge et la personne.

    Attributes:
        total: Réponses comparées.
        meme_reussite: Réponses que les deux trouvent justes, ou pas justes.
        meme_verdict: Réponses avec exactement le même verdict.
        meme_appui: Réponses avec la même note pour les sources.
        mauvaises: Réponses que la personne ne trouve pas justes.
        reperees: Parmi elles, celles que le juge ne trouve pas justes non plus.
    """

    total: int
    meme_reussite: int
    meme_verdict: int
    meme_appui: int
    mauvaises: int
    reperees: int

    @property
    def atteint(self) -> bool:
        """Dit si le juge atteint son objectif sur le lot de vérification."""
        return (
            self.meme_reussite >= ACCORDS_VOULUS
            and self.mauvaises >= MAUVAISES_MINIMUM
            and self.reperees >= PART_REPEREE * self.mauvaises
        )


def comparer(
    tirees: list[ReponseTiree],
    notes: dict[str, AvisDonne],
    jugements: dict[str, Jugement],
) -> Accord:
    """Compte les accords sur les réponses notées par les deux."""
    paires = [
        (notes[t.id].valeurs, jugements[t.id])
        for t in tirees
        if t.id in notes and t.id in jugements
    ]
    mauvaises = [j for n, j in paires if n["verdict"] != JUSTE]
    return Accord(
        total=len(paires),
        meme_reussite=sum(
            (n["verdict"] == JUSTE) == (j.verdict == JUSTE) for n, j in paires
        ),
        meme_verdict=sum(n["verdict"] == j.verdict for n, j in paires),
        meme_appui=sum(n["appuyee"] == j.appuyee for n, j in paires),
        mauvaises=len(mauvaises),
        reperees=sum(j.verdict != JUSTE for j in mauvaises),
    )
