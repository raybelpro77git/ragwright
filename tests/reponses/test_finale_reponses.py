"""La mesure finale ne se fait qu'une fois, et ne montre que des totaux."""

import argparse
import json
from dataclasses import replace

import numpy as np
import pytest

from ragwright.agent.llm import Reponse
from ragwright.agent.modele import Appel
from ragwright.decoupage.modele import Contexte, Strategie
from ragwright.documents.rcp import lire_rcp
from ragwright.essais.atelier import lancer_essai, ouvrir_atelier
from ragwright.essais.corpus import CACHEES, CORPUS, FICHIER_DOCUMENTS, RCP
from ragwright.essais.modele import Configuration
from ragwright.questions.fichiers import enregistrer_questions
from ragwright.questions.modele import Preuve, Question, Zone
from ragwright.reponses import commande
from ragwright.reponses.finale import (
    MESURES,
    BilanFinal,
    Totaux,
    lire_bilan,
    lister_groupes,
    resumer_final,
    trouver_dossier_final,
)

APPEL = Appel(modele="faux", tokens_lus=1, tokens_ecrits=1, secondes=1)
SECRET = "SECRET"
REGLAGE = Configuration(strategie=Strategie.TITRES, taille=256, contexte=Contexte.NOM)


def vectoriser(textes, consigne):
    vecteurs = np.full((len(textes), 64), 0.01, dtype=np.float32)
    for ligne, texte in zip(vecteurs, textes, strict=True):
        for mot in texte.lower().split():
            ligne[sum(map(ord, mot)) % 64] += 1
    return vecteurs / np.linalg.norm(vecteurs, axis=1, keepdims=True)


@pytest.fixture
def racine(tmp_path, tokeniseur, monkeypatch):
    """Projet avec une question de travail, une question cachée et un essai."""
    commun = {"code_cis": "1", "molecule": "M", "denomination": "MARQUE"}
    texte = "### Enfant\n\nDonner 50 mg par jour.\n\n### Adulte\n\nDonner 200 mg."
    section = {**commun, "numero": "4.2", "titre": "Posologie", "texte": texte}
    chemin = tmp_path / FICHIER_DOCUMENTS
    chemin.parent.mkdir(parents=True)
    chemin.write_text(json.dumps(section), encoding="utf-8")
    (document,) = lire_rcp(chemin)
    monkeypatch.setitem(CACHEES, "rcp", RCP.questions.with_name("cachees.jsonl"))
    for fichier, nom, debut in (
        (RCP.questions, "q1", "Donner 50 mg"),
        (CACHEES["rcp"], "q2", "Donner 200 mg"),
    ):
        place = document.texte.index(debut)
        preuve = Preuve("1", Zone(place, place + len(debut)))
        demande = f"{SECRET if nom == 'q2' else ''} {debut}"
        question = Question(nom, "posologie", None, demande, (preuve,))
        enregistrer_questions([question], {"1": document}, tmp_path / fichier)
        fiche = json.loads((tmp_path / fichier).read_text(encoding="utf-8"))
        (tmp_path / fichier).write_text(
            json.dumps(fiche | {"attendu": debut}), encoding="utf-8"
        )
    atelier = ouvrir_atelier(tmp_path, tokeniseur, vectoriser, RCP)
    lancer_essai(atelier, REGLAGE, "Départ", None)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(commande, "creer_tokeniseur", lambda: tokeniseur)
    monkeypatch.setattr(commande, "creer_vectoriseur", lambda: vectoriser)
    monkeypatch.setattr("builtins.input", lambda _: "oui")
    return tmp_path


