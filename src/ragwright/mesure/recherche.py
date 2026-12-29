"""Recherche des passages les plus proches d'une question, avec Qdrant."""

from contextlib import closing

import numpy as np
from qdrant_client import QdrantClient, models

COLLECTION = "passages"


def classer_passages(
    vecteurs_passages: np.ndarray, vecteurs_questions: np.ndarray
) -> list[list[tuple[int, float]]]:
    """Classe tous les passages pour chaque question, du plus proche au plus loin.

    Qdrant en mémoire compare la question à tous les passages, sans raccourci : le
    classement est exact. La collection et disparaît à la fin de l'essai.

    Args:
        vecteurs_passages: Un vecteur par passage.
        vecteurs_questions: Un vecteur par question.

    Returns:
        Pour chaque question, le numéro et le score de chaque passage.
    """
    nombre, dimensions = vecteurs_passages.shape
    with closing(QdrantClient(":memory:")) as client:
        client.create_collection(
            COLLECTION,
            vectors_config=models.VectorParams(
                size=dimensions, distance=models.Distance.COSINE
            ),
        )
        client.upload_collection(
            COLLECTION, vectors=vecteurs_passages, ids=range(nombre)
        )
        classements = []
        for vecteur in vecteurs_questions:
            points = client.query_points(
                COLLECTION,
                query=vecteur,
                limit=nombre,
                with_payload=False,
            ).points
            # À score égal, l'ordre du document : le résultat est toujours le même
            points.sort(key=lambda point: (-point.score, point.id))
            classements.append([(point.id, point.score) for point in points])
    return classements
