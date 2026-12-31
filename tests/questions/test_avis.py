import json
import threading
import urllib.error
import urllib.request
from datetime import UTC, datetime, timedelta

import pytest

from ragwright.questions.avis import (
    Avis,
    Correction,
    appliquer_avis,
    compter_secondes,
    corriger,
    creer_serveur,
    est_intacte,
    lire_avis,
    lire_corrections,
)

FICHE = {
    "id": "q001",
    "question": "Quel plafond ?",
    "attendu": "1 600 €",
    "preuves": [
        {"document": "d", "reponse": [0, 5], "contextes": [[6, 8], [9, 12]]},
        {"document": "d", "reponse": [20, 25], "contextes": []},
    ],
}


def creer_avis(**changements):
    base = {
        "id": "q001",
        "avis": "acceptée",
        "question": "Quel plafond ?",
        "attendu": "1 600 €",
        "date": datetime.now(UTC),
    }
    return Avis(**(base | changements))


def test_les_changements_de_la_personne_sont_appliques():
    avis = creer_avis(
        question="Quel est le plafond ?",
        preuves_retirees=[1],
        contextes_retires={0: [0]},
    )
    fiche = appliquer_avis(FICHE, avis)
    assert fiche["question"] == "Quel est le plafond ?"
    assert [p["contextes"] for p in fiche["preuves"]] == [[[9, 12]]]
    assert not est_intacte(FICHE, avis)


def test_retirer_une_preuve_ajoutee_n_est_pas_une_correction():
    assert est_intacte(FICHE, creer_avis(preuves_retirees=[1]))
    assert not est_intacte(FICHE, creer_avis(preuves_retirees=[0]))
    with pytest.raises(ValueError, match="aucune preuve"):
        appliquer_avis(FICHE, creer_avis(preuves_retirees=[0, 1]))


def test_une_longue_pause_ne_compte_pas(tmp_path):
    debut = datetime(2026, 12, 31, 9, tzinfo=UTC)
    dates = [debut + timedelta(seconds=s) for s in (0, 30, 4000, 4020)]
    chemin = tmp_path / "avis.jsonl"
    lignes = [creer_avis(date=date).model_dump_json() for date in dates]
    chemin.write_text("\n".join(lignes), encoding="utf-8")
    assert compter_secondes(chemin) == 50


@pytest.fixture
def site(tmp_path):
    chemin = tmp_path / "avis.jsonl"
    serveur = creer_serveur([{"id": "q001"}], lambda nom: {"id": nom}, chemin, 0)
    threading.Thread(target=serveur.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{serveur.server_port}", chemin
    serveur.shutdown()
    serveur.server_close()


def envoyer(adresse, corps, **entetes):
    demande = urllib.request.Request(
        f"{adresse}/avis",
        data=json.dumps(corps).encode(),
        headers={"Content-Type": "application/json"} | entetes,
    )
    try:
        return urllib.request.urlopen(demande).status
    except urllib.error.HTTPError as erreur:
        return erreur.code


def test_un_avis_est_enregistre_tout_de_suite(site):
    adresse, chemin = site
    corps = {"id": "q001", "avis": "refusée", "question": "?", "attendu": "r"}
    assert envoyer(adresse, corps) == 200
    assert lire_avis(chemin)["q001"].avis == "refusée"
    assert envoyer(adresse, corps | {"id": "q999"}) == 404
    assert envoyer(adresse, corps | {"avis": "peut-être"}) == 400


def test_un_autre_site_ne_peut_pas_repondre(site):
    adresse, chemin = site
    corps = {"id": "q001", "avis": "acceptée", "question": "?", "attendu": "r"}
    assert envoyer(adresse, corps, Origin="http://autre.example") == 403
    assert envoyer(adresse, corps, Host="autre.example") == 403
    assert not chemin.exists()


def test_une_correction_garde_le_premier_avis():
    avis = creer_avis(avis="à corriger", remarque="doute")
    correction = Correction(
        id="q001",
        question="Mieux posée ?",
        preuves_retirees=[1],
        contextes_ajoutes={0: [(13, 15)]},
        raison="L'autre endroit ne répond pas.",
    )
    fiche, corrige = corriger(FICHE, avis, correction)
    [preuve] = appliquer_avis(fiche, corrige)["preuves"]
    assert preuve["contextes"] == [[6, 8], [9, 12], [13, 15]]
    assert corrige.question == "Mieux posée ?"
    assert avis.avis == "à corriger"
    assert len(FICHE["preuves"][0]["contextes"]) == 2


def test_une_correction_peut_refuser_une_question(tmp_path):
    chemin = tmp_path / "corrections.jsonl"
    assert lire_corrections(chemin) == {}
    correction = Correction(id="q001", refusee=True, raison="Réponse fausse.")
    chemin.write_text(correction.model_dump_json() + "\n", encoding="utf-8")
    lues = lire_corrections(chemin)
    assert corriger(FICHE, creer_avis(), lues["q001"])[1].avis == "refusée"
