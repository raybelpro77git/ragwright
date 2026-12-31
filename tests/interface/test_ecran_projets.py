"""Un PDF déposé dans la page va jusqu'au premier essai, sans le terminal."""

import json
import re
import threading
from dataclasses import replace
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from test_travaux import attendre, relire, vectoriser

from ragwright.agent.llm import MODELE_LLM, NOM_LLM, Reponse
from ragwright.agent.modele import Appel
from ragwright.documents.modele import Bloc, SorteBloc
from ragwright.documents.pdf import lire_pdf
from ragwright.essais.corpus import CACHEES, CORPUS, PROPOSITIONS, SOURCES
from ragwright.essais.fichiers import lire_objectif
from ragwright.interface.serveur import creer_application
from ragwright.interface.travaux import Outils
from ragwright.preparation import choisir_nom

PDF = (Path(__file__).parent.parent / "documents/exemple.pdf").read_bytes()
CHOIX = {"titre": "Mon Éxemple", "langue": "english", "tableaux": 0, "textes": 2}
NOM = "mon-exemple"
API = f"/api/projets/{NOM}"
ENTETES = {"Origin": "http://127.0.0.1", "Content-Type": "application/json"}
APPEL = Appel(modele="faux", tokens_lus=1, tokens_ecrits=1, secondes=1)


@pytest.fixture(autouse=True)
def remettre():
    listes = (CACHEES, CORPUS, PROPOSITIONS, SOURCES)
    copies = [dict(liste) for liste in listes]
    yield
    for liste, copie in zip(listes, copies, strict=True):
        liste.clear()
        liste.update(copie)


def lire_allonge(*arguments):
    """Lit le petit PDF, puis ajoute des paragraphes assez longs pour une question."""
    document, _ = lire_pdf(*arguments)
    texte, blocs = document.texte, list(document.blocs)
    for numero in range(12):
        debut = len(texte) + 2
        texte += "\n\n" + f"La règle {numero} donne un exemple différent. " * 5
        blocs.append(Bloc(SorteBloc.PARAGRAPHE, debut, len(texte), page=6, page_fin=6))
    return replace(document, texte=texte, blocs=tuple(blocs))


class FauxClaude:
    """Répond toujours bien, et compte ce qu'on lui envoie."""

    def __init__(self):
        self.messages = []

    def __call__(self, consigne, message, schema):
        self.messages.append(message)
        champs = schema["properties"]
        if "possible" in champs:
            ligne = re.search(r">>> \[T?(\d+)\] (.*)", message)
            contenu = {
                "possible": True,
                "raison": "utile",
                "question": f"Que dit : {ligne[2]} ?",
                "attendu": "la bonne réponse",
                "ligne": int(ligne[1]),
            }
        elif "reponse" in champs:
            contenu = {"reponse": "je ne sais pas"}
        else:
            contenu = {
                nom: [] for nom, champ in champs.items() if champ.get("type") == "array"
            }
        return Reponse(contenu, APPEL)


@pytest.fixture
def claude():
    return FauxClaude()


def ouvrir(racine, tokeniseur, claude, lecteur=None):
    page = racine / "interface/dist"
    page.mkdir(parents=True, exist_ok=True)
    (page / "index.html").write_text("ragwright")
    outils = Outils(
        lambda: tokeniseur,
        lambda *_: vectoriser,
        lambda *_: relire,
        lire_carte=lambda: None,
        lire_pdf=lecteur or lire_allonge,
        creer_llm=lambda: claude,
    )
    return TestClient(
        creer_application(racine, outils),
        base_url="http://127.0.0.1",
        headers=ENTETES,
    )


@pytest.fixture
def client(tmp_path, tokeniseur, claude):
    return ouvrir(tmp_path, tokeniseur, claude)


def deposer(client, contenu=PDF, **changements):
    return client.post(
        "/api/projets",
        params=CHOIX | changements,
        content=contenu,
        headers={"Content-Type": "application/pdf"},
    )


def preparer(client):
    """Va jusqu'aux questions écrites."""
    assert deposer(client).is_success
    assert attendre(client)["etat"] == "fini"
    client.post(f"{API}/accord", json={"accord": True})
    assert client.post(f"{API}/questions", json={}).is_success
    travail = attendre(client)
    assert travail["etat"] == "fini", travail["message"]


def lire_etape(client):
    return client.get(API).json()["etape"]


def accepter_tout(client, avis="acceptée"):
    for ligne in client.get(f"/valider/{NOM}/questions").json():
        lue = client.get(f"/valider/{NOM}/question/{ligne['id']}").json()
        assert lue["preuves"][0]["images"]
        choix = {k: lue[k] for k in ("id", "question", "attendu")}
        corps = choix | {"avis": avis, "remarque": "x"}
        assert client.post(f"/valider/{NOM}/avis", json=corps).is_success


