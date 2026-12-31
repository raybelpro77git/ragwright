"""Compare deux façons de trouver les niveaux des titres, avec le même réglage."""

import json
from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path

import numpy as np

from ragwright.essais.atelier import Atelier, obtenir_essai
from ragwright.essais.corpus import Corpus
from ragwright.essais.fichiers import lire_questions
from ragwright.essais.modele import Configuration, Fiche, Modele, Niveaux
from ragwright.mesure.mesurer import Etat
from ragwright.mesure.tirages import calculer_parts_premier


class Ecart(Modele):
    """Ce que les niveaux par taille changent.

    Attributes:
        titres_perdus: Questions dont le titre était perdu avec l'ancienne lecture.
        gagnees: Questions trouvées seulement avec les niveaux par taille.
        perdues: Questions trouvées seulement avec l'ancienne lecture.
        part: Part des tirages au sort où les niveaux par taille sont premiers. Une
            égalité compte pour moitié.
    """

    titres_perdus: list[str]
    gagnees: list[str]
    perdues: list[str]
    part: float

    @property
    def recuperees(self) -> list[str]:
        """Questions au titre perdu qui sont maintenant trouvées."""
        return [q for q in self.gagnees if q in self.titres_perdus]


def prendre_miennes(corpus: Corpus) -> Corpus:
    """Donne le corpus d'un projet avec les questions écrites par la personne."""
    return replace(
        corpus,
        nom=f"{corpus.nom}-miennes",
        questions=corpus.questions.parent / "miennes/questions.jsonl",
        essais=corpus.essais / "miennes",
        objectif=False,
    )


def comparer_niveaux(atelier: Atelier, origine: Path) -> Iterator[Fiche | Ecart]:
    """Mesure le réglage choisi par l'agent, avec chaque origine des niveaux.

    Args:
        atelier: Documents et questions de la mesure.
        origine: Dossier des essais où l'agent a choisi son réglage.

    Yields:
        La fiche de l'ancienne lecture, celle des niveaux par taille, puis l'écart.
    """
    chemin = atelier.racine / origine / "agent/auto-1.json"
    journal = json.loads(chemin.read_text(encoding="utf-8"))
    base = Configuration(**journal["configuration"])
    etats = []
    precedent = None
    for niveaux in Niveaux:
        fiche = obtenir_essai(
            atelier,
            base.model_copy(update={"niveaux": niveaux}),
            f"Niveaux des titres : {niveaux}",
            precedent,
        )
        precedent = fiche.numero
        lignes = lire_questions(atelier.essais, fiche.numero)
        etats.append({ligne.question: ligne.etat for ligne in lignes})
        yield fiche
    yield calculer_ecart(*etats)


def calculer_ecart(avant: dict[str, Etat], apres: dict[str, Etat]) -> Ecart:
    """Compare les résultats de deux lectures, question par question."""
    a = {q: etat is Etat.TROUVEE for q, etat in avant.items()}
    b = {q: apres[q] is Etat.TROUVEE for q in avant}
    tableau = np.array([[a[q], b[q]] for q in a])
    return Ecart(
        titres_perdus=[q for q, etat in avant.items() if etat is Etat.TITRE_PERDU],
        gagnees=[q for q in a if b[q] and not a[q]],
        perdues=[q for q in a if a[q] and not b[q]],
        part=round(float(calculer_parts_premier(tableau)[1]), 4),
    )
