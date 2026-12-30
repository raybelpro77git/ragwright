"""Ordre des essais, écrit avant de voir les résultats.

Pour les PDF, les essais se font en quatre étapes. Chaque étape part des deux
meilleurs essais des étapes d'avant : le choix est fait par le code, pas à la main.
"""

from ragwright.decoupage.modele import Contexte, Strategie
from ragwright.decoupage.tableaux import Tableaux
from ragwright.essais.modele import REPERE, Configuration, Fiche
from ragwright.mesure.mesurer import BUDGET_PRINCIPAL

STRATEGIES_COMPAREES = (Strategie.FIXE, Strategie.RECURSIF, Strategie.TITRES)
TAILLE_COMMUNE = 512


def lister_grille() -> list[Configuration]:
    """Donne les 18 configurations de la V0 dans l'ordre du plan, puis le repère."""
    return [
        *(
            Configuration(strategie=strategie, taille=taille, contexte=contexte)
            for taille in (256, 128, 512)
            for contexte in Contexte
            for strategie in STRATEGIES_COMPAREES
        ),
        REPERE,
    ]


def _classer(fiches: list[Fiche]) -> list[Configuration]:
    """Range les configurations de la meilleure à la moins bonne.

    À égalité à 1 000 tokens, on regarde le score à 500, puis le numéro d'essai.
    """

    def noter(fiche: Fiche) -> tuple[int, int, int]:
        trouvees = fiche.resultats.trouvees
        return -trouvees[BUDGET_PRINCIPAL], -trouvees[500], fiche.numero

    return [fiche.configuration for fiche in sorted(fiches, key=noter)]


def lister_plan(fiches: list[Fiche]) -> list[Configuration]:
    """Donne les configurations de la V1 à lancer, étape par étape.

    Args:
        fiches: Essais déjà faits, avec un résultat.

    Returns:
        Les configurations de toutes les étapes que l'on peut déjà connaître. Une
        étape est connue quand toutes celles d'avant sont finies.
    """
    faites = {fiche.configuration: fiche for fiche in fiches}
    plan = [
        Configuration(
            strategie=strategie, taille=taille, contexte=Contexte.NOM_ET_TITRES
        )
        for taille in (TAILLE_COMMUNE, 256)
        for strategie in STRATEGIES_COMPAREES
    ]

    def finies() -> bool:
        return all(configuration in faites for configuration in plan)

    def choisir(taille: int | None = None) -> list[Configuration]:
        candidates = [c for c in plan if taille in (None, c.taille)]
        return _classer([faites[c] for c in candidates])[:2]

    def ajouter(bases: list[Configuration], **reglage: object) -> None:
        for base in bases:
            nouvelle = Configuration(**(base.model_dump() | reglage))
            if nouvelle not in plan:
                plan.append(nouvelle)

    # Étape 2 : les deux autres façons d'écrire les tableaux
    if finies():
        bases = choisir(TAILLE_COMMUNE)
        ajouter(bases, tableaux=Tableaux.ENTETES)
        ajouter(bases, tableaux=Tableaux.LIGNES)
        # Étape 3 : sans répéter les titres
        if finies():
            ajouter(choisir(), contexte=Contexte.NOM)
            # Étape 4 : des passages deux fois plus longs
            if finies():
                ajouter(choisir(), taille=1024)
    return plan
