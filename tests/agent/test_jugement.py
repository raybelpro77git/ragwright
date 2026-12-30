import json
from datetime import UTC, datetime

from ragwright.agent.jugement import FICHIER, _colorer, lire_jugements
from ragwright.agent.modele import Analyse, Explication, Journal, Tour
from ragwright.decoupage.modele import Contexte, Strategie
from ragwright.essais.modele import Configuration


def ecrire_journal(dossier, nom):
    explications = [
        Explication(question=f"q{i}", origine="recherche", explication="trop loin")
        for i in range(8)
    ]
    journal = Journal(
        nom=nom,
        mode="auto",
        date=datetime.now(UTC),
        depart=1,
        tours=[Tour(essai_lu=1, analyse=Analyse(explications=explications), appels=[])],
        arret="fini",
        essai_choisi=1,
        configuration=Configuration(
            strategie=Strategie.TITRES, taille=256, contexte=Contexte.NOM
        ),
        consigne="abc",
    )
    (dossier / f"agent/{nom}.json").write_text(
        journal.model_dump_json(), encoding="utf-8"
    )


def test_le_tirage_est_fait_une_seule_fois(tmp_path):
    (tmp_path / "agent").mkdir()
    for nom in ("auto-1", "auto-2"):
        ecrire_journal(tmp_path, nom)
    premier = lire_jugements(tmp_path, ["auto-1", "auto-2"])
    assert len(premier) == 10
    assert len({(j.lancement, j.explication.question) for j in premier}) == 10

    lignes = json.loads((tmp_path / FICHIER).read_text(encoding="utf-8"))
    lignes[0]["avis"] = "juste"
    (tmp_path / FICHIER).write_text(json.dumps(lignes), encoding="utf-8")
    second = lire_jugements(tmp_path, ["auto-1", "auto-2"])
    assert second[0].avis == "juste"
    assert second[1:] == premier[1:]


def test_la_reponse_est_surlignee():
    marques = {"| Stocks | 12 |": "reponse", "Note 4": "contexte"}
    assert _colorer("Note 4\n| Stocks | 12 |\nfin", marques) == [
        ["Note 4", "contexte"],
        ["\n", ""],
        ["| Stocks | 12 |", "reponse"],
        ["\nfin", ""],
    ]
