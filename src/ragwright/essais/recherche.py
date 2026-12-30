"""Plan et règle de décision des essais de recherche (V1.5).

Ce fichier a été écrit avant de voir les résultats, sauf le septième essai, ajouté
après les six premiers. Le découpage ne change pas : seule la recherche change. Chaque
essai est fait sur les deux groupes de documents.
"""

from dataclasses import dataclass

import numpy as np

from ragwright.decoupage.modele import Contexte, Strategie
from ragwright.decoupage.tableaux import Tableaux
from ragwright.essais.modele import Configuration
from ragwright.mesure.methodes import Recherche, Reranker
from ragwright.mesure.tirages import SEUIL, calculer_parts_premier

# Meilleur découpage par titres, avec le nom du document, dans chaque groupe
BASES = {
    "rcp": Configuration(strategie=Strategie.TITRES, taille=512, contexte=Contexte.NOM),
    "pdf": Configuration(
        strategie=Strategie.TITRES,
        taille=512,
        contexte=Contexte.NOM,
        tableaux=Tableaux.ENTETES,
    ),
}
# 201 questions trouvées avec harrier seul : l'objectif en demande 10 de plus
OBJECTIF = 211


@dataclass(frozen=True, order=True)
class Methode:
    """Façon de chercher, sans le découpage."""

    recherche: Recherche = Recherche.SENS
    racines: bool = False
    reranker: Reranker = Reranker.AUCUN
    combine: bool = False

    def appliquer(self, corpus: str) -> Configuration:
        """Donne la configuration complète pour un groupe de documents."""
        reglages = {
            "recherche": self.recherche,
            "racines": self.racines,
            "reranker": self.reranker,
            "combine": self.combine,
        }
        return Configuration(**(BASES[corpus].model_dump() | reglages))

    @property
    def nom(self) -> str:
        """Nom à afficher."""
        return self.appliquer("rcp").nom_recherche


REFERENCE = Methode()
MOTS = Methode(Recherche.MOTS)
FUSIONS = (Methode(Recherche.FUSION), Methode(Recherche.FUSION, racines=True))
RERANKERS = (Methode(reranker=Reranker.QWEN), Methode(reranker=Reranker.BGE))
# Ajouté après les six essais : Qwen seul fait perdre 11 questions que harrier trouve
COMBINAISON = Methode(reranker=Reranker.QWEN, combine=True)


@dataclass(frozen=True)
class Resultat:
    """Résultat d'une méthode sur les deux groupes de documents.

    Attributes:
        trouvees: Pour chaque groupe, une valeur par question : 1 si elle est trouvée
            à 1 000 tokens et 0 sinon.
        trouvees_500: Questions trouvées à 500 tokens, pour départager.
    """

    trouvees: dict[str, np.ndarray]
    trouvees_500: int

    @property
    def toutes(self) -> np.ndarray:
        """Réunit les questions des deux groupes."""
        return np.concatenate([self.trouvees[nom] for nom in sorted(self.trouvees)])

    @property
    def total(self) -> int:
        """Nombre de questions trouvées."""
        return int(self.toutes.sum())


def lister_methodes(resultats: dict[Methode, Resultat]) -> list[Methode]:
    """Donne la référence et les essais du plan que l'on peut déjà connaître.

    Le sixième essai réunit la meilleure fusion et le meilleur reranker : il n'est
    connu qu'après les cinq premiers.
    """
    plan = [REFERENCE, MOTS, *FUSIONS, *RERANKERS]
    if all(methode in resultats for methode in plan):

        def noter(methode: Methode) -> tuple[int, int]:
            return resultats[methode].total, resultats[methode].trouvees_500

        # À égalité, max garde le premier : la fusion la plus simple, puis Qwen
        fusion, relecture = max(FUSIONS, key=noter), max(RERANKERS, key=noter)
        plan.append(
            Methode(fusion.recherche, fusion.racines, reranker=relecture.reranker)
        )
        plan.append(COMBINAISON)
    return plan


def calculer_part(avant: Resultat, apres: Resultat) -> float:
    """Donne la part des tirages au sort où le second est premier."""
    deux = np.stack([avant.toutes, apres.toutes], axis=1)
    return float(calculer_parts_premier(deux)[1])


def est_retenue(methode: Methode, resultats: dict[Methode, Resultat]) -> bool:
    """Applique les deux conditions du plan.

    La méthode doit battre harrier seul dans au moins 90 % des tirages, sans faire
    baisser aucun des deux groupes.
    """
    avant, apres = resultats[REFERENCE], resultats[methode]
    baisse = any(apres.trouvees[nom].sum() < avant.trouvees[nom].sum() for nom in BASES)
    return not baisse and calculer_part(avant, apres) >= SEUIL


def choisir(resultats: dict[Methode, Resultat]) -> Methode:
    """Choisit la méthode à garder.

    On part de celle qui trouve le plus de questions. Si une méthode plus simple n'est
    pas battue par elle dans 90 % des tirages, on garde la plus simple. L'ordre du
    plan va du plus simple au plus lourd.
    """
    retenues = [
        methode
        for methode in lister_methodes(resultats)[1:]
        if methode in resultats and est_retenue(methode, resultats)
    ]
    if not retenues:
        return REFERENCE
    meilleure = max(retenues, key=lambda methode: resultats[methode].total)
    return next(
        methode
        for methode in retenues
        if methode == meilleure
        or calculer_part(resultats[methode], resultats[meilleure]) < SEUIL
    )
