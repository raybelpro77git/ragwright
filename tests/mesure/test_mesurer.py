"""Mesure vérifiée sur un petit document, avec des résultats calculés à la main.

Dans ces tests, un token est un mot. L'en-tête « MOLECULE – MARQUE » fait donc
3 tokens.
"""

import pytest

from ragwright.decoupage.modele import Passage, ecrire_passage
from ragwright.mesure import mesurer
from ragwright.mesure.mesurer import (
    Etat,
    PassageIndexe,
    mesurer_question,
    nettoyer_preuves,
)
from ragwright.questions.modele import Preuve, Question, Zone


@pytest.fixture
def zone(document):
    def trouver(extrait):
        debut = document.texte.index(extrait)
        return Zone(debut, debut + len(extrait))

    return trouver


@pytest.fixture
def mesurer_passages(document, tokeniseur, zone):
    question = Question(
        "q1",
        "posologie",
        None,
        "Quelle dose chez l'enfant ?",
        (Preuve("1", zone("Donner 50 mg par jour."), (zone("### Enfant"),)),),
    )

    question = nettoyer_preuves(question, {"1": document})

    def lancer(*passages):
        indexes = []
        for passage in passages:
            ecrit = ecrire_passage(document, passage)
            indexes.append(PassageIndexe(passage, ecrit, tokeniseur(ecrit.texte)))
        # Les passages sont déjà rangés du plus proche au plus loin
        classement = [(numero, 1 - numero / 100) for numero in range(len(passages))]
        return mesurer_question(question, indexes, classement)

    return lancer


@pytest.fixture
def adulte(zone):
    return Passage("1", (zone("Donner 200 mg par jour. Ne pas dépasser 400 mg."),))


@pytest.fixture
def enfant(zone):
    return Passage(
        "1", (zone("### Enfant\n\nDonner 50 mg par jour. Ne pas dépasser 100 mg."),)
    )


def test_trouvee_en_premier(mesurer_passages, enfant):
    resultat = mesurer_passages(enfant)
    assert (resultat.etat, resultat.place) == (Etat.TROUVEE, 1)
    # 3 tokens d'en-tête, 2 pour « ### Enfant », 5 pour la réponse
    assert resultat.tokens == 10


def test_trouvee_en_deuxieme(mesurer_passages, adulte, enfant):
    resultat = mesurer_passages(adulte, enfant)
    # Le premier passage fait 13 tokens : 3 d'en-tête et 10 de texte
    assert (resultat.place, resultat.tokens) == (2, 13 + 10)
    assert resultat.lus == (0, 1)


def test_titre_donne_par_l_en_tete(mesurer_passages, zone):
    passage = Passage("1", (zone("Donner 50 mg par jour."),), (zone("### Enfant"),))
    resultat = mesurer_passages(passage)
    assert resultat.etat is Etat.TROUVEE
    # « MOLECULE – MARQUE > Enfant » fait 5 tokens
    assert resultat.tokens == 10


@pytest.mark.parametrize(("limite", "etat"), [(23, "trouvee"), (22, "trop_loin")])
def test_dernier_passage_coupe_a_la_limite(
    monkeypatch, mesurer_passages, adulte, enfant, limite, etat
):
    monkeypatch.setattr(mesurer, "BUDGET_PRINCIPAL", limite)
    resultat = mesurer_passages(adulte, enfant)
    assert resultat.etat == etat
    assert resultat.place == 2


def test_titre_perdu(mesurer_passages, zone, adulte):
    resultat = mesurer_passages(adulte, Passage("1", (zone("Donner 50 mg par jour."),)))
    assert resultat.etat is Etat.TITRE_PERDU
    assert resultat.tokens is None
    assert resultat.tokens_sans_titres == 13 + 8
    assert (resultat.meilleur, resultat.place_meilleur) == (1, 2)


def test_reponse_coupee(mesurer_passages, zone, adulte):
    resultat = mesurer_passages(
        adulte,
        Passage("1", (zone("### Enfant\n\nDonner 50"),)),
        Passage("1", (zone("mg par jour. Ne pas"),)),
    )
    assert resultat.etat is Etat.REPONSE_COUPEE
    # « mg par jour. » est la plus grande partie de la réponse
    assert resultat.meilleur == 2


def test_preuve_d_un_autre_document(mesurer_passages, enfant):
    resultat = mesurer_passages(Passage("2", enfant.zones))
    assert resultat.etat is Etat.REPONSE_COUPEE


def test_passage_qui_commence_apres_les_marques_du_titre(mesurer_passages, zone):
    # Il manque seulement « ### » : aucun mot n'est perdu
    passage = Passage("1", (zone("Enfant\n\nDonner 50 mg par jour."),))
    assert mesurer_passages(passage).etat is Etat.TROUVEE
