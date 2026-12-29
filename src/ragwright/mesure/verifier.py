"""Vérifie la mesure en refaisant un résultat connu.

La V1 de rag-medicaments trouvait 36 questions sur 40, avec harrier seul, 5
passages et l'ancienne règle : l'extrait attendu est dans la bonne section. Si le
nouveau code ne retrouve pas ce score, ses autres chiffres ne valent rien.
"""

import json
from pathlib import Path

from ragwright.mesure.embeddings import (
    CONSIGNE_QUESTION,
    Vectoriseur,
    vectoriser_avec_cache,
)
from ragwright.mesure.recherche import classer_passages

SCORE_CONNU = 36
RATEES_CONNUES = ("q013", "q015", "q033", "q037")
NOMBRE_PASSAGES = 5


def verifier_mesure(
    textes: list[str],
    chemin_passages: Path,
    chemin_questions: Path,
    vectoriseur: Vectoriseur,
    cache: Path,
) -> tuple[int, list[str]]:
    """Refait l'évaluation de la V1 de rag-medicaments.

    Args:
        textes: Passages réécrits par ragwright, dans l'ordre du fichier.
        chemin_passages: Fichier passages.jsonl du premier projet.
        chemin_questions: Questions de validation du premier projet.
        vectoriseur: Transforme des textes en vecteurs.
        cache: Dossier des vecteurs déjà calculés.

    Returns:
        Le nombre de questions trouvées, et les identifiants des questions ratées.

    Raises:
        ValueError: Si un passage réécrit est différent de l'original.
    """
    with chemin_passages.open(encoding="utf-8") as fichier:
        fiches = [json.loads(ligne) for ligne in fichier]
    with chemin_questions.open(encoding="utf-8") as fichier:
        questions = [json.loads(ligne) for ligne in fichier]
    # Les questions pièges n'ont pas de réponse attendue
    questions = [question for question in questions if question["attendus"]]

    # Mêmes mots, dans le même ordre ; quelques sauts de ligne peuvent changer
    originaux = [f"{fiche['contexte']} {fiche['texte']}".split() for fiche in fiches]
    if [texte.split() for texte in textes] != originaux:
        raise ValueError("Les passages réécrits sont différents des originaux")

    classements = classer_passages(
        vectoriser_avec_cache(textes, None, vectoriseur, cache),
        vectoriser_avec_cache(
            [question["question"] for question in questions],
            CONSIGNE_QUESTION,
            vectoriseur,
            cache,
        ),
    )
    ratees = []
    for question, classement in zip(questions, classements, strict=True):
        lus = [fiches[numero] for numero, _ in classement[:NOMBRE_PASSAGES]]
        trouvee = any(
            attendu["id_section"] == fiche["id_section"]
            and (
                attendu["extrait"] in fiche["contexte"]
                or attendu["extrait"] in fiche["texte"]
            )
            for fiche in lus
            for attendu in question["attendus"]
        )
        if not trouvee:
            ratees.append(question["id"])
    return len(questions) - len(ratees), ratees
