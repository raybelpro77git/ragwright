import json

import pytest

from ragwright.documents.modele import SorteBloc
from ragwright.documents.rcp import (
    calculer_zones,
    classer_bloc,
    construire_document,
    lire_rcp,
)


def creer_section(numero, titre, texte, code="1"):
    return {
        "code_cis": code,
        "molecule": "IBUPROFÈNE",
        "denomination": "SPIFEN 400 mg",
        "numero": numero,
        "titre": titre,
        "texte": texte,
    }


SECTIONS = [
    creer_section(
        "4.2",
        "Posologie",
        "## Posologie\n\n### Migraine\n\n1 comprimé.\n\nSujets âgés\n\nPrudence.",
    ),
    creer_section(
        "4.3", "Contre-indications", "Ne pas utiliser :\n\n- ulcère,\n- lupus."
    ),
]


@pytest.mark.parametrize(
    ("texte", "attendu"),
    [
        ("# 4.2 Posologie", (SorteBloc.TITRE, 1)),
        # Note réelle sous un tableau du RCP de l'atorvastatine
        (
            "# Voir rubriques 4.4 et 4.5 pour la pertinence clinique.",
            (SorteBloc.PARAGRAPHE, None),
        ),
        ("## Posologie", (SorteBloc.TITRE, 2)),
        ("### Migraine", (SorteBloc.TITRE, 3)),
        ("Troubles cardiaques", (SorteBloc.TITRE, 4)),
        ("+ Lithium", (SorteBloc.TITRE, 5)),
        ("Prudence.", (SorteBloc.PARAGRAPHE, None)),
        ("Contre-indiqué dans les cas suivants :", (SorteBloc.PARAGRAPHE, None)),
        ("Rare : céphalées", (SorteBloc.PARAGRAPHE, None)),
        ("50 mg par jour", (SorteBloc.PARAGRAPHE, None)),
        ("A" * 121, (SorteBloc.PARAGRAPHE, None)),
        ("- ulcère,\n- lupus.", (SorteBloc.LISTE, None)),
        ("Âge : 6 ans | Dose : 5 mg", (SorteBloc.TABLEAU, None)),
    ],
)
def test_classer_bloc(texte, attendu):
    assert classer_bloc(texte) == attendu


def test_zone_fermee_par_un_titre_de_meme_niveau_ou_plus_general():
    titres = [("4.2", 1, 0), ("Enfant", 3, 10), ("Adulte", 3, 20), ("4.3", 1, 30)]
    zones = calculer_zones(titres, fin_texte=50)
    assert [(z.debut, z.fin) for z in zones] == [(0, 30), (10, 20), (20, 30), (30, 50)]


def test_zone_pas_fermee_par_un_titre_plus_precis():
    zones = calculer_zones([("Adulte", 2, 0), ("Migraine", 3, 10)], fin_texte=40)
    assert zones[0].fin == 40


def test_blocs_couvrent_tout_le_texte():
    document = construire_document(SECTIONS)
    morceaux = [document.texte[b.debut : b.fin] for b in document.blocs]
    assert "\n\n".join(morceaux) == document.texte


def test_titres_d_une_dose():
    document = construire_document(SECTIONS)
    position = document.texte.index("1 comprimé")
    noms = [titre.texte for titre in document.trouver_titres(position)]
    assert noms == ["4.2 Posologie", "Posologie", "Migraine"]


def test_section_ferme_tous_les_titres_de_la_precedente():
    document = construire_document(SECTIONS)
    position = document.texte.index("- ulcère")
    noms = [titre.texte for titre in document.trouver_titres(position)]
    assert noms == ["4.3 Contre-indications"]


def test_lire_rcp_regroupe_par_medicament(tmp_path):
    fichier = tmp_path / "rcp.jsonl"
    lignes = [*SECTIONS, creer_section("4.2", "Posologie", "3 g par jour.", code="2")]
    fichier.write_text(
        "\n".join(json.dumps(ligne, ensure_ascii=False) for ligne in lignes),
        encoding="utf-8",
    )
    documents = lire_rcp(fichier)
    assert [document.identifiant for document in documents] == ["1", "2"]
    assert documents[0].nom == "IBUPROFÈNE – SPIFEN 400 mg"