def test_du_pdf_au_premier_essai(tmp_path, client, claude):
    assert deposer(client).is_success
    assert attendre(client)["etat"] == "fini"
    etat = client.get(API).json()
    assert (etat["etape"], etat["titre"]) == ("accord", "Mon Éxemple")
    assert etat["documents"][0]["pages"] > 1
    assert claude.messages == []

    assert etat["llm"] == NOM_LLM
    client.post(f"{API}/accord", json={"accord": True})
    accord = tmp_path / f"projets/{NOM}/creation/accord.json"
    assert json.loads(accord.read_text(encoding="utf-8"))["modele"] == MODELE_LLM
    assert lire_etape(client) == "questions"
    client.post(f"{API}/questions", json={})
    assert attendre(client)["etat"] == "fini"
    assert claude.messages
    etat = client.get(API).json()
    assert (etat["etape"], etat["ecrites"]) == ("validation", 4)

    assert "Validation" in client.get(f"/valider/{NOM}/").text
    accepter_tout(client)
    assert client.post(f"/valider/{NOM}/fin", json={}).json() == {
        "travail": 2,
        "cache": 2,
    }
    assert lire_etape(client) == "essai"

    assert client.post(f"{API}/essai", json={}).is_success
    travail = attendre(client)
    assert (travail["etat"], travail["essai"]) == ("fini", 1), travail["message"]
    assert lire_etape(client) == "objectif"

    but = {"trouvees": 2, "essais": 5, "raison": "Toutes les questions"}
    assert client.post(f"{API}/objectif", json=but).is_success
    assert lire_etape(client) == "pret"
    assert lire_objectif(tmp_path / CORPUS[NOM].essais).essais_connus == [1]
    refus = client.post(f"{API}/objectif", json=but)
    assert "ne change plus" in refus.json()["detail"]
    # Après un essai, les questions sont figées
    assert client.post(f"/valider/{NOM}/fin", json={}).status_code == 409
    assert client.post(f"{API}/questions", json={}).status_code == 409


def test_rien_ne_part_vers_claude_sans_accord(client, claude):
    deposer(client)
    attendre(client)
    refus = client.post(f"{API}/questions", json={})
    assert (refus.status_code, "accord" in refus.text) == (409, True)
    assert client.post(f"{API}/accord", json={"accord": False}).status_code == 422
    assert client.post(f"{API}/accord", json={}).status_code == 422
    assert claude.messages == []


def test_un_pdf_trop_court_est_signale(tmp_path, tokeniseur, claude):
    client = ouvrir(tmp_path, tokeniseur, claude, lambda *a: lire_pdf(*a)[0])
    deposer(client)
    attendre(client)
    client.post(f"{API}/accord", json={"accord": True})
    refus = client.post(f"{API}/questions", json={})
    assert "assez long" in refus.json()["detail"]
    assert claude.messages == []


def test_un_autre_pdf_demande_un_autre_accord(tmp_path, client, claude):
    deposer(client)
    attendre(client)
    client.post(f"{API}/accord", json={"accord": True})
    chemin = tmp_path / SOURCES[NOM]
    sources = json.loads(chemin.read_text(encoding="utf-8"))
    sources[0]["empreinte"] = "autre"
    chemin.write_text(json.dumps(sources), encoding="utf-8")
    assert client.post(f"{API}/questions", json={}).status_code == 409
    assert claude.messages == []


def test_une_question_refusee_est_remplacee(client):
    preparer(client)
    accepter_tout(client, "refusée")
    client.post(f"/valider/{NOM}/fin", json={})
    assert lire_etape(client) == "validation"
    anciennes = {q["id"] for q in client.get(f"/valider/{NOM}/questions").json()}
    assert client.post(f"{API}/questions", json={}).is_success
    attendre(client)
    nouvelles = {q["id"] for q in client.get(f"/valider/{NOM}/questions").json()}
    assert nouvelles
    assert not nouvelles & anciennes


def test_une_lecture_arretee_reprend(tmp_path, tokeniseur, claude):
    commence, continuer = threading.Event(), threading.Event()

    def lire_lentement(*arguments):
        commence.set()
        continuer.wait(5)
        return lire_allonge(*arguments)

    client = ouvrir(tmp_path, tokeniseur, claude, lire_lentement)
    deposer(client)
    assert commence.wait(5)
    # Un second dépôt ne crée rien tant que le premier tourne
    assert deposer(client, titre="Autre").status_code == 409
    assert not (tmp_path / "projets/autre").exists()
    client.post("/api/travail/arret", json={})
    continuer.set()
    assert attendre(client)["etat"] == "arrete"
    assert lire_etape(client) == "lecture"
    client.post(f"{API}/lecture", json={})
    assert attendre(client)["etat"] == "fini"
    assert lire_etape(client) == "accord"


def test_l_ecriture_arretee_garde_ce_qui_est_fait(client, claude):
    preparer(client)
    appels = len(claude.messages)
    client.post(f"{API}/questions", json={})
    assert attendre(client)["etat"] == "fini"
    assert len(claude.messages) == appels


@pytest.mark.parametrize(
    ("contenu", "changements", "mot"),
    [
        (b"bonjour", {}, "pas un PDF"),
        (b"%PDF-1.7 abime", {}, "ne s'ouvre pas"),
        (PDF, {"titre": "!!"}, "lettre"),
        (PDF, {"tableaux": 0, "textes": 0}, "au moins une question"),
        (PDF, {"titre": "finance"}, "déjà utilisé"),
    ],
)
def test_un_mauvais_depot_ne_cree_rien(tmp_path, client, contenu, changements, mot):
    reponse = deposer(client, contenu, **changements)
    assert (reponse.status_code, mot in reponse.json()["detail"]) == (409, True)
    assert not (tmp_path / "projets").exists()


def test_un_autre_site_ne_peut_rien_deposer(tmp_path, client):
    reponse = client.post(
        "/api/projets",
        params=CHOIX,
        content=PDF,
        headers={"Content-Type": "application/pdf", "Origin": "https://ailleurs.fr"},
    )
    assert reponse.status_code == 403
    assert not (tmp_path / "projets").exists()


def test_le_nom_du_dossier_est_simple():
    assert choisir_nom("Assurance  Auto (2026) !") == "assurance-auto-2026"
    assert choisir_nom("../../Été") == "ete"
