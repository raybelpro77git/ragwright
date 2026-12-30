import math

import pytest

from ragwright.mesure.mots import classer_par_mots, fusionner
from ragwright.mesure.rerankers import reclasser


def lister(classement):
    return [numero for numero, _ in classement]


def test_mot_rare_en_premier():
    textes = ["La broche GPIO26 mesure", "La broche GPIO25 commande", "Le port USB"]
    (classement,) = classer_par_mots(textes, ["la broche GPIO25 ?"], "french", False)
    # Le troisième passage n'a aucun mot en commun : « la » est trop courant
    assert lister(classement) == [1, 0]


def test_note_calculee_a_la_main():
    textes = ["port usb", "port hdmi"]
    (classement,) = classer_par_mots(textes, ["usb"], "english", False)
    # Un passage sur deux contient le mot, et tous ont la longueur moyenne
    idf = math.log(1 + (2 - 1 + 0.5) / (1 + 0.5))
    assert classement == [(0, pytest.approx(idf * 1 / (1 + 1.5), rel=1e-5))]


def test_racines():
    textes = ["Il faut alimenter la carte", "Le port USB"]
    questions = ["comment la carte s'alimente"]
    assert len(classer_par_mots(textes, ["alimente"], "french", False)[0]) == 0
    assert lister(classer_par_mots(textes, ["alimente"], "french", True)[0]) == [0]
    assert lister(classer_par_mots(textes, questions, "french", True)[0]) == [0]


def test_nombre_a_virgule_entier():
    textes = ["courant 0,8 mA", "courant 0,5 mA, 8 broches"]
    assert lister(classer_par_mots(textes, ["0,8"], "french", False)[0]) == [0]


def test_question_sans_mot_connu():
    assert classer_par_mots(["port usb"], ["bluetooth"], "english", False) == [[]]


def test_fusion_par_les_rangs():
    fusion = fusionner([(7, 0.9), (3, 0.8)], [(3, 12.0), (5, 4.0)])
    assert lister(fusion) == [3, 7, 5]
    assert fusion[0][1] == pytest.approx(1 / 62 + 1 / 61)


def test_reranker_limite_aux_premiers(monkeypatch):
    monkeypatch.setattr("ragwright.mesure.rerankers.PASSAGES_RELUS", 3)
    vus = []

    def relire(couples):
        vus.extend(couples)
        return [1.0, 5.0, 1.0]

    classement = [(2, 0.9), (0, 0.8), (3, 0.7), (1, 0.6)]
    resultat = reclasser("q", classement, ["a", "b", "c", "d"], relire)
    assert vus == [("q", "c"), ("q", "a"), ("q", "d")]
    # À note égale, l'ordre de la recherche décide ; le reste garde sa place
    assert resultat == [(0, 5.0), (2, 1.0), (3, 1.0), (1, 0.6)]
