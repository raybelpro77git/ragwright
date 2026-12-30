"""Relecture des premiers passages par un modèle qui les lit avec la question."""

from collections.abc import Callable

from ragwright.mesure.methodes import Reranker

# Nombre de passages relus. Avec harrier seul, 29 des 31 échecs ont le bon passage
# dans les 50 premiers
PASSAGES_RELUS = 50
# Versions exactes : une mise à jour changerait les notes
MODELES = {
    Reranker.BGE: (
        "BAAI/bge-reranker-v2-m3",
        "953dc6f6f85a1b2dbfca4c34a2796e7dde08d41e",
    ),
    Reranker.QWEN: (
        "Qwen/Qwen3-Reranker-0.6B",
        "e61197ed45024b0ed8a2d74b80b4d909f1255473",
    ),
}
# Consigne donnée à Qwen si un essai n'en choisit pas une autre. BGE n'en utilise pas.
# Elle est en anglais, comme le conseille la fiche du modèle
CONSIGNE_QWEN = (
    "Given a question about technical or medical documentation, "
    "retrieve the passage that contains the answer"
)
# Textes traités en même temps par une carte graphique de 8 Go
BATCH_SIZE = 8

Relecteur = Callable[[list[tuple[str, str]]], list[float]]


def creer_relecteur(reranker: Reranker, consigne: str = "") -> Relecteur:
    """Charge un reranker.

    Args:
        reranker: Modèle à charger.
        consigne: Consigne de Qwen. Vide pour garder CONSIGNE_QWEN.

    Returns:
        Une fonction qui note des couples (question, passage).
    """
    # Importé ici : ces bibliothèques sont longues à charger
    from sentence_transformers import CrossEncoder
    from torch.nn import Identity

    nom, version = MODELES[reranker]
    options = {}
    if reranker is Reranker.QWEN:
        options = {
            "prompts": {"ragwright": consigne or CONSIGNE_QWEN},
            "default_prompt_name": "ragwright",
        }
    modele = CrossEncoder(
        nom, revision=version, model_kwargs={"dtype": "float16"}, **options
    )

    def relire(couples: list[tuple[str, str]]) -> list[float]:
        notes = modele.predict(
            couples,
            batch_size=BATCH_SIZE,
            # Note brute : ramenée entre 0 et 1, elle créerait des égalités
            activation_fn=Identity(),
            show_progress_bar=False,
        )
        return [float(note) for note in notes]

    return relire


def reclasser(
    question: str,
    classement: list[tuple[int, float]],
    textes: list[str],
    relire: Relecteur,
) -> list[tuple[int, float]]:
    """Remet dans l'ordre les 50 premiers passages, d'après le reranker.

    Les passages suivants gardent leur place. À note égale, l'ordre de la recherche
    décide.
    """
    premiers = classement[:PASSAGES_RELUS]
    notes = relire([(question, textes[numero]) for numero, _ in premiers])
    relus = [(numero, note) for (numero, _), note in zip(premiers, notes, strict=True)]
    relus.sort(key=lambda x: -x[1])
    return relus + classement[PASSAGES_RELUS:]
