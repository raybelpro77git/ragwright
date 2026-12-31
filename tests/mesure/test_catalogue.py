"""Un modèle dangereux ou trop grand est refusé avant d'être téléchargé."""

from dataclasses import replace

import numpy as np
import pytest

from ragwright.mesure.catalogue import (
    PASSAGES_FACILES,
    QUESTION_FACILE,
    Carte,
    Depot,
    essayer,
    juger,
    lister_utiles,
    nettoyer_nom,
)
from ragwright.mesure.modeles import (
    HARRIER,
    ajouter_modele,
    lire_modeles,
    trouver_modele,
    verifier_taille,
)

CARTE = Carte(nom="Carte", totale=8_000_000_000, libre=7_000_000_000)
MODULES = [
    {"path": "", "type": "sentence_transformers.models.Transformer"},
    {"path": "1_Pooling", "type": "sentence_transformers.models.Pooling"},
]
SAIN = Depot(
    nom="auteur/modele",
    version="abc",
    licence="apache-2.0",
    accord=False,
    fichiers={
        "config.json": 1000,
        "modules.json": 300,
        "tokenizer.json": 5000,
        "model.safetensors": 1_200_000_000,
        "1_Pooling/config.json": 200,
        "onnx/model.onnx": 9_000_000_000,
        "README.md": 9000,
        "code.py": 10,
    },
    reglages={
        "config.json": {"max_position_embeddings": 32768},
        "modules.json": MODULES,
        "config_sentence_transformers.json": {
            "prompts": {"query": "Instruct: chercher\nQuery:", "document": ""}
        },
    },
)


def changer(**reglages):
    return replace(SAIN, reglages=SAIN.reglages | reglages)


def test_un_modele_sain_est_accepte():
    examen = juger(SAIN, CARTE)
    assert (examen.refus, examen.avertissements) == ([], [])
    assert examen.texte_question.startswith("Instruct")
    assert examen.modele.consigne_question == "query"
    assert examen.modele.longueur == 32768
    assert examen.modele.poids == 1_200_000_000


def test_seuls_les_fichiers_utiles_sont_telecharges():
    assert set(lister_utiles(SAIN)) == {
        "config.json",
        "modules.json",
        "tokenizer.json",
        "model.safetensors",
        "1_Pooling/config.json",
    }


@pytest.mark.parametrize(
    ("depot", "mot"),
    [
        (changer(**{"config.json": {"auto_map": {"AutoModel": "x.Y"}}}), "code"),
        (changer(**{"modules.json": [{"path": "", "type": "custom_st.T"}]}), "code"),
        (replace(SAIN, reglages={"config.json": {}}), "sentence-transformers"),
        (
            replace(SAIN, fichiers={"config.json": 1, "pytorch_model.bin": 9}),
            "safetensors",
        ),
        (
            replace(SAIN, fichiers=SAIN.fichiers | {"1_Pooling/pytorch_model.bin": 9}),
            "safetensors",
        ),
        (
            replace(SAIN, fichiers=SAIN.fichiers | {"model.safetensors": 7 * 10**9}),
            "trop grand",
        ),
        (replace(SAIN, accord=True), "conditions"),
    ],
)
def test_un_modele_a_risque_est_refuse(depot, mot):
    refus = juger(depot, CARTE).refus
    assert len(refus) == 1
    assert mot in refus[0]


def test_une_copie_au_vieux_format_ne_gene_pas():
    fichiers = SAIN.fichiers | {"pytorch_model.bin": 9}
    depot = replace(SAIN, fichiers=fichiers)
    assert juger(depot, CARTE).refus == []
    assert "pytorch_model.bin" not in lister_utiles(depot)


@pytest.mark.parametrize(
    ("licence", "mot"),
    [("cc-by-nc-4.0", "commercial"), ("", "Lis sa licence"), ("gemma", "Lis sa")],
)
def test_la_licence_est_signalee(licence, mot):
    (avertissement,) = juger(replace(SAIN, licence=licence), CARTE).avertissements
    assert mot in avertissement


@pytest.mark.parametrize(
    "texte",
    [
        "Qwen/Qwen3-Embedding-0.6B",
        " https://huggingface.co/Qwen/Qwen3-Embedding-0.6B/tree/main ",
    ],
)
def test_le_nom_ou_l_adresse_marchent(texte):
    assert nettoyer_nom(texte) == "Qwen/Qwen3-Embedding-0.6B"


@pytest.mark.parametrize("texte", ["", "modele", "https://ailleurs.fr/a/b", "a b/c"])
def test_un_faux_nom_est_refuse(texte):
    with pytest.raises(ValueError, match="Écris un nom"):
        nettoyer_nom(texte)


def creer_faux(bon):
    """Faux modèle, qui réussit ou rate l'exemple facile."""

    def vectoriser(textes, consigne):
        voulu = PASSAGES_FACILES[1 if bon else 2]
        proches = [t in (QUESTION_FACILE, voulu) for t in textes]
        return np.array([[1.0, 0.0] if p else [0.0, 1.0] for p in proches])

    return lambda modele: vectoriser


def test_un_modele_qui_ne_marche_pas_n_est_pas_ajoute():
    modele = juger(SAIN, CARTE).modele
    assert essayer(modele, creer_faux(True)).ajoute
    with pytest.raises(ValueError, match="très facile"):
        essayer(modele, creer_faux(False))


def test_la_liste_garde_la_version_exacte(tmp_path):
    modele = juger(SAIN, CARTE).modele
    assert lire_modeles(tmp_path) == [HARRIER]
    ajouter_modele(tmp_path, modele)
    assert lire_modeles(tmp_path) == [HARRIER, modele]
    assert trouver_modele(tmp_path, "auteur/modele").version == "abc"
    with pytest.raises(ValueError, match="déjà"):
        ajouter_modele(tmp_path, modele)
    with pytest.raises(ValueError, match="n'a pas été ajouté"):
        trouver_modele(tmp_path, "autre/modele")


def test_un_passage_trop_long_pour_le_modele_est_refuse():
    court = HARRIER.model_copy(update={"longueur": 512})
    verifier_taille(court, 256)
    with pytest.raises(ValueError, match="plus petite"):
        verifier_taille(court, 512)
