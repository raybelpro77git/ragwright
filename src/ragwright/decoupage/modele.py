"""Forme d'un passage et réglages d'un découpage."""

from dataclasses import dataclass
from enum import StrEnum

from ragwright.documents.modele import Document
from ragwright.questions.modele import Zone

SEPARATEUR = "\n\n"


class Strategie(StrEnum):
    """Façon de choisir où couper."""

    FIXE = "fixe"
    RECURSIF = "recursif"
    TITRES = "titres"
    REPERE = "repere"  # découpage écrit à la main pour rag-medicaments


class Contexte(StrEnum):
    """Ce qui est écrit devant chaque passage."""

    NOM = "nom"
    NOM_ET_TITRES = "nom_et_titres"


@dataclass(frozen=True)
class Passage:
    """Morceau d'un document, noté par ses positions.

    Attributes:
        document: Identifiant du document.
        zones: Parties du texte, dans l'ordre. Il n'y en a qu'une, sauf pour le
            repère, qui répète parfois une phrase d'annonce.
        contextes: Lignes de titre écrites devant le texte, en plus du nom.
        entetes: Lignes d'en-tête du tableau où le passage commence, répétées juste
            avant son texte.
    """

    document: str
    zones: tuple[Zone, ...]
    contextes: tuple[Zone, ...] = ()
    entetes: tuple[Zone, ...] = ()


def lire_zone(document: Document, zone: Zone) -> str:
    """Donne le texte d'une zone."""
    return document.texte[zone.debut : zone.fin]


def nettoyer_titre(document: Document, zone: Zone) -> Zone:
    """Retire d'une ligne de titre ses marques et les deux-points de la fin."""
    ligne = lire_zone(document, zone)
    debut = zone.debut + len(ligne) - len(ligne.lstrip("#+ "))
    return Zone(debut, zone.debut + len(ligne.rstrip(" :")))


@dataclass(frozen=True)
class PassageEcrit:
    """Passage comme il sera lu par le modèle.

    Attributes:
        texte: En-tête, puis texte du passage.
        places: Zones du document recopiées, avec leur place dans « texte ».
    """

    texte: str
    places: tuple[tuple[Zone, int], ...]


def ecrire_passage(document: Document, passage: Passage) -> PassageEcrit:
    """Écrit un passage : une ligne d'en-tête, puis son texte.

    L'en-tête contient le nom du document, puis les titres :
    "DOLIPRANE > 4.2 Posologie > Enfant".
    """
    texte = document.nom
    places = []
    for zone in passage.contextes:
        texte += " > "
        propre = nettoyer_titre(document, zone)
        # La place est celle de la ligne complète, marques comprises
        places.append((zone, len(texte) - (propre.debut - zone.debut)))
        texte += lire_zone(document, propre)
    for zone in passage.entetes:
        texte += SEPARATEUR
        places.append((zone, len(texte)))
        texte += lire_zone(document, zone)
    for rang, zone in enumerate(passage.zones):
        # Le tableau continue juste sous son en-tête répété
        texte += "\n" if passage.entetes and rang == 0 else SEPARATEUR
        places.append((zone, len(texte)))
        texte += lire_zone(document, zone)
    return PassageEcrit(texte, tuple(places))
