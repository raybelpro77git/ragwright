"""Chaque découpage abîmé exprès doit être repéré par le bon contrôle."""

import pytest

from ragwright.controles.controler import controler
from ragwright.decoupage.decouper import decouper_document
from ragwright.decoupage.jetons import Jetons
from ragwright.decoupage.modele import Contexte, Passage, Strategie
from ragwright.questions.modele import Zone


@pytest.fixture
def lancer(document, tokeniseur):
    jetons = Jetons(document.texte, tokeniseur)

    def controler_passages(passages, taille=1000):
        resultats = controler(
            {"1": document},
            {"1": passages},
            {"1": jetons},
            lambda texte: len(tokeniseur(texte)),
            taille,
        )
        return {controle.nom: controle for controle in resultats}

    return controler_passages


@pytest.fixture
def passages(document, tokeniseur):
    jetons = Jetons(document.texte, tokeniseur)
    return decouper_document(
        document, jetons, Strategie.TITRES, 1000, Contexte.NOM_ET_TITRES
    )


def test_bon_decoupage(lancer, passages):
    controles = lancer(passages)
    assert not any(controle.rate for controle in controles.values())
    assert controles["blocs_coupes"].defauts == 0
    assert controles["sans_titre_proche"].defauts == 0
    assert controles["finit_par_un_titre"].defauts == 0


def test_passage_supprime(lancer, passages):
    controle = lancer([passages[0], passages[2]])["texte_perdu"]
    # « Adulte », puis les 36 lettres et chiffres des deux phrases
    assert controle.defauts == 6 + sum(
        c.isalnum() for c in "Donner 200 mg par jour. Ne pas dépasser 400 mg."
    )
    assert controle.rate


def test_texte_perdu_n_arrete_pas_le_repere(lancer, passages):
    assert not lancer(passages[:2], taille=None)["texte_perdu"].rate


def test_passage_trop_long(lancer, passages):
    assert lancer(passages, taille=5)["passages_trop_longs"].rate


def test_position_hors_du_document(lancer, document, passages):
    faux = Passage("1", (Zone(0, len(document.texte) + 1),))
    assert lancer([faux])["positions_fausses"].rate


def test_passages_dans_le_desordre(lancer, passages):
    assert lancer(passages[::-1])["positions_fausses"].rate


def test_contexte_qui_n_est_pas_un_bloc_entier(lancer, passages):
    faux = Passage("1", passages[0].zones, (Zone(3, 9),))
    assert lancer([faux])["positions_fausses"].rate


def test_phrase_coupee(lancer, document):
    milieu = document.texte.index("50 mg par jour")
    coupes = [
        Passage("1", (Zone(0, milieu),)),
        Passage("1", (Zone(milieu, len(document.texte)),)),
    ]
    controles = lancer(coupes)
    assert controles["blocs_coupes"].defauts == 1
    # Le second passage a perdu « Enfant »
    assert controles["sans_titre_proche"].defauts == 1


def test_titre_separe_de_son_texte(lancer, document):
    milieu = document.texte.index("Donner 200")
    coupes = [
        Passage("1", (Zone(0, milieu - 2),)),
        Passage("1", (Zone(milieu, len(document.texte)),)),
    ]
    assert lancer(coupes)["finit_par_un_titre"].defauts == 1
