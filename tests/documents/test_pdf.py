from dataclasses import replace
from pathlib import Path

import pytest

from ragwright.documents.fichiers import (
    Source,
    enregistrer_document,
    lire_document,
    verifier_pdf,
)
from ragwright.documents.modele import SorteBloc
from ragwright.documents.pdf import (
    Morceau,
    _continuer_tableau,
    _lire_cellule,
    lire_pdf,
)
from ragwright.extraction.controle import choisir_pages

EXEMPLE = Path(__file__).with_name("exemple.pdf")


@pytest.fixture(scope="module")
def lecture():
    return lire_pdf(EXEMPLE, "exemple", "Exemple")


@pytest.fixture(scope="module")
def document(lecture):
    return lecture[0]


def lire(document, sorte):
    return [
        document.texte[bloc.debut : bloc.fin]
        for bloc in document.blocs
        if bloc.sorte is sorte
    ]


def test_tous_les_titres_du_sommaire(lecture):
    document, manques = lecture
    assert manques == []
    assert [(t.texte, t.niveau) for t in document.titres] == [
        ("1. Power", 1),
        ("1.1. Registers", 2),
        ("2. Pins", 1),
        ("2.1. Registers", 2),
    ]


def test_ce_qui_entoure_le_texte_est_ignore(document):
    for absent in ("Mentions", "Datasheet", "Texte dans une figure", "schema"):
        assert absent not in document.texte


def test_tableau_recolle_entre_deux_pages(document):
    assert lire(document, SorteBloc.TABLEAU) == [
        "| Parameter | Min | Max |\n"
        "| Input voltage | 1.8 | 5.5 |\n"
        "| Output voltage | 3.2 | 3.4 |",
        # La suite n'a du texte que dans une colonne : c'est encore le tableau
        "| Bits | Description | Type |\n| 4:0 | 0 apb 1 sram | RW |",
    ]
    tableau, _ = [b for b in document.blocs if b.sorte is SorteBloc.TABLEAU]
    assert (tableau.page, tableau.page_fin, tableau.lignes_entete) == (2, 3, 1)


def test_texte_autour_d_un_schema(document):
    paragraphes = lire(document, SorteBloc.PARAGRAPHE)
    assert "Figure 1. The power supply" in paragraphes
    assert "Text after the figure." in paragraphes


def test_paragraphes_listes_et_code(document):
    paragraphes = lire(document, SorteBloc.PARAGRAPHE)
    assert paragraphes[0].endswith("with all the limits that apply.")
    # Phrase coupée par un changement de page
    assert paragraphes[1] == "GPIO0: General purpose pin, which is used as an input."
    assert lire(document, SorteBloc.LISTE) == ["- First point\n- Second point"]
    assert lire(document, SorteBloc.CODE) == ["int main() {\n}"]


def creer_tableau(rangees, entete=0, colonnes=(0, 50)):
    return Morceau(
        SorteBloc.TABLEAU,
        [],
        1,
        rangees=rangees,
        lignes_entete=entete,
        colonnes=colonnes,
    )


def test_en_tete_repete_retire():
    avant = creer_tableau([["Pin", "Name"], ["1", "GND"]], entete=1)
    apres = creer_tableau([["Pin", "Name"], ["2", "VCC"]], entete=1)
    assert _continuer_tableau(avant, apres)
    assert avant.rangees == [["Pin", "Name"], ["1", "GND"], ["2", "VCC"]]


def test_en_tete_repete_avec_moins_de_lignes():
    avant = creer_tableau([["Offset", "Cycles"], ["", "average"], ["1", "9"]], 2)
    apres = creer_tableau([["Offset", "Cycles"], ["2", "8"]], entete=1)
    assert _continuer_tableau(avant, apres)
    assert avant.rangees[2:] == [["1", "9"], ["2", "8"]]


def test_ligne_coupee_par_la_page():
    avant = creer_tableau([["Pin", "Name"], ["1", "Ground of the"]], entete=1)
    assert _continuer_tableau(avant, creer_tableau([["", "board"], ["2", "VCC"]]))
    assert avant.rangees[1:] == [["1", "Ground of the board"], ["2", "VCC"]]


def test_deux_tableaux_differents_ne_sont_pas_recolles():
    avant = creer_tableau([["Pin", "Name"], ["1", "GND"]], entete=1)
    assert not _continuer_tableau(avant, creer_tableau([["Bits", "Type"]], entete=1))
    assert not _continuer_tableau(avant, creer_tableau([["2", "x"]], colonnes=(0, 90)))


def test_en_tete_fusionne_seul_en_bas_de_page():
    avant = creer_tableau([["Board", "Temperature"]], entete=1, colonnes=(0, 50))
    apres = creer_tableau([["1", "25", "85"]], colonnes=(0, 50, 80))
    assert _continuer_tableau(avant, apres)
    assert avant.rangees == [["Board", "Temperature", ""], ["1", "25", "85"]]


def test_en_tete_qui_continue_sur_la_page_suivante():
    avant = creer_tableau([["Board", "Temperature"]], entete=1)
    assert _continuer_tableau(avant, creer_tableau([["", "25"], ["1", "90"]]))
    assert avant.lignes_entete == 2
    assert avant.rangees == [["Board", "Temperature"], ["", "25"], ["1", "90"]]


def test_choix_numerotes_coupes_par_la_page():
    avant = creer_tableau([["4:0", "0 apb ; 1 sram"]])
    assert _continuer_tableau(avant, creer_tableau([["", "2 rom"]]))
    assert avant.rangees == [["4:0", "0 apb ; 1 sram ; 2 rom"]]


@pytest.mark.parametrize(
    ("cellule", "attendu"),
    [
        ("CPERSTN_ASSER\nT", "CPERSTN_ASSERT"),
        ("Input voltage\nlow", "Input voltage low"),
        ("RW\nRO", "RW RO"),
        ("Select:\n0 apb\n1 sram", "Select: 0 apb ; 1 sram"),
        ("From 0 to\n5 inclusive", "From 0 to 5 inclusive"),
        ("a high-\nspeed bus", "a high-speed bus"),
        (None, ""),
    ],
)
def test_cellule_sur_plusieurs_lignes(cellule, attendu):
    assert _lire_cellule(cellule) == attendu


def test_enregistrer_puis_relire(tmp_path, document):
    enregistrer_document(document, tmp_path / "exemple.json")
    assert lire_document(tmp_path / "exemple.json") == document


def test_pdf_remplace_par_une_autre_version():
    source = Source("exemple", "Exemple", "https://exemple.fr", "0" * 64, "travail")
    with pytest.raises(ValueError, match="version prévue"):
        verifier_pdf(EXEMPLE, source)


def test_pages_a_controler(document):
    documents = [replace(document, identifiant=f"d{i}") for i in range(12)]
    pages = choisir_pages(documents)
    assert len(pages) == len(set(pages)) == 20
    assert {nom for nom, _ in pages} == {d.identifiant for d in documents}
    # Le même tirage à chaque fois : le contrôle peut être refait
    assert choisir_pages(documents) == pages