class Faux:
    """LLM qui répond juste, et juge qui accepte tout."""

    def __init__(self, panne=None):
        self.reponses = self.notes = 0
        self.panne = panne

    def repondre(self, consigne, message, schema):
        self.reponses += 1
        if self.reponses == self.panne:
            raise ValueError("Ollama ne répond pas")
        contenu = {"passages_cites": [1], "reponse": f"{SECRET} 50", "trouve": True}
        return Reponse(contenu, APPEL)

    def juger(self, consigne, message, schema):
        self.notes += 1
        contenu = {"analyse": SECRET, "verdict": "juste", "appuyee": "oui"}
        return Reponse(contenu, APPEL)


def brancher(monkeypatch, faux):
    for nom, repondeur in commande.REPONDEURS.items():
        neuf = replace(repondeur, creer=lambda: faux.repondre, ensemble=1)
        monkeypatch.setitem(commande.REPONDEURS, nom, neuf)
    monkeypatch.setattr(commande, "creer_llm", lambda: faux.juger)


def lancer():
    commande.commande_finale_reponses(argparse.Namespace(corpus="rcp", essai=1))


def test_seuls_les_totaux_sont_montres(racine, monkeypatch, capsys):
    faux = Faux()
    brancher(monkeypatch, faux)
    lancer()
    sortie = capsys.readouterr()
    bilan = trouver_dossier_final(racine, RCP) / "bilan.json"
    for texte in (sortie.out, sortie.err, bilan.read_text(encoding="utf-8")):
        assert SECRET not in texte
        assert "q2" not in texte
    assert "Réponses justes : 2 sur 2" in sortie.out
    ligne = resumer_final(racine, RCP)[0]
    assert (ligne.travail, ligne.cachees, ligne.questions) == (1, 1, 2)
    assert faux.reponses == len(MESURES) * 2


def test_une_mesure_finie_n_est_jamais_refaite(racine, monkeypatch):
    faux = Faux()
    brancher(monkeypatch, faux)
    lancer()
    premier, faites = lire_bilan(racine, RCP), faux.reponses
    lancer()
    assert (lire_bilan(racine, RCP), faux.reponses) == (premier, faites)


def test_une_mesure_arretee_reprend(racine, monkeypatch):
    brancher(monkeypatch, Faux(panne=4))
    with pytest.raises(ValueError, match="Ollama"):
        lancer()
    assert lire_bilan(racine, RCP) is None
    suite = Faux()
    brancher(monkeypatch, suite)
    lancer()
    assert suite.reponses == len(MESURES) * 2 - 3


def test_une_reponse_illisible_ne_montre_pas_la_question(racine, monkeypatch):
    faux = Faux()
    monkeypatch.setattr(
        faux, "repondre", lambda *_: Reponse({"reponse": SECRET}, APPEL)
    )
    brancher(monkeypatch, faux)
    with pytest.raises(ValueError, match="illisible") as erreur:
        lancer()
    assert SECRET not in str(erreur.value)
    assert erreur.value.__context__ is None


def test_rien_ne_part_sans_accord(racine, monkeypatch):
    faux = Faux()
    brancher(monkeypatch, faux)
    monkeypatch.setattr("builtins.input", lambda _: "non")
    lancer()
    assert faux.reponses == faux.notes == 0


def test_des_documents_qui_ont_regle_les_reponses_sont_refuses():
    with pytest.raises(ValueError, match="régler"):
        lister_groupes(CORPUS["finance"])


@pytest.mark.parametrize(
    ("ministral", "claude", "atteint"), [(3, 2, True), (2, 3, True), (3, 3, False)]
)
def test_l_objectif_est_celui_du_plan(ministral, claude, atteint):
    vide = dict.fromkeys(Totaux.model_fields, 0)
    totaux = [
        Totaux(**vide | {"groupe": "travail", "modele": m, "limite": n, "fausses": e})
        for m, n, e in (
            ("ministral", 1000, ministral),
            ("claude", 1000, claude),
            # Avec 4 000 tokens, le résultat ne compte pas pour l'objectif
            ("claude", 4000, 0),
        )
    ]
    bilan = BilanFinal(corpus="c", essai=1, date="d", totaux=totaux)
    assert bilan.atteint is atteint
