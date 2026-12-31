import pytest

from ragwright.essais.corpus import CACHEES, CORPUS, PROPOSITIONS, SOURCES
from ragwright.essais.projets import Projet, charger_projets, creer_projet


@pytest.fixture(autouse=True)
def remettre():
    listes = (CACHEES, CORPUS, PROPOSITIONS, SOURCES)
    copies = [dict(liste) for liste in listes]
    yield
    for liste, copie in zip(listes, copies, strict=True):
        liste.clear()
        liste.update(copie)


def creer(nom):
    return Projet(nom=nom, langue="french", tableaux=1, textes=1)


def test_un_projet_devient_un_corpus(tmp_path):
    creer_projet(tmp_path, creer("maison"), [])
    del CORPUS["maison"]
    assert charger_projets(tmp_path) == ["maison"]
    assert CORPUS["maison"].avis_demande
    # L'agent lit les questions de travail, jamais les cachées
    assert CORPUS["maison"].questions != CACHEES["maison"]


@pytest.mark.parametrize("nom", ["finance", "Ma Maison", "../ailleurs"])
def test_un_mauvais_nom_est_refuse(tmp_path, nom):
    with pytest.raises(ValueError):
        creer_projet(tmp_path, creer(nom), [])
