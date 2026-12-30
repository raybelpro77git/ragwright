import numpy as np

from ragwright.essais.recherche import (
    FUSIONS,
    MOTS,
    REFERENCE,
    RERANKERS,
    Methode,
    Resultat,
    choisir,
    est_retenue,
    lister_methodes,
)
from ragwright.mesure.methodes import Recherche, Reranker


def noter(rcp, pdf, a_500=0):
    """Résultat où les premières questions de chaque groupe sont trouvées."""
    trouvees = {
        nom: np.array([1] * nombre + [0] * (total - nombre))
        for nom, nombre, total in (("rcp", rcp, 152), ("pdf", pdf, 80))
    }
    return Resultat(trouvees, a_500)


def preparer(**autres):
    methodes = [REFERENCE, MOTS, *FUSIONS, *RERANKERS]
    noms = ["reference", "mots", "fusion", "racines", "qwen", "bge"]
    base = noter(129, 72)
    return {m: autres.get(n, base) for m, n in zip(methodes, noms, strict=True)}


def test_sixieme_essai_choisi_par_les_resultats():
    assert len(lister_methodes({})) == 6
    resultats = preparer(racines=noter(131, 73), bge=noter(140, 74))
    assert lister_methodes(resultats)[-1] == Methode(
        Recherche.FUSION, True, Reranker.BGE
    )


def test_egalite_departagee_a_500_tokens():
    resultats = preparer(qwen=noter(135, 74, 90), bge=noter(135, 74, 95))
    assert lister_methodes(resultats)[-1].reranker is Reranker.BGE


def test_groupe_en_baisse_refuse():
    resultats = preparer(qwen=noter(145, 71), bge=noter(140, 72))
    qwen, bge = RERANKERS
    assert not est_retenue(qwen, resultats)
    assert est_retenue(bge, resultats)


def test_plus_simple_gardee_si_trop_proche():
    resultats = preparer(fusion=noter(140, 74), qwen=noter(141, 74))
    assert choisir(resultats) == FUSIONS[0]
    resultats = preparer(fusion=noter(140, 74), qwen=noter(150, 76))
    assert choisir(resultats) == RERANKERS[0]


def test_harrier_garde_si_rien_ne_passe():
    assert choisir(preparer(mots=noter(100, 60))) == REFERENCE
