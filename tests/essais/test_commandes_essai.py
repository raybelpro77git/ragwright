import json

import pytest

from ragwright.commandes import creer_analyseur
from ragwright.essais.corpus import CORPUS, FINANCE
from ragwright.essais.recherche import BASES
from ragwright.mesure.methodes import Recherche, Reranker


def test_options_de_recherche():
    arguments = creer_analyseur().parse_args(
        "essai titres --corpus finance --recherche fusion --racines "
        "--reranker qwen --raison test".split()
    )
    assert arguments.recherche is Recherche.FUSION
    assert arguments.racines
    assert arguments.reranker is Reranker.QWEN
    assert not arguments.combine


def test_plan_de_recherche_sans_la_finance():
    # Le plan de la V1.5 porte sur deux corpus : un nouveau corpus n'y entre pas
    assert set(BASES) == {"rcp", "pdf"}
    assert set(CORPUS) == {"rcp", "pdf", "finance"}


def test_questions_a_accepter_avant_un_essai(tmp_path):
    chemin = tmp_path / FINANCE.questions
    chemin.parent.mkdir(parents=True)
    chemin.write_text(json.dumps({"id": "f001"}), encoding="utf-8")
    with pytest.raises(ValueError, match="f001"):
        FINANCE.verifier_questions(tmp_path)
