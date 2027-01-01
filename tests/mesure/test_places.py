"""Le MRR et les premiers passages, sur des cas calculés à la main."""

import pytest

from ragwright.mesure.places import calculer_mrr, compter_premiers


def test_le_mrr_est_la_moyenne_des_inverses():
    # 1 + 1/2 + 1/4 + 0, sur quatre questions
    assert calculer_mrr([1, 2, 4, None]) == pytest.approx(0.4375)


def test_le_mrr_va_de_zero_a_un():
    assert calculer_mrr([1, 1, 1]) == 1
    assert calculer_mrr([None, None]) == 0


def test_sans_question_il_n_y_a_pas_de_mrr():
    with pytest.raises(ValueError, match="au moins une question"):
        calculer_mrr([])


def test_une_preuve_absente_n_est_jamais_dans_les_premiers():
    assert compter_premiers([1, 3, 5, 6, None]) == {1: 1, 3: 2, 5: 3}
