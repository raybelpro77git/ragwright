from types import SimpleNamespace

from ragwright.decoupage.modele import Contexte, Strategie
from ragwright.decoupage.tableaux import Tableaux
from ragwright.essais.plan import lister_plan


def noter(configuration):
    """Faux résultat : par titres, puis récursif, et 512 plutôt que 256."""
    note = {"titres": 20, "recursif": 10, "fixe": 0}[configuration.strategie]
    note += 5 * (configuration.taille == 512)
    note += 2 * (configuration.tableaux is Tableaux.LIGNES)
    return note


def lancer_tout():
    fiches = []
    while restantes := [
        c for c in lister_plan(fiches) if c not in {f.configuration for f in fiches}
    ]:
        note = noter(restantes[0])
        fiches.append(
            SimpleNamespace(
                numero=len(fiches) + 1,
                configuration=restantes[0],
                resultats=SimpleNamespace(trouvees={500: note, 1000: note}),
            )
        )
    return [fiche.configuration for fiche in fiches]


def test_quatorze_essais():
    plan = lancer_tout()
    assert len(plan) == len(set(plan)) == 14


def test_chaque_etape_part_des_deux_meilleurs():
    plan = lancer_tout()
    meilleures = {Strategie.TITRES, Strategie.RECURSIF}
    assert {c.strategie for c in plan[6:10]} == meilleures
    assert {c.tableaux for c in plan[6:10]} == {Tableaux.ENTETES, Tableaux.LIGNES}
    assert all(c.contexte is Contexte.NOM for c in plan[10:12])
    assert plan[10].tableaux is Tableaux.LIGNES
    assert [c.taille for c in plan[12:]] == [1024, 1024]


def test_seules_les_etapes_connues_sont_donnees():
    assert len(lister_plan([])) == 6
