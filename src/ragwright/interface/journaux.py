"""Lit ce que l'agent a écrit, avec les numéros des fiches."""

import re
from pathlib import Path

from ragwright.agent.modele import Journal

# « essai 3 », « essais 3 et 5 », « essais 1, 2 et 4 »
MOTIF_ESSAIS = re.compile(r"\bessais? \d+(?:(?:, | et | ou )\d+)*")


def lire_journaux(dossier: Path) -> list[Journal]:
    """Lit les lancements de l'agent, du plus ancien au plus récent."""
    journaux = [
        Journal.model_validate_json(chemin.read_text(encoding="utf-8"))
        for motif in ("auto-*.json", "guide-*.json")
        for chemin in (dossier / "agent").glob(motif)
    ]
    return sorted(journaux, key=lambda journal: journal.date)


def lister_essais(journal: Journal) -> list[int]:
    """Donne les fiches d'un lancement, dans l'ordre où l'agent les compte."""
    faits = [tour.essai for tour in journal.tours if tour.essai is not None]
    return [journal.depart, *faits]


def renumeroter(texte: str, essais: list[int]) -> str:
    """Remplace les numéros de l'agent par ceux des fiches.

    L'agent compte ses essais à partir de 0, sans voir ceux des autres. Son
    « essai 3 » peut donc être la fiche 4.
    """

    def changer(trouve: re.Match) -> str:
        def lire(nombre: re.Match) -> str:
            rang = int(nombre[0])
            return str(essais[rang]) if rang < len(essais) else nombre[0]

        return re.sub(r"\d+", lire, trouve[0])

    return MOTIF_ESSAIS.sub(changer, texte)
