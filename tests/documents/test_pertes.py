from pathlib import Path

from ragwright.documents.modele import Bloc, Document, SorteBloc
from ragwright.documents.pdf import lire_pdf
from ragwright.documents.pertes import chercher_pertes

EXEMPLE = Path(__file__).parent / "exemple.pdf"


def lister_mots(document):
    return {mot for perte in chercher_pertes(EXEMPLE, document) for mot in perte.mots}


def test_mots_supprimes():
    document, _ = lire_pdf(EXEMPLE, "exemple", "Exemple")
    avant = lister_mots(document)
    # On retire un bloc : ses mots doivent être signalés
    bloc = next(b for b in document.blocs if b.sorte is SorteBloc.TABLEAU)
    restes = tuple(b for b in document.blocs if b != bloc)
    ampute = Document("e", "E", document.texte, restes, document.titres)
    assert lister_mots(ampute) > avant


def test_document_vide():
    bloc = Bloc(SorteBloc.PARAGRAPHE, 0, 1, page=1, page_fin=1)
    pertes = chercher_pertes(EXEMPLE, Document("e", "E", "x", (bloc,), ()))
    assert all(len(perte.mots) == perte.total for perte in pertes)
