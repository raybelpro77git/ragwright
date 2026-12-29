import pytest

from ragwright.decoupage.decouper import decouper_document
from ragwright.decoupage.jetons import Jetons
from ragwright.decoupage.modele import (
    Contexte,
    Strategie,
    ecrire_passage,
    lire_zone,
)
from ragwright.decoupage.strategies import STRATEGIES
from ragwright.questions.modele import Zone


@pytest.fixture
def jetons(document, tokeniseur):
    return Jetons(document.texte, tokeniseur)


def decouper(document, jetons, strategie, taille):
    zones = STRATEGIES[strategie](document, jetons, taille)
    return [lire_zone(document, zone) for zone in zones]


def test_compter_et_avancer(tokeniseur):
    jetons = Jetons("un deux trois", tokeniseur)
    assert jetons.compter(Zone(0, 7)) == 2
    assert jetons.avancer(0, 2) == 8
    assert jetons.avancer(0, 99) == 13


@pytest.mark.parametrize("strategie", STRATEGIES)
@pytest.mark.parametrize("taille", [1, 3, 7, 12, 1000])
def test_aucun_mot_perdu_ni_passage_trop_long(document, jetons, strategie, taille):
    zones = STRATEGIES[strategie](document, jetons, taille)
    mots = " ".join(lire_zone(document, zone) for zone in zones).split()
    assert mots == document.texte.split()
    assert all(jetons.compter(zone) <= taille for zone in zones)


@pytest.mark.parametrize("strategie", STRATEGIES)
def test_mot_plus_long_que_la_taille(document, strategie):
    # Avec un token par caractère, un mot entier dépasse la taille
    jetons = Jetons(document.texte, lambda texte: list(range(len(texte))))
    zones = STRATEGIES[strategie](document, jetons, 3)
    assert "".join(lire_zone(document, zone) for zone in zones).split()


def test_fixe_ignore_les_phrases(document, jetons):
    assert decouper(document, jetons, "fixe", 7)[0] == (
        "# 4.2 Posologie\n\n## Posologie\n\n### Enfant"
    )
    assert decouper(document, jetons, "fixe", 7)[1] == ("Donner 50 mg par jour. Ne pas")


def test_recursif_respecte_les_phrases(document, jetons):
    passages = decouper(document, jetons, "recursif", 7)
    assert "Donner 50 mg par jour." in passages
    # Défaut connu : le titre suivant est collé au passage s'il reste de la place
    assert "Ne pas dépasser 100 mg.\n\n### Adulte" in passages


def test_titres_separe_les_sujets(document, jetons):
    passages = decouper(document, jetons, "titres", 1000)
    assert len(passages) == 3
    # Les titres qui se suivent restent ensemble
    assert passages[0].startswith("# 4.2 Posologie\n\n## Posologie\n\n### Enfant")
    assert passages[1].startswith("### Adulte")
    assert passages[2].startswith("# 4.3 Contre-indications")


def test_contexte_avec_les_titres_manquants(document, jetons):
    passages = decouper_document(
        document, jetons, Strategie.TITRES, 1000, Contexte.NOM_ET_TITRES
    )
    # « Adulte » est déjà dans le texte : seul ce qui manque est ajouté
    assert ecrire_passage(document, passages[1]).texte.startswith(
        "MOLECULE – MARQUE > 4.2 Posologie > Posologie\n\n### Adulte"
    )


def test_contexte_avec_le_nom_seul(document, jetons):
    passages = decouper_document(document, jetons, Strategie.TITRES, 1000, Contexte.NOM)
    assert ecrire_passage(document, passages[1]).texte.startswith(
        "MOLECULE – MARQUE\n\n### Adulte"
    )


def test_places_des_zones_dans_le_passage_ecrit(document, jetons):
    passage = decouper_document(
        document, jetons, Strategie.TITRES, 1000, Contexte.NOM_ET_TITRES
    )[1]
    ecrit = ecrire_passage(document, passage)
    for zone, place in ecrit.places:
        # Les marques « ## » ne sont pas recopiées : on compare la fin de la ligne
        fin = place + zone.fin - zone.debut
        assert ecrit.texte[fin - 5 : fin] == lire_zone(document, zone)[-5:]
