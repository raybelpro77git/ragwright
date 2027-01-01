from ragwright.decoupage.modele import Passage, ecrire_passage
from ragwright.mesure.mesurer import PassageIndexe
from ragwright.questions.modele import Preuve, Question, Zone
from ragwright.reponses.passages import choisir_passages


def indexer(document, tokeniseur, debut, fin, nouveaux=None):
    passage = Passage(document.identifiant, (Zone(debut, fin),))
    ecrit = ecrire_passage(document, passage)
    return PassageIndexe(passage, ecrit, tokeniseur(ecrit.texte), nouveaux)


def poser(document, texte):
    debut = document.texte.index(texte)
    preuve = Preuve(document.identifiant, Zone(debut, debut + len(texte)))
    return Question("q1", "t", None, "Combien ?", (preuve,))


def classer(passages):
    return [(i, 1.0) for i in range(len(passages))]


def test_le_dernier_passage_est_coupe_a_la_fin_d_une_phrase(document, tokeniseur):
    debut = document.texte.index("Donner 50 mg")
    fin = document.texte.index("100 mg.") + len("100 mg.")
    passage = indexer(document, tokeniseur, debut, fin)
    question = poser(document, "Donner 50 mg par jour.")
    titre = len(tokeniseur(document.nom))
    # Cinq mots, puis le début de la phrase suivante
    (lu,) = choisir_passages(question, [passage], classer([1]), titre + 7)
    assert lu.texte.endswith("Donner 50 mg par jour.")
    assert lu.zones == [(debut, debut + len("Donner 50 mg par jour."))]
    assert lu.preuve


def test_une_preuve_coupee_n_est_pas_lue(document, tokeniseur):
    debut = document.texte.index("Donner 50 mg")
    fin = document.texte.index("100 mg.") + len("100 mg.")
    passage = indexer(document, tokeniseur, debut, fin)
    question = poser(document, "Ne pas dépasser 100 mg.")
    titre = len(tokeniseur(document.nom))
    (lu,) = choisir_passages(question, [passage], classer([1]), titre + 7)
    assert not lu.preuve
    (lu,) = choisir_passages(question, [passage], classer([1]), titre + 10)
    assert lu.preuve


def test_un_titre_seul_n_est_pas_donne(document, tokeniseur):
    debut = document.texte.index("Donner 50 mg")
    passage = indexer(document, tokeniseur, debut, debut + 22)
    question = poser(document, "Donner 50 mg par jour.")
    titre = len(tokeniseur(document.nom))
    assert choisir_passages(question, [passage], classer([1]), titre + 2) == []


def test_une_lecture_reunie_remplace_les_precedentes(document, tokeniseur):
    debut = document.texte.index("Donner 50 mg")
    fin = document.texte.index("100 mg.") + len("100 mg.")
    petit = indexer(document, tokeniseur, debut, debut + 22)
    grand = indexer(document, tokeniseur, debut, fin, nouveaux=5)
    question = poser(document, "Ne pas dépasser 100 mg.")
    passages = [petit, grand]
    (lu,) = choisir_passages(question, passages, classer(passages), 1000)
    assert lu.zones == [(debut, fin)]
    assert lu.preuve
    # Sans la place pour tout le texte en plus, seule la première lecture reste
    (lu,) = choisir_passages(question, passages, classer(passages), petit.cout + 4)
    assert lu.zones == [(debut, debut + 22)]
