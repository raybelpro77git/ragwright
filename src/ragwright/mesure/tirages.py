"""Bootstrap : le premier du classement le resterait-il avec d'autres questions ?"""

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
    """Donne l'intervalle à 95 % du nombre de questions trouvées par un essai.

    Args:
        reussites: Une valeur par question, 1 si elle est trouvée et 0 sinon.
    """
    generateur = np.random.default_rng(GRAINE)
    tirages = generateur.choice(reussites, size=(NOMBRE_TIRAGES, len(reussites)))
    bas, haut = np.percentile(tirages.sum(axis=1), [2.5, 97.5])
    return float(bas), float(haut)
