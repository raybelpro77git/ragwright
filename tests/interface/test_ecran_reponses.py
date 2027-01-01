# ruff: noqa: F401, F811
"""Les écrans Réponses et Poser une question."""

import threading
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from test_travaux import PAGE, attendre, racine, relire, vectoriser

from ragwright.agent.llm import Reponse
from ragwright.agent.modele import Appel
from ragwright.essais.corpus import FINANCE
from ragwright.interface.reponses import LIMITES, _colorier, preparer_mesures
from ragwright.interface.serveur import creer_application
from ragwright.interface.travaux import Outils
from ragwright.questions.modele import Preuve, Zone
from ragwright.reponses.passages import PassageLu, trouver_cache

QUESTION = "Quelle dose par jour pour un enfant ?"


def ouvrir(racine, tokeniseur, llm, demandes=None):
    def creer(nom):
        if demandes is not None:
            demandes.append(nom)
        return llm

    outils = Outils(
        lambda: tokeniseur,
        lambda: vectoriser,
        lambda *_: relire,
        creer_repondeur=creer,
    )
    return TestClient(
        creer_application(racine, outils), base_url="http://127.0.0.1", headers=PAGE
    )


def faux_llm(reponse, cites=(1,), trouve=True, recus=None):
    def llm(consigne, message, schema):
        if recus is not None:
            recus.append(message)
        contenu = {"passages_cites": list(cites), "reponse": reponse, "trouve": trouve}
        return Reponse(
            contenu, Appel(modele="faux", tokens_lus=1, tokens_ecrits=1, secondes=1)
        )

    return llm


def poser(client, **changements):
    demande = {"texte": QUESTION, "modele": "ministral", "limite": 1000, "essai": 1}
    return client.post("/api/groupes/rcp/question", json=demande | changements)


def test_une_question_libre_donne_sa_source_et_ses_nombres(racine, tokeniseur):
    client = ouvrir(racine, tokeniseur, faux_llm("**50 mg** par jour."))
    assert poser(client).is_success
    travail = attendre(client)
    assert (travail["etat"], travail["message"]) == ("fini", "")
    reponse = travail["reponse"]
    assert reponse["reponse"] == "50 mg par jour."
    assert (reponse["nombres"], reponse["absents"]) == (["50"], [])
    assert [p["cite"] for p in reponse["passages"]][0]
    texte = "".join(m["texte"] for m in reponse["passages"][0]["morceaux"])
    assert "50 mg" in texte
    # Sans PDF sur l'ordinateur, aucune page n'est proposée
    assert reponse["passages"][0]["pages"] == ""


def test_un_nombre_absent_de_la_source_est_signale(racine, tokeniseur):
    client = ouvrir(racine, tokeniseur, faux_llm("75 mg par jour."))
    poser(client)
    assert attendre(client)["reponse"]["absents"] == ["75"]


def test_une_source_inventee_est_signalee(racine, tokeniseur):
    client = ouvrir(racine, tokeniseur, faux_llm("50 mg.", cites=[99]))
    poser(client)
    reponse = attendre(client)["reponse"]
    assert "n'existent pas" in reponse["probleme"]
    assert not any(p["cite"] for p in reponse["passages"])


def test_rien_ne_part_vers_claude_sans_accord(racine, tokeniseur):
    demandes = []
    client = ouvrir(racine, tokeniseur, faux_llm("50 mg."), demandes)
    assert poser(client, modele="claude").status_code == 409
    assert (demandes, client.get("/api/travail").json()) == ([], None)
    assert poser(client, modele="claude", accord=True).is_success
    assert attendre(client)["etat"] == "fini"
    assert demandes == ["claude"]


def test_les_deux_llm_lisent_les_memes_passages(racine, tokeniseur, monkeypatch):
    from ragwright.interface import travaux

    recus, recherches = [], []
    chercher = travaux.chercher_passages

    def compter(*arguments):
        recherches.append(1)
        return chercher(*arguments)

    monkeypatch.setattr(travaux, "chercher_passages", compter)
    client = ouvrir(racine, tokeniseur, faux_llm("50 mg.", recus=recus))
    for modele in ("ministral", "claude"):
        poser(client, modele=modele, accord=True)
        attendre(client)
    assert recus[0] == recus[1]
    assert len(recherches) == 1
    # Un autre essai peut trouver d'autres passages : la recherche est refaite
    poser(client, texte=QUESTION + " Et un adulte ?")
    attendre(client)
    assert len(recherches) == 2


def test_ollama_ferme_est_explique(racine, tokeniseur):
    def creer(_):
        raise ValueError("Ollama ne répond pas")

    outils = Outils(lambda: tokeniseur, lambda: vectoriser, creer_repondeur=creer)
    client = TestClient(
        creer_application(racine, outils), base_url="http://127.0.0.1", headers=PAGE
    )
    poser(client)
    travail = attendre(client)
    assert (travail["etat"], travail["message"]) == ("erreur", "Ollama ne répond pas")


def test_un_seul_travail_a_la_fois(racine, tokeniseur):
    suite = threading.Event()
    repondre = faux_llm("50 mg.")

    def lent(*arguments):
        suite.wait(5)
        return repondre(*arguments)

    client = ouvrir(racine, tokeniseur, lent)
    poser(client)
    assert poser(client).status_code == 409
    suite.set()
    assert attendre(client)["etat"] == "fini"


@pytest.mark.parametrize(
    "changements", [{"texte": ""}, {"limite": 3000}, {"modele": "gpt"}]
)
def test_une_mauvaise_demande_est_refusee(racine, tokeniseur, changements):
    client = ouvrir(racine, tokeniseur, faux_llm("50 mg."))
    assert poser(client, **changements).status_code == 422


def test_un_essai_inconnu_est_refuse(racine, tokeniseur):
    client = ouvrir(racine, tokeniseur, faux_llm("50 mg."))
    assert poser(client, essai=9).status_code == 404


def test_un_groupe_sans_reponses_le_dit(racine, tokeniseur):
    client = ouvrir(racine, tokeniseur, faux_llm("50 mg."))
    assert client.get("/api/groupes/rcp/reponses").json()["lignes"] == []
    assert client.get("/api/groupes/rcp/reponses/claude/1000").status_code == 404


def test_la_preuve_est_coloriee_meme_avec_un_titre_ajoute():
    from ragwright.documents.modele import Document

    document = Document("d", "D", "# Accor\n\nReste.\n\nBFR : 167.", (), ())
    debut = document.texte.index("BFR")
    passage = PassageLu(
        document="d",
        zones=[(debut, debut + 10)],
        texte="# Accor\n\nBFR : 167.",
        preuve=True,
    )
    preuve = Preuve("d", Zone(debut, debut + 10), (Zone(0, 7),))
    morceaux = _colorier(passage, document, (preuve,))
    assert [(m.sorte, m.texte) for m in morceaux] == [
        ("contexte", "# Accor"),
        ("texte", "\n\n"),
        ("reponse", "BFR : 167."),
    ]


DEPOT = Path(__file__).parents[2]


@pytest.mark.skipif(
    not trouver_cache(DEPOT, "finance", 25).exists(),
    reason="Les passages ne sont pas sur cet ordinateur",
)
def test_les_totaux_additionnent_chaque_question():
    mesures = preparer_mesures(DEPOT, FINANCE)
    assert mesures.lignes
    for ligne in mesures.lignes:
        erreurs = ligne.fausses + ligne.prudentes + ligne.recherche
        assert ligne.limite in LIMITES
        assert ligne.justes + erreurs == mesures.questions
