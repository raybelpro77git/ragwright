import re

import pytest

from ragwright.documents.rcp import construire_document

TEXTE_POSOLOGIE = """## Posologie

### Enfant

Donner 50 mg par jour. Ne pas dépasser 100 mg.

### Adulte

Donner 200 mg par jour. Ne pas dépasser 400 mg."""

TEXTE_CONTRE_INDICATIONS = """- ulcère évolutif,
- insuffisance rénale sévère."""


def compter_mots(texte):
    """Faux tokeniseur : un token par mot, pour calculer les résultats à la main."""
    return [mot.start() for mot in re.finditer(r"\S+", texte)]


@pytest.fixture
def tokeniseur():
    return compter_mots


@pytest.fixture
def document():
    commun = {"code_cis": "1", "molecule": "MOLECULE", "denomination": "MARQUE"}
    return construire_document(
        [
            {**commun, "numero": "4.2", "titre": "Posologie", "texte": TEXTE_POSOLOGIE},
            {
                **commun,
                "numero": "4.3",
                "titre": "Contre-indications",
                "texte": TEXTE_CONTRE_INDICATIONS,
            },
        ]
    )
