import json

import pytest

from ragwright.decoupage.modele import ecrire_passage, lire_zone
from ragwright.decoupage.repere import lire_repere


@pytest.fixture
def lire(tmp_path, document):
    def lire_textes(*textes, contexte="4.2 Posologie > Posologie > Adulte"):
        chemin = tmp_path / "passages.jsonl"
        lignes = [
            {
                "code_cis": "1",
                "numero": "4.2",
                "contexte": f"MOLECULE – MARQUE > {contexte}",
                "texte": texte,
            }
            for texte in textes
        ]
        chemin.write_text("\n".join(map(json.dumps, lignes)), encoding="utf-8")
        return lire_repere(chemin, {"1": document})["1"]

    return lire_textes


def test_positions_retrouvees(lire, document):
    (passage,) = lire("Donner 200 mg par jour. Ne pas dépasser 400 mg.")
    assert lire_zone(document, passage.zones[0]).startswith("Donner 200 mg")
    assert ecrire_passage(document, passage).texte == (
        "MOLECULE – MARQUE > 4.2 Posologie > Posologie > Adulte\n\n"
        "Donner 200 mg par jour. Ne pas dépasser 400 mg."
    )


def test_ligne_repetee_garde_sa_place_d_origine(lire):
    premier = "Donner 50 mg par jour. Ne pas dépasser 100 mg."
    second = "Donner 200 mg par jour. Ne pas dépasser 400 mg."
    un, deux = lire(
        premier, f"{premier}\n\n{second}", contexte="4.2 Posologie > Posologie"
    )
    assert len(deux.zones) == 2
    assert deux.zones[0] == un.zones[0]


def test_texte_ou_titre_inconnu(lire):
    with pytest.raises(ValueError, match="Texte introuvable"):
        lire("Phrase absente.")
    with pytest.raises(ValueError, match="Titre introuvable"):
        lire("Donner 200 mg par jour. Ne pas dépasser 400 mg.", contexte="4.2 Autre")
