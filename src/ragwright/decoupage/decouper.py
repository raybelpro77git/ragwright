"""Découpe un document et ajoute le contexte de chaque passage."""

from bisect import bisect_right

from ragwright.decoupage.jetons import Jetons
from ragwright.decoupage.modele import Contexte, Passage, Strategie
from ragwright.decoupage.strategies import STRATEGIES
from ragwright.decoupage.tableaux import Tableaux, trouver_entete
from ragwright.documents.modele import Document
from ragwright.questions.modele import Zone


def _trouver_lignes_titres(document: Document) -> dict[int, Zone]:
    """Donne la ligne de chaque titre, rangée par sa position de départ."""
    return {bloc.debut: Zone(bloc.debut, bloc.fin) for bloc in document.blocs}


def _trouver_entetes(document: Document, zone: Zone) -> tuple[Zone, ...]:
    """Donne l'en-tête à répéter si le passage commence dans un tableau."""
    rang = bisect_right(document.blocs, zone.debut, key=lambda b: b.debut) - 1
    if rang < 0 or zone.debut >= document.blocs[rang].fin:
        return ()
    entete = trouver_entete(document, document.blocs[rang])
    return (entete,) if entete and entete.fin <= zone.debut else ()


def habiller(
    document: Document, zone: Zone, contexte: Contexte, tableaux: Tableaux
) -> Passage:
    """Ajoute à une zone ses titres et l'en-tête de son tableau."""
    contextes: tuple[Zone, ...] = ()
    if contexte is Contexte.NOM_ET_TITRES:
        lignes = _trouver_lignes_titres(document)
        # Un titre déjà au début du passage n'est pas écrit deux fois
        contextes = tuple(
            lignes[titre.debut]
            for titre in document.trouver_titres(zone.debut)
            if titre.debut < zone.debut
        )
    entetes = _trouver_entetes(document, zone) if tableaux is Tableaux.ENTETES else ()
    return Passage(document.identifiant, (zone,), contextes, entetes)


def decouper_document(
    document: Document,
    jetons: Jetons,
    strategie: Strategie,
    taille: int,
    contexte: Contexte,
    tableaux: Tableaux = Tableaux.TEL_QUEL,
) -> list[Passage]:
    """Découpe un document en passages.

    Args:
        document: Document à découper.
        jetons: Tokens du document.
        strategie: Façon de choisir où couper.
        taille: Nombre maximal de tokens du texte, sans compter l'en-tête.
        contexte: Ce qui est écrit devant chaque passage.
        tableaux: Façon d'écrire les tableaux. Pour les lignes réécrites, le
            document donné doit déjà être réécrit.

    Returns:
        Les passages, dans l'ordre du texte.
    """
    return [
        habiller(document, zone, contexte, tableaux)
        for zone in STRATEGIES[strategie](document, jetons, taille)
    ]
