from ragwright.agent.boucle import nommer_fil


def test_chaque_projet_a_sa_propre_memoire():
    assert nommer_fil("finance", "auto-1") == "auto-1"
    assert nommer_fil("habitation", "auto-1") == "habitation/auto-1"
