import json
from dataclasses import replace

import pytest

from ragwright.documents.modele import Document
from ragwright.questions.fichiers import charger_questions, enregistrer_questions
from ragwright.questions.modele import Preuve, Question, Zone

DOCUMENT = Document("1", "Exemple", "Enfant\n\n50 mg par jour, à répartir.", (), ())
PREUVE = Preuve("1", reponse=Zone(8, 21), contextes=(Zone(0, 6),))
QUESTION = Question("q1", "posologie", None, "Quelle dose ?", (PREUVE,))


@pytest.fixture
def chemin(tmp_path):
    fichier = tmp_path / "questions" / "travail.jsonl"
    enregistrer_questions([QUESTION], {"1": DOCUMENT}, fichier)
    return fichier


def modifier(chemin, **changements):
    fiche = json.loads(chemin.read_text(encoding="utf-8"))
    fiche["preuves"][0].update(changements)
    chemin.write_text(json.dumps(fiche), encoding="utf-8")


def test_relire_ce_qui_est_enregistre(chemin):
    assert charger_questions(chemin, {"1": DOCUMENT}) == [QUESTION]


def test_texte_du_document_jamais_enregistre(chemin):
    assert "50 mg" not in chemin.read_text(encoding="utf-8")


def test_document_modifie_refuse(chemin):
    modifie = replace(DOCUMENT, texte=DOCUMENT.texte.replace("50", "60"))
    with pytest.raises(ValueError, match="a changé"):
        charger_questions(chemin, {"1": modifie})


def test_document_absent_refuse(chemin):
    with pytest.raises(ValueError, match="absent"):
        charger_questions(chemin, {})


def test_position_hors_du_document_refusee(chemin):
    modifier(chemin, reponse=[8, 999])
    with pytest.raises(ValueError, match="hors du document"):
        charger_questions(chemin, {"1": DOCUMENT})


def test_question_sans_preuve_refusee(chemin):
    enregistrer_questions([replace(QUESTION, preuves=())], {"1": DOCUMENT}, chemin)
    with pytest.raises(ValueError, match="sans preuve"):
        charger_questions(chemin, {"1": DOCUMENT})
