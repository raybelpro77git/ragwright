"""Mesures secondaires : à quelle place la preuve entière arrive-t-elle ?

Elles ne remplacent pas les questions trouvées avec 1 000 tokens lus. Un passage plus
long contient plus souvent la preuve : il fait monter ces mesures, même s'il remplit
toute la lecture. Elles servent donc à comparer des passages de même taille.
"""

from collections.abc import Sequence

PREMIERS = (1, 3, 5)


def calculer_mrr(places: Sequence[int | None]) -> float:
    """Calcule le MRR (*mean reciprocal rank*), entre 0 et 1.

    Une question vaut 1 si sa preuve est dans le premier passage, 1/2 dans le deuxième,
    1/3 dans le troisième. Elle vaut 0 si aucun passage ne contient la preuve entière.

    Args:
        places: Place de la preuve pour chaque question, à partir de 1, ou None.

    Raises:
        ValueError: S'il n'y a aucune question.
    """
    if not places:
        raise ValueError("Il faut au moins une question")
    return sum(1 / place for place in places if place is not None) / len(places)


def compter_premiers(places: Sequence[int | None]) -> dict[int, int]:
    """Compte les questions dont la preuve est dans les 1, 3 ou 5 premiers passages."""
    return {
        premiers: sum(place is not None and place <= premiers for place in places)
        for premiers in PREMIERS
    }
