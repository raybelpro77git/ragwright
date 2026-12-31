from ragwright.documents.modele import Bloc, Document, SorteBloc, Titre
from ragwright.documents.niveaux import (
    Aspect,
    _chercher_taille,
    _decrire,
    changer_niveaux,
    deduire_niveaux,
)
from ragwright.essais.titres import calculer_ecart
from ragwright.mesure.mesurer import Etat


def test_un_petit_titre_va_sous_le_dernier_plus_grand():
    aspects = [Aspect(t) for t in (24, 14, 9, 9, 14, 24.3)]
    assert deduire_niveaux(aspects) == [1, 2, 3, 3, 2, 1]


def test_a_la_meme_taille_le_numero_et_la_puce_decident():
    textes = ["3.1. GPIO", "3.1.4. Registers", "CTRL Register", "3.2. SPI"]
    assert deduire_niveaux([_decrire(t, 12) for t in textes]) == [1, 2, 3, 1]
    assert deduire_niveaux([_decrire(t, 9) for t in ("Vol", "■ Limites")]) == [1, 2]


def test_une_annexe_n_est_pas_dans_le_dernier_chapitre():
    textes = ["4. Applications", "A. Availability"]
    assert deduire_niveaux([_decrire(t, 24) for t in textes]) == [1, 1]


def test_un_titre_introuvable_ne_change_pas_les_autres():
    assert deduire_niveaux([Aspect(24), None, Aspect(9)]) == [1, None, 2]


def test_le_titre_est_plus_grand_que_sa_citation():
    mots = [("le", 9), ("vol", 9), ("vol", 14)]
    assert _chercher_taille(mots, ["vol"]) == 14
    assert _chercher_taille(mots, ["incendie"]) is None


def test_seules_les_zones_des_titres_changent():
    texte = "# Vol\n\n# Limites\n\nTexte"
    document = Document(
        "d",
        "D",
        texte,
        (Bloc(SorteBloc.TITRE, 0, 5, 1), Bloc(SorteBloc.TITRE, 7, 16, 1)),
        (Titre("Vol", 1, 0, 7), Titre("Limites", 1, 7, len(texte))),
    )
    corrige = changer_niveaux(document, [1, 2])
    assert corrige.texte == texte
    assert [t.texte for t in corrige.trouver_titres(20)] == ["Vol", "Limites"]
    assert [t.texte for t in document.trouver_titres(20)] == ["Limites"]


def test_ecart_entre_deux_lectures():
    avant = {"q1": Etat.TITRE_PERDU, "q2": Etat.TROUVEE, "q3": Etat.TITRE_PERDU}
    apres = {"q1": Etat.TROUVEE, "q2": Etat.TROUVEE, "q3": Etat.TITRE_PERDU}
    ecart = calculer_ecart(avant, apres)
    assert ecart.recuperees == ["q1"]
    assert ecart.perdues == []
    assert ecart.part > 0.5
