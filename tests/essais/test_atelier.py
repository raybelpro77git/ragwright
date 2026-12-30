import json
from dataclasses import replace

import numpy as np
import pytest
from pydantic import ValidationError

from ragwright.carte.creer import creer_carte, garder_comparables, preparer_donnees
from ragwright.commandes import _trouver_precedent, _trouver_suivante
from ragwright.decoupage.modele import Contexte, Strategie
from ragwright.documents.rcp import lire_rcp
from ragwright.essais.atelier import (
    FICHIER_REPERE,
    garder_a_jour,
    lancer_essai,
    ouvrir_atelier,
    refaire_essais,
)
from ragwright.essais.corpus import (
    DOSSIER_ESSAIS,
    FICHIER_DOCUMENTS,
    FICHIER_QUESTIONS,
    PDF,
    RCP,
)
from ragwright.essais.fichiers import (
    enregistrer_essai,
    enregistrer_objectif,
    lire_fiches,
    lire_questions,
)
from ragwright.essais.modele import REPERE, Configuration, Objectif
from ragwright.essais.plan import lister_grille
from ragwright.essais.recherche import Methode
from ragwright.mesure.methodes import Recherche, Reranker
from ragwright.mesure.recalculer import retrouver_reponse
from ragwright.questions.fichiers import enregistrer_questions
from ragwright.questions.modele import Preuve, Question, Zone


def vectoriser_mots(textes, consigne):
    """Faux modèle : deux textes se ressemblent s'ils ont des mots en commun."""
    vecteurs = np.full((len(textes), 64), 0.01, dtype=np.float32)
    for ligne, texte in zip(vecteurs, textes, strict=True):
        for mot in texte.lower().split():
            ligne[sum(map(ord, mot)) % 64] += 1
    return vecteurs / np.linalg.norm(vecteurs, axis=1, keepdims=True)


def configurer(strategie=Strategie.TITRES, taille=256, contexte=Contexte.NOM):
    return Configuration(strategie=strategie, taille=taille, contexte=contexte)


@pytest.fixture
def atelier(tmp_path, tokeniseur):
    sections = [
        {
            "code_cis": "1",
            "molecule": "MOLECULE",
            "denomination": "MARQUE",
            "numero": "4.2",
            "titre": "Posologie",
            "texte": "### Enfant\n\nDonner 50 mg par jour.\n\n"
            "### Adulte\n\nDonner 200 mg par jour.",
        }
    ]
    chemin = tmp_path / FICHIER_DOCUMENTS
    chemin.parent.mkdir(parents=True)
    chemin.write_text("\n".join(map(json.dumps, sections)), encoding="utf-8")

    (document,) = lire_rcp(chemin)
    debut = document.texte.index("Donner 50 mg")
    titre = document.texte.index("### Enfant")
    preuve = Preuve("1", Zone(debut, debut + 22), (Zone(titre, titre + 10),))
    question = Question("q1", "posologie", None, "Enfant : donner 50 mg", (preuve,))
    enregistrer_questions([question], {"1": document}, tmp_path / FICHIER_QUESTIONS)
    return ouvrir_atelier(tmp_path, tokeniseur, vectoriser_mots, RCP)


@pytest.fixture
def objectif(atelier):
    enregistrer_objectif(
        Objectif(
            trouvees=1,
            essais=5,
            raison="test",
            date="2026-12-29T12:00:00+01:00",
            essais_connus=[1],
        ),
        atelier.racine / DOSSIER_ESSAIS,
    )


def test_essai_complet(atelier):
    fiche = lancer_essai(atelier, configurer(), "premier test", None)
    dossier = atelier.racine / DOSSIER_ESSAIS
    assert lire_fiches(dossier) == [fiche]
    assert fiche.numero == 1
    assert fiche.changement == "pas d'essai précédent"
    assert fiche.resultats.trouvees == {500: 1, 1000: 1, 2000: 1}
    (resultat,) = lire_questions(dossier, 1)
    assert (resultat.etat, resultat.place) == ("trouvee", 1)


def test_la_fiche_ne_contient_pas_le_texte(atelier):
    lancer_essai(atelier, configurer(), "test", None)
    for chemin in (atelier.racine / DOSSIER_ESSAIS).rglob("*.json*"):
        assert "Donner" not in chemin.read_text(encoding="utf-8")


def test_objectif_demande_avant_le_deuxieme_resultat(atelier):
    lancer_essai(atelier, configurer(), "test", None)
    # Refaire le même essai n'apprend rien de nouveau : c'est permis
    lancer_essai(atelier, configurer(), "refaire", 1)
    with pytest.raises(ValueError, match="objectif"):
        lancer_essai(atelier, configurer(taille=512), "test", 1)


