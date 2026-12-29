"""Découpe un document et ajoute le contexte de chaque passage."""

from ragwright.decoupage.jetons import Jetons
from ragwright.decoupage.modele import Contexte, Passage, Strategie
from ragwright.decoupage.strategies import STRATEGIES
from ragwright.documents.modele import Document
from ragwright.questions.modele import Zone


def _trouver_lignes_titres(document: Document) -> dict[int, Zone]:
    """Donne la ligne de chaque titre, rangée par sa position de départ."""
    return {bloc.debut: Zone(bloc.debut, bloc.fin) for bloc in document.blocs}


def decouper_document(
    document: Document,
    jetons: Jetons,
    strategie: Strategie,
    taille: int,
    contexte: Contexte,
) -> list[Passage]:
    """Découpe un document en passages.

    Args:
        document: Document à découper.
        jetons: Tokens du document.
        strategie: Façon de choisir où couper.
        taille: Nombre maximal de tokens du texte, sans compter l'en-tête.
        contexte: Ce qui est écrit devant chaque passage.

    Returns:
        Les passages, dans l'ordre du texte.
    """
    lignes = _trouver_lignes_titres(document)
    passages = []
    for zone in STRATEGIES[strategie](document, jetons, taille):
        contextes: tuple[Zone, ...] = ()
        if contexte is Contexte.NOM_ET_TITRES:
            # Un titre déjà au début du passage n'est pas écrit deux fois
            contextes = tuple(
                lignes[titre.debut]
                for titre in document.trouver_titres(zone.debut)
                if titre.debut < zone.debut
            )
        passages.append(Passage(document.identifiant, (zone,), contextes))
    return passages
