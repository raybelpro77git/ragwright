import json
from pathlib import Path

import pdfplumber
import pytest

from ragwright.documents.pdf import lire_pdf
from ragwright.questions.fichiers import enregistrer_questions
from ragwright.questions.modele import Preuve, Question, Zone
from ragwright.questions.validation import (
    _lire_mots,
    creer_validation,
    situer,
    trouver_suites,
)

EXEMPLE = Path(__file__).parents[1] / "documents/exemple.pdf"


@pytest.fixture(scope="module")
def document():
    return lire_pdf(EXEMPLE, "exemple", "Exemple")[0]


def zone(document, texte):
    debut = document.texte.index(texte)
    return Zone(debut, debut + len(texte))


@pytest.mark.parametrize(
    ("numero", "texte", "haut"),
    [
        (3, "| Output voltage | 3.2 | 3.4 |", 78),
        (2, "## 1.1. Registers", 319),
        (4, "Text after the figure.", 313),
    ],
)
def test_situer_une_preuve(document, numero, texte, haut):
    with pdfplumber.open(EXEMPLE) as pdf:
        trouve, bas, *_ = situer(
            pdf.pages[numero - 1], document.texte, zone(document, texte)
        )
    assert trouve == pytest.approx(haut, abs=4)
    assert trouve < bas < trouve + 20


def test_texte_absent_de_la_page(document):
    absent = zone(document, "| Output voltage | 3.2 | 3.4 |")
    with pdfplumber.open(EXEMPLE) as pdf:
        assert situer(pdf.pages[3], document.texte, absent) is None


def test_page_de_validation(tmp_path, document):
    preuve = Preuve(
        "exemple",
        zone(document, "| Output voltage | 3.2 | 3.4 |"),
        (zone(document, "| Parameter | Min | Max |"),),
    )
    question = Question("p001", "tableau", None, "What is the maximum?", (preuve,))
    chemin = tmp_path / "questions.jsonl"
    enregistrer_questions([question], {"exemple": document}, chemin)
    fiche = json.loads(chemin.read_text(encoding="utf-8"))
    fiche |= {"traduction": "Quel est le maximum ?", "attendu": "3,4"}
    chemin.write_text(json.dumps(fiche), encoding="utf-8")

    sortie = tmp_path / "page.html"
    documents = {"exemple": document}
    assert creer_validation(chemin, documents, EXEMPLE.parent, sortie) == 1
    page = sortie.read_text(encoding="utf-8")
    assert "Quel est le maximum ?" in page
    # Les deux pages du tableau : l'en-tête, puis la réponse
    assert page.count("data:image/jpeg") == 2

    # Une question acceptée n'est plus proposée
    chemin.write_text(json.dumps(fiche | {"avis": "acceptée"}), encoding="utf-8")
    assert creer_validation(chemin, documents, EXEMPLE.parent, sortie) == 0


def test_milliers_reunis():
    # Le PDF colle « 1049,0 », le texte lu l'écrit « 1 049,0 »
    assert _lire_mots("| Au 31 mai | 1 049,0 | 7 161 |", True) == [
        "au",
        "31",
        "mai",
        "10490",
        "7161",
    ]


def test_milliers_en_deux_mots():
    # D'autres PDF écrivent « 1 » puis « 134,0 »
    assert _lire_mots("| Italie | 1 134,0 |", False) == ["italie", "1", "1340"]


def test_une_coche_compte_comme_un_mot():
    assert _lire_mots("| Hébergement | ● |  |", False) == ["hébergement", "■"]


def test_les_lignes_qui_suivent_sont_la_suite_de_la_reponse():
    texte = "Titre\n\nPris en charge :\n- secours,\n- déblai.\n\nNote\n\nAutre"
    zones = [
        Zone(texte.index(mot), texte.index(mot) + len(mot))
        for mot in ("Titre", "- secours,", "- déblai.", "Autre")
    ]
    preuve = Preuve("d", Zone(7, 23), tuple(zones))
    assert trouver_suites(texte, preuve) == [False, True, True, False]
