"""Les trois stratégies de découpage de la V0.

Chacune renvoie des zones dans l'ordre du texte, sans chevauchement. Entre deux
zones, il ne peut manquer que des espaces ou des sauts de ligne.
"""

import re
from collections.abc import Callable

from ragwright.decoupage.jetons import Jetons
from ragwright.documents.modele import Document, SorteBloc
from ragwright.questions.modele import Zone

# Du plus gros au plus fin : paragraphe, ligne, phrase, mot
SEPARATEURS = (
    re.compile(r"\n\n"),
    re.compile(r"\n"),
    re.compile(r"(?<=[.!?;])\s+"),
    re.compile(r"\s+"),
)

ESPACES = re.compile(r"\s")


def _rogner(texte: str, debut: int, fin: int) -> Zone | None:
    """Retire les espaces aux deux bouts, ou renvoie None s'il ne reste rien."""
    morceau = texte[debut:fin]
    debut += len(morceau) - len(morceau.lstrip())
    fin -= len(morceau) - len(morceau.rstrip())
    return Zone(debut, fin) if debut < fin else None


def decouper_fixe(document: Document, jetons: Jetons, taille: int) -> list[Zone]:
    """Coupe tous les N tokens, entre deux mots, sans regarder le sens.

    Args:
        document: Document à découper.
        jetons: Tokens du document.
        taille: Nombre maximal de tokens par zone.
    """
    texte = document.texte
    zones = []
    debut = 0
    while debut < len(texte):
        fin = jetons.avancer(debut, taille)
        if fin < len(texte):
            # Reculer jusqu'au dernier espace, sauf si un mot remplit toute la zone
            recul = fin
            while recul > debut and not ESPACES.match(texte, recul):
                recul -= 1
            fin = recul if recul > debut else fin
        zone = _rogner(texte, debut, fin)
        if zone:
            zones.append(zone)
        debut = fin
        while debut < len(texte) and ESPACES.match(texte, debut):
            debut += 1
    return zones


def _couper(
    texte: str, zone: Zone, jetons: Jetons, taille: int, niveau: int = 0
) -> list[Zone]:
    """Coupe une zone trop longue au séparateur le plus gros possible.

    Les morceaux voisins sont ensuite réunis tant qu'ils tiennent ensemble : on
    évite ainsi une poussière de petits passages.
    """
    if jetons.compter(zone) <= taille or niveau == len(SEPARATEURS):
        return [zone]

    bornes = [zone.debut]
    for separateur in SEPARATEURS[niveau].finditer(texte, zone.debut, zone.fin):
        bornes.append(separateur.end())
    bornes.append(zone.fin)

    morceaux: list[Zone] = []
    for debut, fin in zip(bornes, bornes[1:], strict=False):
        morceau = _rogner(texte, debut, fin)
        if morceau is None:
            continue
        for partie in _couper(texte, morceau, jetons, taille, niveau + 1):
            if morceaux:
                reunion = Zone(morceaux[-1].debut, partie.fin)
                if jetons.compter(reunion) <= taille:
                    morceaux[-1] = reunion
                    continue
            morceaux.append(partie)
    return morceaux


def decouper_recursif(document: Document, jetons: Jetons, taille: int) -> list[Zone]:
    """Coupe entre deux paragraphes, sinon deux lignes, deux phrases ou deux mots.

    Args:
        document: Document à découper.
        jetons: Tokens du document.
        taille: Nombre maximal de tokens par zone.
    """
    entier = Zone(0, len(document.texte))
    return _couper(document.texte, entier, jetons, taille)


def decouper_titres(document: Document, jetons: Jetons, taille: int) -> list[Zone]:
    """Coupe à chaque titre, puis comme le récursif si la partie est trop longue.

    Un titre suivi directement d'un autre titre reste avec lui : un passage ne
    contient jamais seulement un titre, sauf à la fin du document.

    Args:
        document: Document à découper.
        jetons: Tokens du document.
        taille: Nombre maximal de tokens par zone.
    """
    debuts = [0]
    precedent = None
    for bloc in document.blocs:
        ouvre = bloc.sorte is SorteBloc.TITRE and precedent is not SorteBloc.TITRE
        if ouvre and bloc.debut > 0:
            debuts.append(bloc.debut)
        precedent = bloc.sorte

    zones = []
    for debut, fin in zip(debuts, [*debuts[1:], len(document.texte)], strict=True):
        partie = _rogner(document.texte, debut, fin)
        if partie:
            zones.extend(_couper(document.texte, partie, jetons, taille))
    return zones


STRATEGIES: dict[str, Callable[[Document, Jetons, int], list[Zone]]] = {
    "fixe": decouper_fixe,
    "recursif": decouper_recursif,
    "titres": decouper_titres,
}