def test_changement_ecrit_par_le_code(atelier, objectif):
    lancer_essai(atelier, configurer(), "test", None)
    fiche = lancer_essai(atelier, configurer(taille=512), "test", 1)
    assert fiche.changement == "taille : 256 → 512"
    with pytest.raises(ValueError, match="n'existe pas"):
        lancer_essai(atelier, configurer(), "test", 9)


def test_objectif_ecrit_une_seule_fois(atelier, objectif):
    fiches = atelier.racine / DOSSIER_ESSAIS
    nouveau = Objectif(
        trouvees=1,
        essais=1,
        raison="plus facile",
        date="2026-12-30T12:00:00+01:00",
        essais_connus=[],
    )
    with pytest.raises(FileExistsError):
        enregistrer_objectif(nouveau, fiches)


def test_une_fiche_n_est_jamais_remplacee(atelier):
    fiche = lancer_essai(atelier, configurer(), "test", None)
    with pytest.raises(FileExistsError):
        enregistrer_essai(fiche, [], atelier.racine / DOSSIER_ESSAIS)


def test_essai_arrete_par_un_controle(atelier, monkeypatch):
    monkeypatch.setattr("ragwright.controles.controler.LIMITE_MODELE", 2)
    fiche = lancer_essai(atelier, configurer(), "test", None)
    assert fiche.arret == "passages_trop_longs"
    assert fiche.resultats is None
    assert garder_comparables([fiche]) == []


def test_configurations_refusees():
    with pytest.raises(ValidationError):
        configurer(taille=300)
    with pytest.raises(ValidationError):
        configurer(taille=None)
    with pytest.raises(ValidationError):
        configurer(strategie=Strategie.REPERE)


def test_grille_du_plan():
    grille = lister_grille()
    assert len(grille) == len(set(grille)) == 19
    assert grille[0] == configurer(strategie=Strategie.FIXE)


def test_precedent_avec_un_seul_changement(atelier, objectif):
    fiches = [
        lancer_essai(atelier, configurer(), "test", None),
        lancer_essai(atelier, configurer(taille=512), "test", 1),
    ]
    voisin = configurer(taille=512, contexte=Contexte.NOM_ET_TITRES)
    assert _trouver_precedent(voisin, fiches) == 2


def test_seule_la_derniere_fiche_d_une_configuration_compte(atelier):
    fiches = [lancer_essai(atelier, configurer(), "test", None) for _ in range(2)]
    assert [fiche.numero for fiche in garder_comparables(fiches)] == [2]


def test_le_repere_n_est_pas_un_concurrent(atelier, objectif):
    contexte = "MOLECULE – MARQUE > 4.2 Posologie > Enfant"
    passage = {
        "code_cis": "1",
        "numero": "4.2",
        "contexte": contexte,
        "texte": "Donner 50 mg par jour.",
    }
    chemin = atelier.racine / FICHIER_REPERE
    chemin.write_text(json.dumps(passage), encoding="utf-8")
    lancer_essai(atelier, configurer(), "test", None)
    lancer_essai(atelier, REPERE, "test", None)
    donnees = preparer_donnees(atelier)
    assert [essai["part_premier"] for essai in donnees["essais"]] == [1.0, None]
    assert donnees["strategies"] == {"Par titres": 1.0}


def test_ancienne_mesure_non_comparee(atelier, monkeypatch):
    monkeypatch.setattr("ragwright.essais.atelier.VERSION_MESURE", 1)
    ancienne = lancer_essai(atelier, configurer(), "test", None)
    monkeypatch.undo()
    nouvelle = lancer_essai(atelier, configurer(), "mesure corrigée", 1)
    assert garder_comparables([ancienne, nouvelle]) == [nouvelle]


def test_second_calcul(atelier):
    lancer_essai(atelier, configurer(), "test", None)
    (fiche,) = lire_questions(atelier.racine / DOSSIER_ESSAIS, 1)
    (question,) = atelier.questions
    arguments = (atelier.documents, atelier.tokeniseur)
    assert retrouver_reponse(question, fiche, *arguments)
    # Sans aucun passage lu, la réponse ne peut pas être trouvée
    vide = fiche.model_copy(update={"lus": []})
    assert not retrouver_reponse(question, vide, *arguments)


def test_carte(atelier, tmp_path):
    lancer_essai(atelier, configurer(), "test </script>", None)
    donnees = preparer_donnees(atelier)
    creer_carte(donnees, tmp_path / "carte.html")
    page = (tmp_path / "carte.html").read_text(encoding="utf-8")
    assert "test </script>" not in page
    assert page.count("</script>") == 2


def test_sans_objectif_pour_les_pdf(atelier):
    sans_objectif = replace(atelier, corpus=PDF)
    lancer_essai(sans_objectif, configurer(), "test", None)
    lancer_essai(sans_objectif, configurer(taille=512), "test", 1)
    assert len(lire_fiches(atelier.racine / PDF.essais)) == 2
    # Les essais des deux corpus ne se mélangent pas
    assert lire_fiches(atelier.essais) == []


