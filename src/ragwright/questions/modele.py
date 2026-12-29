"""Forme d'une question, avec les preuves qui permettent d'y répondre."""

from dataclasses import dataclass


@dataclass(frozen=True, order=True)
class Zone:
    """Partie d'un texte, notée par sa position.

    Attributes:
        debut: Position du premier caractère.
        fin: Position juste après le dernier caractère.
    """

    debut: int
    fin: int

    def __post_init__(self) -> None:
        """Refuse une zone vide ou inversée.

        Raises:
            ValueError: Si la fin n'est pas après le début.
        """
        if not 0 <= self.debut < self.fin:
            raise ValueError(f"Zone impossible : {self}")


@dataclass(frozen=True)
class Preuve:
    """Endroit d'un document qui suffit pour répondre à une question.

    Attributes:
        document: Identifiant du document.
        reponse: Phrase, élément de liste ou ligne de tableau qui répond.
        contextes: Zones sans lesquelles la réponse serait trompeuse : un titre
            ou une phrase d'annonce.
    """

    document: str
    reponse: Zone
    contextes: tuple[Zone, ...] = ()


@dataclass(frozen=True)
class Question:
    """Question dont la réponse est connue.

    Attributes:
        identifiant: Identifiant unique ("q001").
        type: Sujet de la question ("posologie").
        difficulte: Difficulté visée ("autres mots"), ou None.
        texte: Question posée.
        preuves: Preuves acceptées. Une seule suffit pour répondre.
    """

    identifiant: str
    type: str
    difficulte: str | None
    texte: str
    preuves: tuple[Preuve, ...]
