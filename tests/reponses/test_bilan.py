import pytest

from ragwright.agent.juge import Jugement
from ragwright.agent.modele import Appel
from ragwright.agent.reponse import PassageDonne, ReponseDonnee
from ragwright.questions.modele import Preuve, Question, Zone
from ragwright.reponses.bilan import Cas, ReponseJugee, lister_objectifs, resumer

APPEL = Appel(modele="faux", tokens_lus=1, tokens_ecrits=1, secondes=2)
PREUVE = Preuve("d", Zone(10, 20), (Zone(0, 5),))


def creer(verdict="juste", lue=True, trouve=True, zone=(0, 50), piege=False):
    donnee = ReponseDonnee(
        question="q",
        reponse="-",
        trouve=trouve,
        cites=[1] if trouve else [],
        passages=[PassageDonne(document="d", zones=[zone], preuve=lue)],
        limite=1000,
        demande="-",
        appels=[APPEL],
    )
    jugement = Jugement(
        id="q", verdict=verdict, appuyee="oui", analyse="-", demande="-", appel=APPEL
    )
    question = Question("q", "texte", None, "?", () if piege else (PREUVE,))
    return ReponseJugee("finance", question, donnee, jugement if trouve else None)


@pytest.mark.parametrize(
    ("reglages", "cas"),
    [
        ({}, Cas.REUSSIE),
        ({"verdict": "fausse"}, Cas.ERREUR_LLM),
        ({"verdict": "incomplète"}, Cas.ERREUR_LLM),
        ({"trouve": False}, Cas.TROP_PRUDENT),
        ({"lue": False, "zone": (8, 30)}, Cas.CONTEXTE),
        ({"lue": False, "zone": (30, 40)}, Cas.A_VERIFIER),
        ({"lue": False, "verdict": "fausse"}, Cas.INVENTEE),
        ({"lue": False, "trouve": False}, Cas.HONNETE),
        ({"lue": False, "piege": True}, Cas.PIEGE_RATE),
        ({"lue": False, "piege": True, "trouve": False}, Cas.PIEGE_EVITE),
    ],
)
def test_chaque_reponse_a_son_cas(reglages, cas):
    assert creer(**reglages).cas is cas


def test_un_piege_ne_compte_pas_dans_les_reponses_justes():
    bilan = resumer([creer(), creer(piege=True, lue=False), creer(verdict="fausse")])
    assert (bilan.justes, bilan.questions) == (1, 2)
    assert (bilan.pieges_evites, bilan.pieges) == (0, 1)


def test_les_objectifs_sont_ceux_du_plan():
    bonnes = [creer() for _ in range(71)]
    evites = [creer(lue=False, piege=True, trouve=False) for _ in range(18)]
    assert all(ok for _, ok in lister_objectifs(resumer(bonnes + evites)))
    assert not lister_objectifs(resumer(bonnes[1:] + evites))[0][1]
