import json
import threading
import urllib.error
import urllib.request

import pytest

from ragwright.agent.pieges import Piege, Sujet
from ragwright.agent.questions import EndroitTire, Relecture
from ragwright.essais.corpus import FINANCE
from ragwright.reponses.fiches import FicheAvis, creer_site, lire_avis
from ragwright.reponses.pieges import (
    CHAMPS,
    lire_acceptes,
    preparer_fiche,
    trouver_dossier,
)


@pytest.fixture
def site(tmp_path):
    fiches = [FicheAvis(id=f"s{n}", gauche=[], droite=[]) for n in (1, 2)]
    chemin = tmp_path / "avis.jsonl"
    serveur = creer_site("Test", CHAMPS, fiches, chemin, lambda nom: chemin, 0)
    threading.Thread(target=serveur.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{serveur.server_port}", chemin
    serveur.shutdown()
    serveur.server_close()


def envoyer(adresse, **corps):
    demande = urllib.request.Request(
        f"{adresse}/avis",
        data=json.dumps({"remarque": "", "secondes": 1} | corps).encode(),
        headers={"Content-Type": "application/json"},
    )
    return urllib.request.urlopen(demande).status


def test_le_dernier_avis_remplace_le_premier(site):
    adresse, chemin = site
    envoyer(adresse, id="s1", valeurs={"avis": "acceptée"})
    envoyer(adresse, id="s1", valeurs={"avis": "refusée"})
    assert lire_avis(chemin)["s1"].valeurs == {"avis": "refusée"}


@pytest.mark.parametrize(
    "corps",
    [
        {"id": "s9", "valeurs": {"avis": "acceptée"}},
        {"id": "s1", "valeurs": {}},
        {"id": "s1", "valeurs": {"avis": "peut-être"}},
    ],
)
def test_un_avis_impossible_est_refuse(site, corps):
    adresse, chemin = site
    with pytest.raises(urllib.error.HTTPError):
        envoyer(adresse, **corps)
    assert lire_avis(chemin) == {}


def creer_piege(numero):
    endroit = EndroitTire(
        id="q001",
        lot="travail",
        type="texte",
        formulation="autres mots",
        document="1",
        zone=(5, 20),
        page=3,
    )
    sujet = Sujet(id=f"s{numero:03}", genre="détail absent", endroit=endroit)
    return Piege(sujet=sujet, question=f"Question {numero} ?", manque="-", appels=[])


def test_la_fiche_surligne_l_endroit(document):
    fiche = preparer_fiche(creer_piege(1), document)
    (bloc,) = fiche.droite
    assert bloc.marque == document.texte[5:20]
    assert bloc.marque in bloc.texte
    assert fiche.page == 3


def test_seules_les_questions_acceptees_servent(tmp_path):
    dossier = trouver_dossier(tmp_path, FINANCE)
    dossier.mkdir(parents=True)

    def ecrire(nom, objets):
        texte = "".join(objet + "\n" for objet in objets)
        (dossier / nom).write_text(texte, encoding="utf-8")

    def relire(numero):
        return Relecture(
            question=f"s{numero:03}",
            reponse="introuvable",
            lignes=[],
            precision_manquante="",
            appels=[],
        ).model_dump_json()

    ecrire("ecrites.jsonl", [creer_piege(n).model_dump_json() for n in range(1, 14)])
    ecrire("relectures.jsonl", [relire(n) for n in range(1, 14)])
    avis = [
        {
            "id": f"s{n:03}",
            "valeurs": {"avis": "refusée" if n == 1 else "acceptée"},
            "secondes": 1,
            "date": "2027-01-01T12:00:00+01:00",
        }
        for n in range(1, 14)
    ]
    ecrire("avis.jsonl", map(json.dumps, avis))
    textes = [q.texte for q in lire_acceptes(tmp_path, FINANCE)]
    assert textes == [f"Question {n} ?" for n in range(2, 12)]
