"""Un essai lancé depuis la page est le même que dans le terminal."""

import json
import shutil
import threading
import time

import numpy as np
import pytest
from fastapi.testclient import TestClient

from ragwright.decoupage.modele import Contexte, Strategie
from ragwright.documents.rcp import lire_rcp
from ragwright.essais.atelier import lancer_essai, ouvrir_atelier
from ragwright.essais.corpus import (
    DOSSIER_ESSAIS,
    FICHIER_DOCUMENTS,
    FICHIER_QUESTIONS,
    RCP,
)
from ragwright.essais.fichiers import (
    enregistrer_objectif,
    lire_fiches,
    lire_questions,
)
from ragwright.essais.modele import Configuration, Objectif
from ragwright.interface.serveur import creer_application
from ragwright.interface.travaux import Outils
from ragwright.questions.fichiers import enregistrer_questions
from ragwright.questions.modele import Preuve, Question, Zone

DEPART = Configuration(strategie=Strategie.TITRES, taille=256, contexte=Contexte.NOM)
ESSAIS = "/api/groupes/rcp/essais"
PAGE = {"Origin": "http://127.0.0.1"}


def vectoriser(textes, consigne):
    """Faux modèle : deux textes se ressemblent s'ils ont des mots en commun."""
    vecteurs = np.full((len(textes), 64), 0.01, dtype=np.float32)
    for ligne, texte in zip(vecteurs, textes, strict=True):
        for mot in texte.lower().split():
            ligne[sum(map(ord, mot)) % 64] += 1
    return vecteurs / np.linalg.norm(vecteurs, axis=1, keepdims=True)


def relire(couples):
    return [-float(len(passage)) for _, passage in couples]


@pytest.fixture
def racine(tmp_path, tokeniseur):
    """Projet avec une notice, une question, un objectif et un premier essai."""
    commun = {"code_cis": "1", "molecule": "M", "denomination": "MARQUE"}
    texte = "### Enfant\n\nDonner 50 mg par jour.\n\n### Adulte\n\nDonner 200 mg."
    section = {**commun, "numero": "4.2", "titre": "Posologie", "texte": texte}
    chemin = tmp_path / FICHIER_DOCUMENTS
    chemin.parent.mkdir(parents=True)
    chemin.write_text(json.dumps(section), encoding="utf-8")
    (document,) = lire_rcp(chemin)
    debut = document.texte.index("Donner 50 mg")
    preuve = Preuve("1", Zone(debut, debut + 22))
    question = Question("q1", "posologie", None, "Enfant : donner 50 mg", (preuve,))
    enregistrer_questions([question], {"1": document}, tmp_path / FICHIER_QUESTIONS)
    page = tmp_path / "interface/dist"
    page.mkdir(parents=True)
    (page / "index.html").write_text("ragwright")
    lancer_essai(
        ouvrir_atelier(tmp_path, tokeniseur, vectoriser, RCP), DEPART, "Départ", None
    )
    objectif = Objectif(
        trouvees=1, essais=5, raison="t", date="2026-12-31T12:00:00", essais_connus=[1]
    )
    enregistrer_objectif(objectif, tmp_path / DOSSIER_ESSAIS)
    return tmp_path


def ouvrir(racine, tokeniseur, relecteur=relire):
    outils = Outils(lambda: tokeniseur, lambda: vectoriser, lambda *_: relecteur)
    return TestClient(
        creer_application(racine, outils), base_url="http://127.0.0.1", headers=PAGE
    )


@pytest.fixture
def client(racine, tokeniseur):
    return ouvrir(racine, tokeniseur)


def demander(**changements):
    reglages = DEPART.model_dump(mode="json", exclude={"consigne"}) | changements
    return {"depart": 1, "reglages": reglages, "raison": "Pour voir"}


def attendre(client):
    for _ in range(500):
        travail = client.get("/api/travail").json()
        if travail["etat"] != "en_cours":
            return travail
        time.sleep(0.01)
    raise AssertionError("L'essai ne finit pas")


