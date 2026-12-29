import pytest

from ragwright.documents.rcp import construire_document
from ragwright.questions.modele import Zone
from ragwright.questions.proposer import (
    etendre_reponse,
    proposer_preuves,
    trouver_contextes,
    trouver_extraits,
)

TEXTE_POSOLOGIE = """## Posologie

### Enfant

Peser l'enfant. Donner 50 mg/kg par jour. Ne pas dépasser 3 g.

### Insuffisance rénale

Adapter la dose :

- clairance de 30 à 60 :
  - dose maximale de 5 mg,
- clairance sous 30 : arrêter."""

TEXTE_INTERACTIONS = """Associations déconseillées

+ Lithium

Risque de surdosage.

Affections cardiaques
Dose : 5 mg | Effet : lithium augmenté"""


@pytest.fixture
def document():
    commun = {"code_cis": "1", "molecule": "A", "denomination": "B"}
    return construire_document(
        [
            {**commun, "numero": "4.2", "titre": "Posologie", "texte": TEXTE_POSOLOGIE},
            {
                **commun,
                "numero": "4.5",
                "titre": "Interactions",
                "texte": TEXTE_INTERACTIONS,
            },
        ]
    )


def lire(document, zone):
    return document.texte[zone.debut : zone.fin]


def etendre(document, extrait):
    return etendre_reponse(document, document.texte.index(extrait))


def lire_contextes(document, extrait):
    zones = trouver_contextes(document, etendre(document, extrait))
    return [lire(document, zone) for zone in zones]


@pytest.mark.parametrize(("debut", "fin"), [(5, 5), (8, 2), (-1, 4)])
def test_zone_impossible_refusee(debut, fin):
    with pytest.raises(ValueError, match="Zone impossible"):
        Zone(debut, fin)


def test_extrait_cherche_seulement_dans_sa_section(document):
    positions = trouver_extraits(document, "4.5", "5 mg")
    assert positions == [document.texte.rindex("5 mg")]


def test_section_absente(document):
    with pytest.raises(ValueError, match="4.8"):
        trouver_extraits(document, "4.8", "5 mg")


@pytest.mark.parametrize(
    ("extrait", "attendu"),
    [
        ("50 mg/kg", "Donner 50 mg/kg par jour."),
        ("Peser", "Peser l'enfant."),
        ("dose maximale", "- dose maximale de 5 mg,"),
        ("lithium augmenté", "Dose : 5 mg | Effet : lithium augmenté"),
        # La réponse est dans le texte qui suit le titre
        ("+ Lithium", "Risque de surdosage."),
    ],
    ids=["phrase", "premiere_phrase", "liste", "tableau", "titre"],
)
def test_etendre_reponse(document, extrait, attendu):
    assert lire(document, etendre(document, extrait)) == attendu


def test_contextes_d_une_phrase(document):
    assert lire_contextes(document, "50 mg/kg") == ["## Posologie", "### Enfant"]


def test_contextes_d_un_element_de_liste(document):
    assert lire_contextes(document, "dose maximale") == [
        "## Posologie",
        "### Insuffisance rénale",
        "Adapter la dose :",
        "- clairance de 30 à 60 :",
    ]


def test_contextes_d_une_ligne_de_tableau(document):
    contextes = lire_contextes(document, "lithium augmenté")
    assert contextes[-1] == "Affections cardiaques"


def test_proposition_sans_doute(document):
    attendus = [{"id_section": "1-4.2", "extrait": "50 mg/kg"}]
    (proposition,) = proposer_preuves(attendus, {"1": document})
    assert proposition.doutes == ()
    assert proposition.preuve.document == "1"


def test_extrait_repete_signale(document):
    attendus = [{"id_section": "1-4.2", "extrait": "clairance"}]
    propositions = proposer_preuves(attendus, {"1": document})
    assert [p.doutes for p in propositions] == [("extrait répété",)] * 2


def test_deux_extraits_de_la_meme_phrase_donnent_une_preuve(document):
    attendus = [
        {"id_section": "1-4.2", "extrait": "50 mg/kg"},
        {"id_section": "1-4.2", "extrait": "par jour"},
    ]
    assert len(proposer_preuves(attendus, {"1": document})) == 1


def test_titre_signale(document):
    attendus = [{"id_section": "1-4.5", "extrait": "+ Lithium"}]
    (proposition,) = proposer_preuves(attendus, {"1": document})
    assert proposition.doutes == ("extrait dans un titre",)
