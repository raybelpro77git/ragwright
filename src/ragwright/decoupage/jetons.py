"""Compte des tokens d'un document à partir de leurs positions."""

from bisect import bisect_left
from collections.abc import Callable

from ragwright.questions.modele import Zone

# Donne la position du premier caractère de chaque token d'un texte
Tokeniseur = Callable[[str], list[int]]


class Jetons:
    """Positions des tokens d'un document.

    Le document est lu une seule fois par le tokeniseur : compter les tokens
    d'une zone est ensuite presque instantané.
    """

    def __init__(self, texte: str, tokeniseur: Tokeniseur) -> None:
        """Calcule la position de chaque token.

        Args:
            texte: Texte complet du document.
            tokeniseur: Fonction qui donne le début de chaque token.
        """
        self.debuts = tokeniseur(texte)
        self.fin_texte = len(texte)

    def compter(self, zone: Zone) -> int:
        """Compte les tokens qui commencent dans une zone."""
        return bisect_left(self.debuts, zone.fin) - bisect_left(self.debuts, zone.debut)

    def avancer(self, debut: int, nombre: int) -> int:
        """Donne la position atteinte après un nombre de tokens.

        Args:
            debut: Position de départ.
            nombre: Nombre de tokens à lire.

        Returns:
            Le début du token suivant, ou la fin du texte.
        """
        place = bisect_left(self.debuts, debut) + nombre
        return self.debuts[place] if place < len(self.debuts) else self.fin_texte