def test_meme_resultat_que_dans_le_terminal(racine, client, tokeniseur, tmp_path):
    voulue = Configuration(**DEPART.model_dump() | {"reranker": "bge", "taille": 128})
    copie = tmp_path / "terminal"
    for nom in ("data", "essais"):
        shutil.copytree(racine / nom, copie / nom)
    assert client.post(ESSAIS, json=demander(reranker="bge", taille=128)).is_success
    travail = attendre(client)
    assert (travail["etat"], travail["essai"]) == ("fini", 2)

    from dataclasses import replace

    atelier = ouvrir_atelier(copie, tokeniseur, vectoriser, RCP)
    fiche = lancer_essai(
        replace(atelier, charger=lambda *_: relire), voulue, "Pour voir", 1
    )
    page = lire_fiches(racine / DOSSIER_ESSAIS)[-1]
    sauf = {"date", "durees"}
    assert page.model_dump(exclude=sauf) == fiche.model_dump(exclude=sauf)
    assert lire_questions(racine / DOSSIER_ESSAIS, 2) == lire_questions(
        copie / DOSSIER_ESSAIS, 2
    )


def test_le_bilan_compare_avec_le_depart(client):
    client.post(ESSAIS, json=demander(taille=512))
    bilan = attendre(client)["bilan"]
    assert (bilan["avant"], bilan["trouvees"]) == (1, 1)
    assert (bilan["gagnees"], bilan["perdues"], bilan["nette"]) == ([], [], False)


def test_un_essai_deja_fait_n_est_pas_refait(racine, client):
    client.post(ESSAIS, json=demander())
    travail = attendre(client)
    assert travail["etat"] == "erreur"
    assert "essai 1" in travail["message"]
    assert len(lire_fiches(racine / DOSSIER_ESSAIS)) == 1


def test_un_seul_essai_a_la_fois_puis_arret_sans_rien_ecrire(racine, tokeniseur):
    commence, continuer = threading.Event(), threading.Event()

    def relire_lentement(couples):
        commence.set()
        continuer.wait(5)
        return relire(couples)

    client = ouvrir(racine, tokeniseur, relire_lentement)
    client.post(ESSAIS, json=demander(reranker="bge"))
    assert commence.wait(5)
    travail = client.get("/api/travail").json()
    assert (travail["etape"], travail["fait"], travail["total"]) == ("relecture", 0, 1)
    refus = client.post(ESSAIS, json=demander(taille=512))
    assert refus.status_code == 409
    assert "déjà en cours" in refus.json()["detail"]
    client.post("/api/travail/arret", json={})
    continuer.set()
    assert attendre(client)["etat"] == "arrete"
    assert len(lire_fiches(racine / DOSSIER_ESSAIS)) == 1
    # Un nouvel essai peut partir après l'arrêt
    client.post(ESSAIS, json=demander(taille=512))
    assert attendre(client)["etat"] == "fini"


def test_une_panne_est_montree(racine, tokeniseur):
    def tomber_en_panne(_):
        raise RuntimeError("mémoire pleine")

    client = ouvrir(racine, tokeniseur, tomber_en_panne)
    client.post(ESSAIS, json=demander(reranker="bge"))
    travail = attendre(client)
    assert (travail["etat"], travail["message"]) == ("erreur", "mémoire pleine")


@pytest.mark.parametrize(
    "changements",
    [
        {"racines": True},
        {"combine": True},
        {"taille": 300},
        {"strategie": "repere"},
        {"inconnu": 1},
    ],
)
def test_des_reglages_impossibles_sont_refuses(client, changements):
    reponse = client.post(ESSAIS, json=demander(**changements))
    assert reponse.status_code in (409, 422)
    assert "pydantic" not in reponse.text
    assert client.get("/api/travail").json() is None


def test_une_raison_est_demandee(client):
    assert client.post(ESSAIS, json=demander() | {"raison": ""}).status_code == 422


@pytest.mark.parametrize(
    "entetes",
    [
        {"Origin": "https://ailleurs.example"},
        {"Origin": "null"},
        {"Content-Type": "text/plain"},
    ],
)
def test_un_autre_site_ne_peut_rien_lancer(client, entetes):
    corps = json.dumps(demander(taille=512))
    base = {"Content-Type": "application/json"}
    reponse = client.post(ESSAIS, content=corps, headers=base | entetes)
    assert reponse.status_code == 403
    assert client.get("/api/travail").json() is None
