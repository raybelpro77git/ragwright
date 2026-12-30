from ragwright.documents.modele import SorteBloc
from ragwright.documents.pdf import Morceau, assembler
from ragwright.questions.tirer import tirer_endroits

LONG = "Le chiffre d'affaires du groupe augmente. " * 5


def creer_document(nombre=8):
    morceaux = [Morceau(SorteBloc.TITRE, ["Bilan"], 1, 1)]
    morceaux += [
        Morceau(SorteBloc.PARAGRAPHE, [f"{i} {LONG}"], i) for i in range(1, nombre + 1)
    ]
    morceaux.append(Morceau(SorteBloc.PARAGRAPHE, ["Trop court."], 9))
    return assembler("d", "Document", morceaux)


def test_blocs_partages_entre_les_lots():
    endroits = tirer_endroits(creer_document(), 1)
    travail = {e.bloc for e in endroits if e.lot == "travail"}
    caches = {e.bloc for e in endroits if e.lot == "cache"}
    assert len(travail) == len(caches) == 4
    assert not travail & caches


def test_titres_et_textes_courts_ignores():
    document = creer_document()
    blocs = {e.bloc for e in tirer_endroits(document, 1)}
    assert blocs == set(range(1, 9))


def test_meme_graine_meme_tirage():
    document = creer_document()
    assert tirer_endroits(document, 1) == tirer_endroits(document, 1)
    assert tirer_endroits(document, 1) != tirer_endroits(document, 2)
