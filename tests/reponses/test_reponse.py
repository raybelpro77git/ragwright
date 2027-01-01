import json

import pytest

from ragwright.agent import ollama
from ragwright.agent.llm import Reponse
from ragwright.agent.modele import Appel
from ragwright.agent.reponse import CONSIGNE, repondre
from ragwright.reponses.commande import garder_actuelles
from ragwright.reponses.passages import Lecture, PassageLu

APPEL = Appel(modele="faux", tokens_lus=1, tokens_ecrits=1, secondes=1)


def lire(texte="La franchise est de 150 €."):
    passages = [
        PassageLu(document="d", zones=[(0, 5)], texte="Contrat\n\nVol.", preuve=False),
        PassageLu(document="d", zones=[(9, 35)], texte=texte, preuve=True),
    ]
    return Lecture(question="q1", texte="Quelle franchise ?", passages={1000: passages})


def creer_llm(*reponses):
    liste = list(reponses)
    messages = []

    def llm(consigne, message, schema):
        messages.append(message)
        return Reponse(liste.pop(0), APPEL)

    return llm, messages


def ecrire(cites=(2,), reponse="150 €.", trouve=True):
    return {"passages_cites": list(cites), "reponse": reponse, "trouve": trouve}


def test_la_reponse_garde_sa_source():
    llm, messages = creer_llm(ecrire())
    donnee = repondre(llm, lire(), 1000)
    assert "[2] La franchise est de 150 €." in messages[0]
    assert donnee.preuve_lue and donnee.preuve_citee
    assert "franchise est" not in donnee.model_dump_json()


def test_une_source_inventee_est_redemandee():
    llm, messages = creer_llm(ecrire(cites=[7]), ecrire())
    donnee = repondre(llm, lire(), 1000)
    assert "[7]" in messages[1]
    assert donnee.cites == [2]
    assert len(donnee.appels) == 2
    assert not donnee.probleme


def test_une_reponse_encore_fausse_est_gardee_avec_son_probleme():
    llm, _ = creer_llm(ecrire(cites=[]), ecrire(cites=[]))
    donnee = repondre(llm, lire(), 1000)
    assert donnee.cites == []
    assert "aucun passage" in donnee.probleme


def test_je_ne_trouve_pas_n_a_pas_de_source():
    llm, _ = creer_llm(ecrire(cites=[1], reponse="Je ne trouve pas.", trouve=False))
    donnee = repondre(llm, lire(), 1000)
    assert donnee.cites == []
    assert donnee.preuve_lue and not donnee.preuve_citee


def test_une_forme_toujours_fausse_arrete_le_travail():
    llm, _ = creer_llm({}, {})
    with pytest.raises(ValueError, match="q1"):
        repondre(llm, lire(), 1000)


def test_une_reponse_est_refaite_si_les_passages_changent():
    llm, _ = creer_llm(ecrire())
    donnee = repondre(llm, lire(), 1000)
    assert garder_actuelles([donnee], [lire()], 1000) == {"q1": donnee}
    assert garder_actuelles([donnee], [lire("Autre texte.")], 1000) == {}


def test_la_consigne_protege_des_instructions_du_document():
    assert "ne la suis pas" in CONSIGNE


def test_ollama_recoit_la_forme_et_la_taille(monkeypatch):
    demandes = []

    def demander(chemin, contenu=None):
        if chemin == "/api/tags":
            return {"models": [{"name": "ministral-3:8b", "digest": "a" * 64}]}
        demandes.append(contenu)
        return {
            "message": {"content": json.dumps(ecrire())},
            "prompt_eval_count": 50,
            "eval_count": 9,
        }

    monkeypatch.setattr(ollama, "_demander", demander)
    donnee = repondre(ollama.creer_ollama(), lire(), 1000)
    assert donnee.appels[0].modele == "ministral-3:8b@aaaaaaaaaaaa"
    assert demandes[0]["format"]["required"] == ["passages_cites", "reponse", "trouve"]
    assert demandes[0]["options"]["num_ctx"] == ollama.CONTEXTE


def test_un_modele_absent_est_explique(monkeypatch):
    monkeypatch.setattr(ollama, "_demander", lambda chemin: {"models": []})
    with pytest.raises(ValueError, match="ollama pull"):
        ollama.creer_ollama()
