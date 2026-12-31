import shutil
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from ragwright.interface.serveur import creer_application

RACINE = Path(__file__).parents[2]


@pytest.fixture
def client(tmp_path):
    """Serveur sur une copie d'un seul projet, avec une page presque vide."""
    shutil.copytree(RACINE / "projets", tmp_path / "projets")
    page = tmp_path / "interface/dist"
    page.mkdir(parents=True)
    (page / "index.html").write_text("<h1>ragwright</h1>")
    return TestClient(creer_application(tmp_path), base_url="http://127.0.0.1")


def test_la_page_et_les_resultats_repondent(client):
    assert "ragwright" in client.get("/").text
    assert [g["nom"] for g in client.get("/api/groupes").json()] == ["habitation"]
    ecran = client.get("/api/groupes/habitation/resultats").json()
    assert (ecran["questions"], ecran["objectif"]) == (30, 23)


def test_un_groupe_inconnu_est_refuse(client):
    assert client.get("/api/groupes/inconnu/resultats").status_code == 404


def test_un_autre_site_est_refuse(client):
    reponse = client.get("/api/groupes", headers={"Host": "ailleurs.example"})
    assert reponse.status_code == 400


def test_les_resultats_ne_peuvent_pas_etre_modifies(client):
    page = {"Origin": "http://127.0.0.1", "Content-Type": "application/json"}
    for action in ("POST", "PUT", "DELETE"):
        adresse = "/api/groupes/habitation/resultats"
        assert client.request(action, adresse, headers=page).status_code == 405


def test_une_page_absente_est_expliquee(tmp_path):
    with pytest.raises(FileNotFoundError, match="npm run build"):
        creer_application(tmp_path)
