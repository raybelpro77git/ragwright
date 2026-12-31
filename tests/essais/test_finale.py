import json
from dataclasses import replace
from pathlib import Path

import pytest

from ragwright.essais.corpus import CORPUS, FINANCE
from ragwright.essais.finale import (
    FICHIER_COMPARAISON,
    FICHIER_CORRIGE,
    FINANCE_CACHE,
    Bilan,
    Duel,
    decider,
    decider_projet,
    enregistrer_bilan,
    lire_choix,
)
from ragwright.essais.regles import RECETTE


def opposer(contre, part):
    return Duel(agent="agent 1", contre=contre, gagnees=[], perdues=[], part=part)


@pytest.mark.parametrize(
    ("recette", "regles", "debut"),
    [
        (0.95, 0.90, "L'agent est utile"),
        (0.95, 0.70, "Pas de gagnant net"),
        (0.50, 0.50, "Pas de gagnant net"),
        (0.95, 0.10, "L'agent n'est pas utile"),
    ],
)
def test_decision_du_plan(recette, regles, debut):
    duels = [
        opposer("recette fixe", recette),
        opposer("règles écrites", regles),
        # Le duel contre la personne est montré, mais ne décide de rien
        opposer("personne", 0.0),
    ]
    assert decider(duels).startswith(debut)


def test_les_questions_cachees_restent_a_part():
    assert FINANCE_CACHE.nom not in CORPUS
    assert FINANCE_CACHE.questions != FINANCE.questions
    assert FINANCE_CACHE.avis_demande


def test_choix_lus_dans_les_fichiers(tmp_path):
    dossier = tmp_path / FINANCE.essais
    (dossier / "agent").mkdir(parents=True)
    reglages = RECETTE.model_dump(mode="json")

    def ecrire(nom, contenu):
        (dossier / nom).write_text(json.dumps(contenu), encoding="utf-8")

    ecrire("regles.json", {"configuration": reglages | {"taille": 256}})
    ecrire("choix.json", {"personne": {"configuration": reglages | {"taille": 128}}})
    for numero in (1, 2):
        ecrire(f"agent/auto-{numero}.json", {"configuration": reglages})
    with pytest.raises(FileNotFoundError):
        lire_choix(tmp_path)
    ecrire("agent/auto-3.json", {"configuration": reglages | {"taille": 1024}})
    choix = lire_choix(tmp_path)
    assert [c.taille for c in choix.values()] == [512, 256, 128, 512, 512, 1024]


def test_le_premier_resultat_n_est_jamais_remplace(tmp_path):
    premier = Bilan(scores=[], duels=[], verdict="premier")
    enregistrer_bilan(premier, tmp_path)
    enregistrer_bilan(premier, tmp_path)
    assert not (tmp_path / FICHIER_CORRIGE).exists()
    enregistrer_bilan(Bilan(scores=[], duels=[], verdict="corrigé"), tmp_path)
    assert "premier" in (tmp_path / FICHIER_COMPARAISON).read_text(encoding="utf-8")
    assert "corrigé" in (tmp_path / FICHIER_CORRIGE).read_text(encoding="utf-8")


def test_un_projet_compare_seulement_la_recette_et_l_agent(tmp_path):
    projet = replace(FINANCE, nom="habitation", essais=Path("projets/h/essais"))
    dossier = tmp_path / projet.essais / "agent"
    dossier.mkdir(parents=True)
    reglages = RECETTE.model_dump(mode="json") | {"taille": 1024}
    (dossier / "auto-1.json").write_text(json.dumps({"configuration": reglages}))
    choix = lire_choix(tmp_path, projet)
    assert [(nom, c.taille) for nom, c in choix.items()] == [
        ("recette fixe", 512),
        ("agent 1", 1024),
    ]


@pytest.mark.parametrize(
    ("part", "debut"), [(0.9, "L'agent"), (0.5, "Pas de"), (0.1, "La recette")]
)
def test_decision_sur_un_projet(part, debut):
    assert decider_projet([opposer("recette fixe", part)]).startswith(debut)
