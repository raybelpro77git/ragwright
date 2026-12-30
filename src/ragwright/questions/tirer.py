"""Tire au sort les endroits des documents sur lesquels écrire une question.

Une personne ou une IA choisit volontiers les passages faciles. Ici, le hasard choisit
l'endroit, puis la question est écrite. Il partage aussi les questions entre le travail
et la fin : les deux lots ont donc la même difficulté, à la chance près.
"""

import random
from dataclasses import dataclass

from ragwright.documents.modele import Bloc, Document, SorteBloc

# Un paragraphe plus court ne dit presque rien
CARACTERES_MINIMUM = 150
RANGEES_MINIMUM = 3
LOTS = ("travail", "cache")


@dataclass(frozen=True)
class Endroit:
    """Bloc tiré au sort.

    Attributes:
        document: Identifiant du document.
        bloc: Place du bloc dans la liste des blocs.
        page: Page où il commence.
        type: « tableau » ou « texte ».
        lot: « travail » ou « cache ».
        rang: Ordre du tirage. Si un endroit ne permet aucune question utile, on
            prend le suivant.
    """

    document: str
    bloc: int
    page: int
    type: str
    lot: str
    rang: int


def _lire_type(document: Document, bloc: Bloc) -> str | None:
    """Dit si un bloc est assez long pour une question, et de quel type."""
    texte = document.texte[bloc.debut : bloc.fin]
    if bloc.sorte is SorteBloc.TABLEAU:
        rangees = texte.count("\n") + 1 - bloc.lignes_entete
        return "tableau" if rangees >= RANGEES_MINIMUM else None
    if bloc.sorte is SorteBloc.TITRE or len(texte) < CARACTERES_MINIMUM:
        return None
    return "texte"


def tirer_endroits(document: Document, graine: int) -> list[Endroit]:
    """Mélange les blocs d'un document et les partage entre les deux lots.

    Args:
        document: Document à parcourir.
        graine: Même graine, même tirage.

    Returns:
        Les endroits, rangés par lot, par type, puis dans l'ordre du tirage.
    """
    # Le nom du document change le tirage : deux rapports ne se suivent pas
    hasard = random.Random(f"{graine}-{document.identifiant}")
    endroits = []
    for type_bloc in ("tableau", "texte"):
        places = [
            place
            for place, bloc in enumerate(document.blocs)
            if _lire_type(document, bloc) == type_bloc
        ]
        hasard.shuffle(places)
        for position, place in enumerate(places):
            rang, lot = divmod(position, len(LOTS))
            page = document.blocs[place].page
            endroits.append(
                Endroit(
                    document.identifiant, place, page, type_bloc, LOTS[lot], rang + 1
                )
            )
    return sorted(endroits, key=lambda e: (LOTS.index(e.lot), e.type, e.rang))
