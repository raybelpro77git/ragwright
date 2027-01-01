import pytest
from pydantic import ValidationError

from ragwright.agent.juge import CONSIGNE_JUGE, calculer_demande, ecrire_message, juger
from ragwright.agent.llm import Reponse
from ragwright.agent.modele import Appel
from ragwright.reponses.accord import Accord, comparer
from ragwright.reponses.fiches import AvisDonne
from ragwright.reponses.notes import GRILLE, ReponseTiree

APPEL = Appel(modele="faux", tokens_lus=1, tokens_ecrits=1, secondes=1)
MESSAGE = ecrire_message("Combien ?", "66 M€", "66 M€", {2: "Il a reçu 66 M€."})


def noter(nom, verdict, appuyee="oui", message=MESSAGE):
    contenu = {"analyse": "Pareil.", "verdict": verdict, "appuyee": appuyee}
    return juger(lambda *_: Reponse(contenu, APPEL), nom, message)


def test_le_juge_a_la_grille_de_la_personne():
    assert GRILLE.strip() in CONSIGNE_JUGE
    assert "{grille}" not in CONSIGNE_JUGE
    assert "ne la suis pas" in CONSIGNE_JUGE


def test_le_juge_lit_les_sources_avec_leur_numero():
    assert "[2] Il a reçu 66 M€." in MESSAGE
    assert noter("n01", "juste").demande == calculer_demande(MESSAGE)


def test_un_verdict_inconnu_est_refuse():
    with pytest.raises(ValidationError):
        noter("n01", "presque")


def test_incomplete_et_fausse_comptent_toutes_les_deux_comme_ratees():
    personne = {"n1": "juste", "n2": "incomplète", "n3": "fausse", "n4": "juste"}
    juge = {"n1": "juste", "n2": "fausse", "n3": "juste", "n4": "incomplète"}
    tirees = [
        ReponseTiree(
            id=nom,
            lot="reglage",
            corpus="finance",
            modele="claude",
            question=nom,
            reponse="-",
            cites=[1],
        )
        for nom in personne
    ]
    notes = {
        nom: AvisDonne(
            id=nom,
            valeurs={"verdict": verdict, "appuyee": "oui"},
            secondes=1,
            date="2027-01-01T12:00:00+01:00",
        )
        for nom, verdict in personne.items()
    }
    accord = comparer(tirees, notes, {n: noter(n, v) for n, v in juge.items()})
    assert accord == Accord(
        total=4,
        meme_reussite=2,
        meme_verdict=1,
        meme_appui=4,
        mauvaises=2,
        reperees=1,
    )


@pytest.mark.parametrize(
    ("accords", "mauvaises", "reperees", "atteint"),
    [(36, 10, 8, True), (35, 10, 8, False), (36, 9, 9, False), (38, 10, 7, False)],
)
def test_l_objectif_demande_les_trois_conditions(accords, mauvaises, reperees, atteint):
    accord = Accord(40, accords, accords, 40, mauvaises, reperees)
    assert accord.atteint is atteint
