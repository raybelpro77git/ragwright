import numpy as np
import pytest

from ragwright.mesure.embeddings import vectoriser_avec_cache
from ragwright.mesure.recherche import classer_passages
from ragwright.mesure.tirages import (
    calculer_intervalle,
    calculer_parts_premier,
    comparer_deux,
)


def test_classement_du_plus_proche_au_plus_loin():
    passages = np.array([[0.0, 1.0], [1.0, 0.0], [0.6, 0.8]], dtype=np.float32)
    questions = np.array([[1.0, 0.0]], dtype=np.float32)
    (classement,) = classer_passages(passages, questions)
    assert [numero for numero, _ in classement] == [1, 2, 0]
    assert classement[1][1] == pytest.approx(0.6)


def test_cache_calcule_une_seule_fois(tmp_path):
    appels = []

    def vectoriser(textes, consigne):
        appels.append(consigne)
        return np.ones((len(textes), 2), dtype=np.float32)

    for consigne in (None, None, "question"):
        vecteurs = vectoriser_avec_cache(["a", "b"], consigne, vectoriser, tmp_path)
        assert vecteurs.shape == (2, 2)
    # Même texte et même consigne : relu ; autre consigne : recalculé
    assert appels == [None, "question"]


def test_toujours_premier():
    reussites = np.array([[1, 0]] * 20)
    assert calculer_parts_premier(reussites).tolist() == [1.0, 0.0]


def test_egalite_partagee():
    reussites = np.array([[1, 1], [0, 0]] * 10)
    assert calculer_parts_premier(reussites).tolist() == [0.5, 0.5]


def test_petite_avance_ne_suffit_pas():
    # 11 contre 10 sur 20, sur des questions différentes : rien n'est sûr
    reussites = np.array([[1, 0]] * 10 + [[0, 1]] * 9 + [[1, 1]])
    assert calculer_parts_premier(reussites)[0] < 0.9


def test_intervalle():
    bas, haut = calculer_intervalle(np.array([1] * 90 + [0] * 10))
    assert 82 <= bas < 90 < haut <= 97


def test_comparer_deux_essais():
    avant = np.array([1] * 10 + [0] * 30)
    apres = np.array([0] * 2 + [1] * 8 + [1] * 20 + [0] * 10)
    resultat = comparer_deux(avant, apres)
    assert (resultat.gagnees, resultat.perdues) == (20, 2)
    assert resultat.bas < 18 < resultat.haut
    assert resultat.nette


def test_petit_ecart_pas_net():
    resultat = comparer_deux(np.array([1, 0, 0, 1] * 5), np.array([1, 0, 1, 0] * 5))
    assert not resultat.nette
