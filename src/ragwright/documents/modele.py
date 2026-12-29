"""Forme commune d'un document lu, quel que soit son fichier d'origine.

Le texte n'est jamais modifié ni recopié : les blocs et les titres notent
seulement leur position dans le texte (annotations par positions).
"""

import hashlib
from dataclasses import dataclass
from enum import StrEnum


class SorteBloc(StrEnum):
    """Sorte d'un bloc de texte."""

    TITRE = "titre"
    PARAGRAPHE = "paragraphe"
    LISTE = "liste"
    TABLEAU = "tableau"
    CODE = "code"


@dataclass(frozen=True)
class Bloc:
    """Morceau de texte que l'on préfère ne pas couper.

    Attributes:
        sorte: Titre, paragraphe, liste, tableau ou code.
        debut: Position du premier caractère.
        fin: Position juste après le dernier caractère.
        page: Page du fichier d'origine où il commence, à partir de 1, ou None.
        page_fin: Page où il finit, ou None.
        lignes_entete: Nombre de lignes d'en-tête, pour un tableau.
    """

    sorte: SorteBloc
    debut: int
    fin: int
    page: int | None = None
    page_fin: int | None = None
    lignes_entete: int = 0


@dataclass(frozen=True)
class Titre:
    """Titre, avec toute la zone de texte dont il parle.

    Attributes:
        texte: Texte du titre, sans marque de mise en forme.
        niveau: 1 pour le plus général, puis 2, 3…
        debut: Position du premier caractère du titre.
        fin: Position où s'arrête sa zone, avant le prochain titre de même
            niveau ou plus général.
    """

    texte: str
    niveau: int
    debut: int
    fin: int


@dataclass(frozen=True)
class Document:
    """Document lu, prêt à être découpé.

    Attributes:
        identifiant: Identifiant unique, le même d'un essai à l'autre.
        nom: Nom lisible, écrit devant chaque passage.
        texte: Texte complet. Toutes les positions s'y rapportent.
        blocs: Blocs, dans l'ordre du texte.
        titres: Titres, dans l'ordre du texte.
    """

    identifiant: str
    nom: str
    texte: str
    blocs: tuple[Bloc, ...]
    titres: tuple[Titre, ...]

    def __post_init__(self) -> None:
        """Refuse une position hors du texte, qui fausserait toute la mesure.

        Python ne signale pas l'erreur lui-même : texte[10:999] renvoie
        simplement la fin du texte.

        Raises:
            ValueError: Si un bloc ou un titre est vide ou sort du texte.
        """
        for element in (*self.blocs, *self.titres):
            if not 0 <= element.debut < element.fin <= len(self.texte):
                raise ValueError(
                    f"Position impossible dans {self.identifiant} : {element}"
                )

    @property
    def empreinte(self) -> str:
        """Code qui change dès qu'un caractère du texte change (SHA-256)."""
        return hashlib.sha256(self.texte.encode("utf-8")).hexdigest()

    def trouver_titres(self, position: int) -> list[Titre]:
        """Trouve les titres qui couvrent une position.

        Args:
            position: Position d'un caractère dans le texte.

        Returns:
            Les titres, du plus général au plus précis. La liste est vide si
            aucun titre ne couvre cette position.
        """
        # Un titre commence toujours avant ceux qu'il contient : l'ordre du
        # texte est donc aussi l'ordre du plus général au plus précis
        return [titre for titre in self.titres if titre.debut <= position < titre.fin]
