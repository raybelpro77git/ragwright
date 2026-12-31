import json
import threading
import urllib.error
import urllib.request

import pytest

from ragwright.agent.preuves import PreuveProposee, Recherche
from ragwright.commandes_projet import preparer_fiche
from ragwright.documents.modele import Bloc, Document, SorteBloc
from ragwright.questions.ecrites import creer_formulaire, lire_ecrites

TEXTE = "Le vol est garanti.\n\nLa franchise est de 380 euros."
DOCUMENT = Document(
    "d",
    "D",
    TEXTE,
    (
        Bloc(SorteBloc.PARAGRAPHE, 0, 19, 1, 1),
        Bloc(SorteBloc.PARAGRAPHE, 21, len(TEXTE), 2, 2),
    ),
    (),
)
QUESTION = {
    "question": "Combien je paie ?",
    "attendu": "380 euros",
    "document": "d",
    "page": 2,
}


@pytest.fixture
def site(tmp_path):
    (tmp_path / "d.pdf").write_bytes(b"%PDF")
    chemin = tmp_path / "miennes/ecrites.jsonl"
    serveur = creer_formulaire(
        [{"id": "d", "nom": "D", "pages": 2}], tmp_path, chemin, 0
    )
    threading.Thread(target=serveur.serve_forever, daemon=True).start()

    def envoyer(route, corps, **entetes):
        demande = urllib.request.Request(
            f"http://127.0.0.1:{serveur.server_port}{route}",
            json.dumps(corps).encode(),
            {"Content-Type": "application/json", **entetes},
        )
        with urllib.request.urlopen(demande) as reponse:
            return reponse.status

    yield envoyer, chemin, serveur.server_port
    serveur.shutdown()
    serveur.server_close()


def test_ajouter_puis_retirer(site):
    envoyer, chemin, _ = site
    envoyer("/ajouter", QUESTION)
    envoyer("/ajouter", QUESTION | {"question": "Le vol est-il garanti ?"})
    envoyer("/retirer", {"id": "m001"})
    envoyer("/ajouter", QUESTION)
    # Un numéro retiré ne sert jamais deux fois
    assert [q.id for q in lire_ecrites(chemin)] == ["m002", "m003"]


@pytest.mark.parametrize(
    "faux", [{"page": 3}, {"attendu": " "}, {"document": "x"}, {"page": "deux"}]
)
def test_une_question_incomplete_est_refusee(site, faux):
    envoyer, chemin, _ = site
    with pytest.raises(urllib.error.HTTPError) as erreur:
        envoyer("/ajouter", QUESTION | faux)
    assert erreur.value.code == 400
    assert lire_ecrites(chemin) == []


def test_un_autre_site_ne_peut_pas_ecrire(site):
    envoyer, chemin, _ = site
    with pytest.raises(urllib.error.HTTPError) as erreur:
        envoyer("/ajouter", QUESTION, Origin="http://ailleurs.fr")
    assert erreur.value.code == 403
    assert not chemin.exists()


def test_seul_un_pdf_du_projet_est_donne(site):
    _, _, port = site
    with urllib.request.urlopen(f"http://127.0.0.1:{port}/pdf/d") as reponse:
        assert reponse.read() == b"%PDF"
    with pytest.raises(urllib.error.HTTPError):
        urllib.request.urlopen(f"http://127.0.0.1:{port}/pdf/../secret")


def _chercher(*zones):
    return Recherche(
        question="m001",
        lus=[],
        proposees=[
            PreuveProposee(document="d", reponse=z, contextes=[], pourquoi="oui")
            for z in zones
        ],
        appels=[],
    )


def test_la_page_indiquee_passe_en_premier(site):
    envoyer, chemin, _ = site
    envoyer("/ajouter", QUESTION)
    [ecrite] = lire_ecrites(chemin)
    fin = (21, len(TEXTE))
    fiche = preparer_fiche(ecrite, _chercher((0, 19), fin), {"d": DOCUMENT})
    assert fiche["preuves"][0]["reponse"] == list(fin)
    assert fiche["doutes"] == []
    fiche = preparer_fiche(ecrite, _chercher((0, 19)), {"d": DOCUMENT})
    assert len(fiche["doutes"]) == 2  # mauvaise page, et 380 introuvable
