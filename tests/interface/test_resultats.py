"""Les chiffres de l'interface sont ceux des fichiers, sans les questions cachées."""

import json
from pathlib import Path

import pytest

from ragwright.essais.corpus import CORPUS
from ragwright.essais.projets import charger_projets
from ragwright.interface.journaux import renumeroter
from ragwright.interface.resultats import (
    TITRES,
    lister_groupes,
    preparer_resultats,
)

RACINE = Path(__file__).parents[2]


@pytest.fixture(params=["habitation", "rcp", "pdf", "finance"])
def corpus(request):
    charger_projets(RACINE)
    return CORPUS[request.param]


def lire(chemin):
    return json.loads(chemin.read_text(encoding="utf-8"))


def test_chaque_chiffre_vient_de_sa_fiche(corpus):
    ecran = preparer_resultats(RACINE, corpus)
    assert ecran.essais
    for essai in ecran.essais:
        dossier = RACINE / corpus.essais / f"{essai.numero:04d}"
        attendu = lire(dossier / "fiche.json")["resultats"]
        assert {str(k): v for k, v in essai.trouvees.items()} == attendu["trouvees"]
        assert dict(essai.etats) == attendu["etats"]
        # La fiche doit aussi être d'accord avec le détail de ses questions
        lignes = (dossier / "questions.jsonl").read_text(encoding="utf-8").splitlines()
        trouvees = sum(json.loads(ligne)["etat"] == "trouvee" for ligne in lignes)
        assert (essai.trouvees[1000], ecran.questions) == (trouvees, len(lignes))
        places = [json.loads(ligne)["place"] for ligne in lignes]
        assert essai.premiers[1] == places.count(1)
        # La première place vaut 1, et aucune question ne vaut plus
        assert essai.premiers[1] / len(places) <= essai.mrr <= 1


def test_le_mrr_departage_deux_modeles_a_egalite():
    charger_projets(RACINE)
    essais = preparer_resultats(RACINE, CORPUS["habitation"]).essais
    harrier, qwen = (next(e for e in essais if e.numero == n) for n in (4, 18))
    assert harrier.trouvees[1000] == qwen.trouvees[1000]
    assert (round(harrier.mrr, 2), round(qwen.mrr, 2)) == (0.63, 0.57)


def test_chaque_essai_dit_ce_qui_change(corpus):
    ecran = preparer_resultats(RACINE, corpus)
    listes = [ecran.changements, *(x.changements for x in ecran.lancements)]
    for liste in listes:
        assert liste[0].base is None
        # La base est toujours visible dans la même liste, plus haut
        for rang, changement in enumerate(liste[1:], start=1):
            assert changement.base in {autre.essai for autre in liste[:rang]}
            assert changement.details


def test_les_lancements_utilisent_les_essais_affiches(corpus):
    ecran = preparer_resultats(RACINE, corpus)
    montres = {essai.numero for essai in ecran.essais}
    for lancement in ecran.lancements:
        siens = {changement.essai for changement in lancement.changements}
        assert lancement.choisi in siens <= montres


def test_aucune_question_cachee_ne_sort(corpus):
    # La liste des questions cachées est lue ici, dans le test, jamais par l'interface
    ecran = preparer_resultats(RACINE, corpus).model_dump_json()
    for fichier in (RACINE / corpus.essais / "cachees").glob("*/questions.jsonl"):
        for ligne in fichier.read_text(encoding="utf-8").splitlines():
            assert f'{json.loads(ligne)["question"]}"' not in ecran


def test_l_agent_utilise_les_numeros_des_fiches():
    texte = (
        "Les 5 essais sont faits. L'essai 3 est gardé. Les essais 3 et 5 : 20 sur 30."
    )
    attendu = (
        "Les 5 essais sont faits. L'essai 24 est gardé. Les essais 24 et 5 : 20 sur 30."
    )
    assert renumeroter(texte, [16, 20, 22, 24]) == attendu


def test_les_projets_sont_en_premier():
    charger_projets(RACINE)
    fournis = [g.nom in TITRES for g in lister_groupes(RACINE)]
    assert not fournis[0]
    assert fournis == sorted(fournis)


def test_la_raison_d_un_essai_utilise_les_numeros_des_fiches():
    charger_projets(RACINE)
    essais = preparer_resultats(RACINE, CORPUS["habitation"]).essais
    raison = next(essai.raison for essai in essais if essai.numero == 4)
    assert raison.startswith("Agent auto-1, essai 4.")
    assert "Je pars de l'essai 3" in raison


def test_la_combinaison_expliquee_redonne_la_note_enregistree(corpus):
    """L'écran Architecture montre ce calcul : il doit être celui de l'essai."""
    ecran = preparer_resultats(RACINE, corpus)
    for essai in ecran.essais:
        schema = essai.schema_rag
        if not schema.combine:
            continue
        chemin = RACINE / corpus.essais / f"{essai.numero:04d}" / "questions.jsonl"
        for ligne in chemin.read_text(encoding="utf-8").splitlines():
            for note in json.loads(ligne)["lus"]:
                rangs = note["rangs"]
                # Un autre modèle que harrier est noté « sens »
                sens = "harrier" if "harrier" in rangs else "sens"
                avant = rangs["fusion" if schema.recherche == "fusion" else sens]
                calcul = sum(
                    1 / (schema.constante + r) for r in (avant, rangs["reranker"])
                )
                assert calcul == pytest.approx(note["score"], abs=1e-4)
