"""Bootstrap : le premier du classement le resterait-il avec d'autres questions ?"""

from dataclasses import dataclass

import numpy as np

NOMBRE_TIRAGES = 10_000
SEUIL = 0.90
GRAINE = 0


def calculer_parts_premier(reussites: np.ndarray) -> np.ndarray:
    """Tire les questions au sort et compte qui arrive premier.

    À chaque tirage, on prend autant de questions qu'au départ, au hasard et avec
    remise, puis on refait le classement. L'idée d'un seuil sur ces tirages vient
    de chunklab (https://github.com/Ludovico-Chieffallo/chunklab, licence MIT).

    Args:
        reussites: Une ligne par question et une colonne par essai, avec 1 si la
            question est trouvée et 0 sinon.

    Returns:
        Pour chaque essai, la part des tirages où il est premier. Une première
        place partagée est divisée entre les essais à égalité.
    """
    nombre = len(reussites)
    generateur = np.random.default_rng(GRAINE)
    # Nombre de fois où chaque question est tirée : une ligne par tirage
    poids = generateur.multinomial(
        nombre, np.full(nombre, 1 / nombre), size=NOMBRE_TIRAGES
    )
    scores = poids @ reussites.astype(np.int64)
    premiers = scores == scores.max(axis=1, keepdims=True)
    return (premiers / premiers.sum(axis=1, keepdims=True)).mean(axis=0)


def calculer_intervalle(reussites: np.ndarray) -> tuple[float, float]:
    """Donne l'intervalle à 95 % d'un total, avec des questions tirées au sort.

    Args:
        reussites: Une valeur par question : 1 si elle est trouvée et 0 sinon, ou
            un écart entre deux essais.
    """
    generateur = np.random.default_rng(GRAINE)
    tirages = generateur.choice(reussites, size=(NOMBRE_TIRAGES, len(reussites)))
    bas, haut = np.percentile(tirages.sum(axis=1), [2.5, 97.5])
    return float(bas), float(haut)


@dataclass(frozen=True)
class Comparaison:
    """Écart entre deux essais, sur les mêmes questions.

    Attributes:
        gagnees: Questions trouvées seulement par le second essai.
        perdues: Questions trouvées seulement par le premier.
        bas: Début de l'intervalle à 95 % de l'écart.
        haut: Fin de cet intervalle.
    """

    gagnees: int
    perdues: int
    bas: float
    haut: float

    @property
    def nette(self) -> bool:
        """Dit si l'écart garde le même signe dans tout l'intervalle."""
        return self.bas > 0 or self.haut < 0


def comparer_deux(avant: np.ndarray, apres: np.ndarray) -> Comparaison:
    """Compare deux essais question par question.

    C'est plus précis que de comparer deux totaux : une question difficile est
    difficile pour les deux essais, et ne crée donc pas de fausse différence.

    Args:
        avant: Une valeur par question pour le premier essai, 1 si elle est
            trouvée et 0 sinon.
        apres: Pareil pour le second essai, dans le même ordre.
    """
    ecarts = apres.astype(np.int64) - avant.astype(np.int64)
    bas, haut = calculer_intervalle(ecarts)
    return Comparaison(
        gagnees=int((ecarts == 1).sum()),
        perdues=int((ecarts == -1).sum()),
        bas=bas,
        haut=haut,
    )
