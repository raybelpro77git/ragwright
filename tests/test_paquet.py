from importlib.metadata import version

import ragwright


def test_paquet_installe():
    # La docstring prouve que l'on importe bien notre paquet, et pas un dossier vide
    assert ragwright.__doc__
    # La version est lue dans le paquet installé : elle manque si uv ne l'a pas installé
    assert version("ragwright")
