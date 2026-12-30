"""Recherche par mots exacts avec BM25, et fusion de deux classements."""

import bm25s
import Stemmer

# Nombre retiré à l'avantage des premières places : valeur habituelle de la méthode
K_FUSION = 60
# Un nombre à virgule reste entier : « 0,8 » n'est pas « 0 » puis « 8 »
MOTIF_MOT = r"\d+(?:[.,]\d+)+|\w+"


def classer_par_mots(
    textes: list[str], questions: list[str], langue: str, racines: bool
) -> list[list[tuple[int, float]]]:
    """Classe les passages avec BM25.

    Args:
        textes: Texte de chaque passage.
        questions: Questions posées.
        langue: Langue des textes, "french" ou "english". Ses mots très courants,
            comme « le », ne comptent pas.
        racines: Vrai pour réduire chaque mot à sa racine : « alimenter » et
            « alimente » deviennent « aliment ».

    Returns:
        Pour chaque question, le numéro et la note des passages qui ont au moins un
        mot en commun avec elle, du meilleur au moins bon.
    """
    reglages = {
        "token_pattern": MOTIF_MOT,
        "stopwords": langue,
        "stemmer": Stemmer.Stemmer(langue) if racines else None,
        "show_progress": False,
    }
    index = bm25s.BM25()
    index.index(bm25s.tokenize(textes, **reglages), show_progress=False)
    classements = []
    for mots in bm25s.tokenize(questions, return_ids=False, **reglages):
        # Un mot absent de tous les passages n'apporte rien
        connus = [mot for mot in mots if mot in index.vocab_dict]
        notes = index.get_scores(connus) if connus else []
        trouves = [(i, float(note)) for i, note in enumerate(notes) if note > 0]
        classements.append(sorted(trouves, key=lambda x: (-x[1], x[0])))
    return classements


def fusionner(*classements: list[tuple[int, float]]) -> list[tuple[int, float]]:
    """Fusionne des classements d'après les rangs (Reciprocal Rank Fusion).

    Chaque classement donne 1 / (60 + rang) à chaque passage. Les notes ne sont pas
    utilisées : celles de harrier et de BM25 n'ont pas la même échelle.
    """
    notes: dict[int, float] = {}
    for classement in classements:
        for rang, (numero, _) in enumerate(classement, start=1):
            notes[numero] = notes.get(numero, 0) + 1 / (K_FUSION + rang)
    return sorted(notes.items(), key=lambda x: (-x[1], x[0]))
