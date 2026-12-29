import pytest

from ragwright.documents.modele import Bloc, Document, SorteBloc, Titre

TEXTE = "Posologie\n\nEnfant\n\n50 mg/kg/jour\n\nAdulte\n\n3 g par jour"


def creer_document(texte=TEXTE, blocs=(), titres=()):
    return Document("doc-1", "Exemple", texte, tuple(blocs), tuple(titres))


@pytest.fixture
def document():
    # « Posologie » couvre tout, « Enfant » s'arrête où commence « Adulte »
    adulte = TEXTE.index("Adulte")
    return creer_document(
        blocs=[Bloc(SorteBloc.PARAGRAPHE, 19, 32)],
        titres=[
            Titre("Posologie", 1, 0, len(TEXTE)),
            Titre("Enfant", 2, TEXTE.index("Enfant"), adulte),
            Titre("Adulte", 2, adulte, len(TEXTE)),
        ],
    )


def noms_des_titres(document, extrait):
    position = document.texte.index(extrait)
    return [titre.texte for titre in document.trouver_titres(position)]


def test_position_redonne_le_texte_exact(document):
    bloc = document.blocs[0]
    assert document.texte[bloc.debut : bloc.fin] == "50 mg/kg/jour"


def test_titres_du_plus_general_au_plus_precis(document):
    assert noms_des_titres(document, "50 mg") == ["Posologie", "Enfant"]


def test_zone_fermee_par_le_titre_suivant(document):
    assert noms_des_titres(document, "3 g") == ["Posologie", "Adulte"]
    # Le premier caractère d'un titre appartient déjà à sa zone
    assert noms_des_titres(document, "Adulte") == ["Posologie", "Adulte"]


def test_aucun_titre():
    assert creer_document().trouver_titres(0) == []


def test_empreinte_change_avec_un_seul_caractere():
    assert creer_document().empreinte == creer_document().empreinte
    modifie = creer_document(texte=TEXTE.replace("50", "60"))
    assert modifie.empreinte != creer_document().empreinte


@pytest.mark.parametrize(
    ("debut", "fin"),
    [(-1, 5), (5, 5), (8, 3), (0, len(TEXTE) + 1)],
    ids=["negative", "vide", "inversee", "trop_loin"],
)
def test_position_impossible_refusee(debut, fin):
    with pytest.raises(ValueError, match="doc-1"):
        creer_document(blocs=[Bloc(SorteBloc.PARAGRAPHE, debut, fin)])
    with pytest.raises(ValueError, match="doc-1"):
        creer_document(titres=[Titre("Enfant", 1, debut, fin)])
