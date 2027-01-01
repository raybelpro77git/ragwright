import argparse
from dataclasses import replace
from pathlib import Path

import pytest

from ragwright.agent.llm import Reponse
from ragwright.agent.modele import Appel
from ragwright.reponses import commande
from ragwright.reponses.commande import REPONDEURS, commande_repondre, trouver_reponses
from ragwright.reponses.passages import (
    Lecture,
    PassageLu,
    enregistrer_passages,
    trouver_cache,
)

APPEL = Appel(modele="faux", tokens_lus=1, tokens_ecrits=1, secondes=1)


@pytest.fixture
def appels(tmp_path, monkeypatch):
    """Remplace les deux LLM par un faux, et compte ses appels."""
    passage = PassageLu(document="d", zones=[(0, 4)], texte="150 €.", preuve=True)
    lectures = [
        Lecture(question=f"q{i}", texte=f"Question {i} ?", passages={1000: [passage]})
        for i in range(3)
    ]
    enregistrer_passages(lectures, trouver_cache(tmp_path, "finance", 1))
    recus = []

    def llm(consigne, message, schema):
        recus.append(message)
        contenu = {"passages_cites": [1], "reponse": "150 €.", "trouve": True}
        return Reponse(contenu, APPEL)

    for nom, repondeur in REPONDEURS.items():
        monkeypatch.setitem(REPONDEURS, nom, replace(repondeur, creer=lambda: llm))
    monkeypatch.chdir(tmp_path)
    return recus


def demander(modele, premieres=0):
    commande_repondre(
        argparse.Namespace(
            modele=modele,
            corpus="finance",
            essai=1,
            tokens=1000,
            premieres=premieres,
        )
    )


def test_une_reponse_deja_obtenue_n_est_pas_redemandee(appels, capsys):
    demander("ministral", premieres=1)
    demander("ministral")
    assert len(appels) == 3
    demander("ministral")
    assert len(appels) == 3
    assert "Preuve lue (3) : répond 3" in capsys.readouterr().out
    chemin = trouver_reponses(Path.cwd(), "finance", 1, "ministral")
    assert len(chemin.read_text(encoding="utf-8").splitlines()) == 3


def test_rien_ne_part_sans_accord(appels, monkeypatch):
    monkeypatch.setattr("builtins.input", lambda _: "non")
    demander("claude")
    assert appels == []
    monkeypatch.setattr("builtins.input", lambda _: "oui")
    demander("claude")
    assert len(appels) == 3


def test_les_deux_llm_ont_leur_propre_fichier():
    chemins = {trouver_reponses(Path(), "finance", 1, n) for n in REPONDEURS}
    assert len(chemins) == len(commande.REPONDEURS)
