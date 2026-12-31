"""L'écran Questions dit la même chose que la mesure, sur un petit document inventé."""

import json
import shutil

import pytest
from fastapi.testclient import TestClient

from ragwright.decoupage.modele import Contexte, Strategie
from ragwright.documents.fichiers import enregistrer_document
from ragwright.documents.modele import Bloc, Document, SorteBloc, Titre
from ragwright.essais.atelier import _lire_versions, ouvrir_atelier
from ragwright.essais.corpus import CACHEES, CORPUS, PROPOSITIONS, SOURCES
from ragwright.essais.fichiers import enregistrer_essai
from ragwright.essais.modele import (
    Configuration,
    Fiche,
    FicheQuestion,
    PassageNote,
    Resultats,
)
from ragwright.essais.projets import Projet, creer_projet
from ragwright.interface.serveur import creer_application
from ragwright.mesure.mesurer import Etat

TEXTE = """# Vol

Couvert dans ces cas :

- effraction :
- escalade.

# Délai

Déclarer sous deux jours."""
SOURCE = {"identifiant": "contrat", "nom": "Contrat", "url": "", "empreinte": ""}


def zone(texte):
    debut = TEXTE.index(texte)
    return [debut, debut + len(texte)]


def passage(place, debut, fin, tokens=600):
    zones = [(TEXTE.index(debut), TEXTE.index(fin) + len(fin))]
    return PassageNote(
        place=place, score=1, tokens=tokens, document="contrat", zones=zones,
        contextes=[], rangs={"harrier": place},
    )  # fmt: skip


@pytest.fixture
def racine(tmp_path):
    listes = (CACHEES, CORPUS, PROPOSITIONS, SOURCES)
    copies = [dict(liste) for liste in listes]
    projet = Projet(nom="maison", langue="french", tableaux=1, textes=1)
    creer_projet(tmp_path, projet, [])
    dossier = tmp_path / "projets/maison"
    (dossier / "sources.json").write_text(json.dumps([{**SOURCE, "lot": "travail"}]))
    titres = [Titre("Vol", 1, 0, zone("# Délai")[0])]
    blocs = (Bloc(SorteBloc.PARAGRAPHE, 0, len(TEXTE), 1, 1),)
    document = Document("contrat", "Contrat", TEXTE, blocs, tuple(titres))
    enregistrer_document(document, tmp_path / "data/documents/extraits/contrat.json")
    question = {
        "id": "q1", "type": "texte", "difficulte": None, "question": "Quels vols ?",
        "attendu": "Effraction et escalade", "avis": "acceptée",
        "preuves": [
            {
                "document": "contrat", "empreinte": document.empreinte,
                "reponse": zone("- effraction :"),
                "contextes": [zone("# Vol"), zone("- escalade.")],
            }
        ],
    }  # fmt: skip
    (dossier / "questions.jsonl").write_text(json.dumps(question), encoding="utf-8")
    page = tmp_path / "interface/dist"
    page.mkdir(parents=True)
    (page / "index.html").write_text("ragwright")

    atelier = ouvrir_atelier(tmp_path, lambda _: [], None, CORPUS["maison"])
    lus = [
        passage(1, "- effraction :", "- escalade."),
        passage(2, "# Vol", "ces cas :"),
    ]
    ligne = FicheQuestion(
        question="q1", etat=Etat.TITRE_PERDU, place=None, tokens=None,
        tokens_sans_titres=600, lus=lus, meilleur=lus[0],
    )  # fmt: skip
    fiche = Fiche(
        numero=1, date="2026-12-31T12:00:00", precedent=None, changement="",
        raison="Test", versions=_lire_versions(atelier), passages=2, controles=[],
        configuration=Configuration(
            strategie=Strategie.TITRES, taille=512, contexte=Contexte.NOM
        ),
        arret=None, durees={},
        resultats=Resultats(
            questions=1, plafond=0, trouvees={500: 0, 1000: 0, 2000: 0},
            trouvees_sans_titres={500: 0, 1000: 1, 2000: 1}, etats={"titre_perdu": 1},
        ),
    )  # fmt: skip
    enregistrer_essai(fiche, [ligne], tmp_path / "projets/maison/essais")
    yield tmp_path
    for liste, copie in zip(listes, copies, strict=True):
        liste.clear()
        liste.update(copie)


@pytest.fixture
def client(racine):
    return TestClient(creer_application(racine), base_url="http://127.0.0.1")


ESSAI = "/api/groupes/maison/essais/1/questions"


def test_le_titre_manquant_est_montre_avec_l_endroit_ou_il_est_lu(client):
    detail = client.get(f"{ESSAI}/q1").json()
    (preuve,) = detail["preuves"]
    # La deuxième ligne de la liste fait partie de la réponse
    assert preuve["reponse"] == "- effraction :\n- escalade."
    assert preuve["elements"] == [{"texte": "Vol", "present": False, "lu_dans": [2]}]


def test_la_reponse_est_coloriee_et_la_limite_respectee(client):
    premier, second = client.get(f"{ESSAI}/q1").json()["lus"]
    sortes = [(m["texte"], m["sorte"]) for m in premier["morceaux"]]
    assert sortes[0] == ("Contrat\n\n", "texte")
    jaunes = [texte for texte, sorte in sortes if sorte == "reponse"]
    assert jaunes == ["- effraction", "- escalade."]
    assert (premier["reponse"], second["reponse"]) == (True, False)
    # Le nom du passage vient de son texte, jamais du titre qu'il a perdu
    assert premier["titre"] == "effraction :"
    assert (premier["gardes"], second["gardes"]) == (600, 400)


def test_la_liste_donne_l_etat(client):
    attendu = [{"id": "q1", "texte": "Quels vols ?", "etat": "titre_perdu"}]
    assert client.get(ESSAI).json() == attendu


@pytest.mark.parametrize("adresse", [f"{ESSAI}/q9", ESSAI.replace("/1/", "/7/")])
def test_ce_qui_n_existe_pas_est_refuse(client, adresse):
    assert client.get(adresse).status_code == 404


def test_un_pdf_absent_est_explique(client):
    assert client.get(f"{ESSAI}/q1").json()["pdf"] is False
    pages = client.get("/api/groupes/maison/questions/q1/preuves/0/pages")
    assert pages.status_code == 409
    assert "pas sur cet ordinateur" in pages.json()["detail"]


def test_des_documents_absents_sont_expliques(client, racine):
    shutil.rmtree(racine / "data/documents")
    reponse = client.get(ESSAI)
    assert reponse.status_code == 409
