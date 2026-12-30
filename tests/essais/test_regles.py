from collections import Counter
from types import SimpleNamespace

import pytest

from ragwright.decoupage.modele import Contexte
from ragwright.essais import regles
from ragwright.essais.modele import Configuration, FicheQuestion, PassageNote
from ragwright.essais.regles import (
    RECETTE,
    Cause,
    choisir_remede,
    lister_remedes,
    suivre_regles,
    trouver_cause,
)
from ragwright.mesure.methodes import Recherche, Reranker


def noter(etat, rangs, place=60):
    passage = PassageNote(
        place=place,
        score=0.5,
        tokens=100,
        document="1",
        zones=[],
        contextes=[],
        rangs=rangs,
    )
    return FicheQuestion(
        question="q1",
        etat=etat,
        place=place,
        tokens=None,
        tokens_sans_titres=None,
        lus=[],
        meilleur=passage,
    )


def changer(**reglages):
    return Configuration(**(RECETTE.model_dump() | reglages))


@pytest.mark.parametrize(
    ("etat", "rangs", "cause"),
    [
        ("trouvee", {}, None),
        ("reponse_coupee", {}, Cause.COUPEE),
        ("titre_perdu", {}, Cause.TITRE),
        ("trop_loin", {}, Cause.ABSENTE),
        ("trop_loin", {"harrier": 12, "reranker": 30}, Cause.MAL_CLASSEE),
        ("trop_loin", {"harrier": 51}, Cause.ABSENTE),
        # Avec une fusion, c'est sa place qui compte, pas celle de harrier
        ("trop_loin", {"harrier": 12, "bm25": 900, "fusion": 70}, Cause.ABSENTE),
    ],
)
def test_cause_d_un_echec(etat, rangs, cause):
    assert trouver_cause(noter(etat, rangs)) is cause


def test_la_cause_la_plus_frequente_d_abord():
    causes = Counter({Cause.TITRE: 1, Cause.MAL_CLASSEE: 5})
    cause, remede = choisir_remede(causes, RECETTE, {RECETTE})
    assert (cause, remede) == (Cause.MAL_CLASSEE, changer(combine=True))
    # À égalité, on commence par le début du RAG
    causes[Cause.TITRE] = 5
    cause, remede = choisir_remede(causes, RECETTE, {RECETTE})
    assert remede == changer(contexte=Contexte.NOM_ET_TITRES)


def test_un_remede_ne_sert_qu_une_fois():
    causes = Counter({Cause.COUPEE: 3})
    grande = changer(taille=1024)
    assert choisir_remede(causes, RECETTE, {RECETTE})[1] == grande
    assert choisir_remede(causes, RECETTE, {RECETTE, grande}) is None
    # Il n'existe pas de taille au-dessus de 1024
    assert choisir_remede(causes, grande, {grande}) is None


def test_tous_les_remedes_sont_valides():
    for reranker in Reranker:
        for recherche in Recherche:
            for taille in regles.TAILLES:
                base = changer(reranker=reranker, recherche=recherche, taille=taille)
                for cause in Cause:
                    assert base not in lister_remedes(cause, base)


@pytest.fixture
def suivre(monkeypatch, tmp_path):
    """Suit les règles avec de faux scores. Tous les échecs sont mal classés."""

    def lancer(noter_essai, objectif=54):
        faits = {}

        def mesurer(atelier, configuration, raison, base):
            fiche = SimpleNamespace(
                numero=len(faits) + 1,
                configuration=configuration,
                resultats=SimpleNamespace(trouvees=noter_essai(configuration)),
            )
            faits[fiche.numero] = fiche
            return fiche

        lignes = [noter("trop_loin", {"harrier": 12})]
        but = SimpleNamespace(trouvees=objectif, essais=5)
        monkeypatch.setattr(regles, "obtenir_essai", mesurer)
        monkeypatch.setattr(regles, "lire_objectif", lambda _: but)
        monkeypatch.setattr(regles, "lire_questions", lambda *_: lignes)
        *tours, parcours = suivre_regles(SimpleNamespace(essais=tmp_path))
        assert parcours.tours == tours
        assert (tmp_path / regles.FICHIER_REGLES).exists()
        return parcours

    return lancer


def test_les_regles_repartent_du_meilleur_essai(suivre):
    # Seule la combinaison aide : les essais suivants partent tous de l'essai 2
    parcours = suivre(lambda c: {500: 40, 1000: 50 if c.combine else 48})
    assert [tour.base for tour in parcours.tours] == [1, 2, 2]
    assert parcours.essai_choisi == 2
    assert parcours.arret == "plus aucun remède à essayer"


def test_a_egalite_le_score_a_500_puis_le_premier(suivre):
    parcours = suivre(lambda c: {500: 40, 1000: 48})
    assert parcours.essai_choisi == parcours.depart == 1
    parcours = suivre(lambda c: {500: 41 if c.combine else 40, 1000: 48})
    assert parcours.essai_choisi == 2


def test_arret_a_l_objectif_ou_apres_cinq_essais(suivre):
    parcours = suivre(lambda c: {500: 40, 1000: 54 if c.combine else 48})
    assert (len(parcours.tours), parcours.arret) == (1, "objectif atteint")
    scores = iter(range(20))
    parcours = suivre(lambda c: {500: 0, 1000: next(scores)})
    assert (len(parcours.tours), parcours.arret) == (5, "5 essais faits")


def test_objectif_demande(monkeypatch, tmp_path):
    monkeypatch.setattr(regles, "lire_objectif", lambda _: None)
    with pytest.raises(ValueError, match="objectif"):
        next(suivre_regles(SimpleNamespace(essais=tmp_path)))