def test_question_sans_avis_refusee(tmp_path):
    chemin = tmp_path / PDF.questions
    chemin.parent.mkdir(parents=True)
    chemin.write_text('{"id": "p1", "avis": "acceptée"}\n{"id": "p2"}\n', "utf-8")
    with pytest.raises(ValueError, match="valider d'abord : p2"):
        PDF.verifier_questions(tmp_path)


def test_ancienne_fiche_lue_sans_le_reglage_des_tableaux():
    ancienne = '{"strategie": "titres", "taille": 256, "contexte": "nom"}'
    assert Configuration.model_validate_json(ancienne) == configurer()


def test_essais_a_refaire_si_les_questions_changent(atelier):
    fiche = lancer_essai(atelier, configurer(), "test", None)
    assert garder_a_jour(atelier, [fiche]) == [fiche]
    corrige = replace(atelier, empreinte_questions="autre")
    assert garder_a_jour(corrige, [fiche]) == []


def test_grille_reprend_apres_une_correction(atelier):
    pdf = replace(atelier, corpus=PDF)
    premiere, _ = _trouver_suivante(pdf)
    lancer_essai(pdf, premiere, "test", None)
    assert _trouver_suivante(pdf)[0] != premiere
    corrige = replace(pdf, empreinte_questions="autre")
    assert _trouver_suivante(corrige) == (premiere, [])


def test_recherche_notee_etape_par_etape(atelier, objectif):
    # Faux reranker : le passage le plus court est le meilleur
    atelier = replace(
        atelier, charger=lambda *_: lambda couples: [-len(t) for _, t in couples]
    )
    lancer_essai(atelier, configurer(), "test", None)
    methode = Methode(Recherche.FUSION, True, Reranker.QWEN)
    fiche = lancer_essai(atelier, methode.appliquer("rcp"), "test", 1)
    assert fiche.configuration.nom.endswith("harrier + BM25 (racines) → Qwen")
    assert "recherche : sens → fusion" in fiche.changement
    assert fiche.versions.reranker.startswith("Qwen/")
    (question,) = lire_questions(atelier.essais, 2)
    assert set(question.meilleur.rangs) == {"harrier", "bm25", "fusion", "reranker"}
    assert question.meilleur.rangs["reranker"] == question.meilleur.place
    # Le découpage est jugé seulement avec la recherche de base
    donnees = preparer_donnees(atelier)
    assert [essai["part_premier"] for essai in donnees["essais"]] == [1.0, None]


def test_bm25_seul_classe_tous_les_passages(atelier, objectif):
    configuration = configurer().model_copy(update={"recherche": Recherche.MOTS})
    fiche = lancer_essai(atelier, configuration, "test", None)
    assert fiche.resultats.questions == 1
    assert "embeddings" not in fiche.durees


def test_combinaison_avec_le_reranker(atelier, objectif):
    # Le faux reranker met tous les passages à égalité, sauf le bon, qu'il rejette
    atelier = replace(
        atelier, charger=lambda *_: lambda couples: [-("50" in t) for _, t in couples]
    )
    seul = Methode(reranker=Reranker.QWEN)
    lancer_essai(atelier, seul.appliquer("rcp"), "test", None)
    lancer_essai(atelier, replace(seul, combine=True).appliquer("rcp"), "test", 1)
    (question,) = lire_questions(atelier.essais, 2)
    rangs = question.meilleur.rangs
    assert set(rangs) == {"harrier", "reranker", "combinaison"}
    assert rangs["combinaison"] == question.meilleur.place
    assert question.meilleur.score == pytest.approx(
        1 / (60 + rangs["harrier"]) + 1 / (60 + rangs["reranker"]), abs=1e-4
    )
    with pytest.raises(ValidationError, match="reranker"):
        Configuration(**(configurer().model_dump() | {"combine": True}))


def test_racines_sans_bm25_refusees():
    with pytest.raises(ValidationError, match="racines"):
        Configuration(**(configurer().model_dump() | {"racines": True}))


def test_refaire_apres_une_correction(atelier, objectif):
    lancer_essai(atelier, configurer(), "premier", None)
    lancer_essai(atelier, configurer(taille=512), "second", 1)
    assert list(refaire_essais(atelier)) == []
    corrige = replace(atelier, empreinte_questions="autre")
    premier, second = refaire_essais(corrige)
    assert (premier.numero, premier.precedent) == (3, None)
    # La comparaison se fait avec le nouvel essai, pas avec l'ancien
    assert (second.numero, second.precedent) == (4, 3)
    assert second.changement == "taille : 256 → 512"
    assert second.raison == "Refait après une correction (essai 2). second"
    assert list(refaire_essais(corrige)) == []
