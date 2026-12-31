from ragwright.decoupage.decouper import habiller
from ragwright.decoupage.jetons import Jetons
from ragwright.decoupage.modele import Contexte, ecrire_passage
from ragwright.decoupage.tableaux import Tableaux
from ragwright.documents.modele import Bloc, Document, SorteBloc
from ragwright.essais.parent import Ligne, choisir
from ragwright.mesure.lecture import Lecteur, agrandir, lister_unites
from ragwright.mesure.mesurer import Etat, PassageIndexe, mesurer_question
from ragwright.questions.modele import Preuve, Question, Zone

PARTIES = ["un deux", "trois quatre", "cinq six", "# Titre", "sept huit", "neuf dix"]
TEXTE = "\n\n".join(PARTIES)


def _zone(partie):
    debut = TEXTE.index(partie)
    return Zone(debut, debut + len(partie))


def _compter(texte):
    """Un token par mot."""
    return [
        i
        for i, c in enumerate(texte)
        if c.strip() and (i == 0 or texte[i - 1].isspace())
    ]


DOCUMENT = Document(
    "d",
    "D",
    TEXTE,
    tuple(
        Bloc(
            SorteBloc.TITRE if p.startswith("#") else SorteBloc.PARAGRAPHE,
            _zone(p).debut,
            _zone(p).fin,
        )
        for p in PARTIES
    ),
    (),
)
JETONS = Jetons(TEXTE, _compter)
UNITES = lister_unites(DOCUMENT)


def _lire(zone):
    return TEXTE[zone.debut : zone.fin]


def test_agrandir_des_deux_cotes():
    grande = agrandir(_zone("trois quatre"), UNITES, JETONS, 6)
    assert _lire(grande) == "un deux\n\ntrois quatre\n\ncinq six"


def test_une_lecture_ne_finit_pas_par_un_titre():
    grande = agrandir(_zone("cinq six"), UNITES, JETONS, 4)
    assert not _lire(grande).endswith("Titre")


def test_un_passage_deja_grand_ne_change_pas():
    zone = Zone(0, len(TEXTE))
    assert agrandir(zone, UNITES, JETONS, 2) == zone


def _creer_lecteur(taille, premiers=0):
    passages = []
    for unite in UNITES:
        passage = habiller(DOCUMENT, unite.zone, Contexte.NOM, Tableaux.TEL_QUEL)
        ecrit = ecrire_passage(DOCUMENT, passage)
        passages.append(PassageIndexe(passage, ecrit, _compter(ecrit.texte)))
    return Lecteur(
        {"d": DOCUMENT},
        {"d": JETONS},
        passages,
        lambda _, z: habiller(DOCUMENT, z, Contexte.NOM, Tableaux.TEL_QUEL),
        _compter,
        taille,
        premiers,
    )


def test_un_texte_deja_lu_n_est_pas_compte_deux_fois():
    lectures = _creer_lecteur(6).lire([(1, 1.0), (0, 0.9), (2, 0.8), (4, 0.7)])
    # Les passages 0 et 2 sont déjà dans la première lecture
    assert [rang for _, rang in lectures] == [0, 3]
    assert lectures[0][0].cout == 7
    # Tout le document est lu une fois : le nom, puis douze mots
    assert sum(lecture.cout for lecture, _ in lectures) == 13


def test_seul_le_premier_passage_est_agrandi():
    lecteur = _creer_lecteur(4, premiers=1)
    lectures = lecteur.lire([(0, 1.0), (5, 0.9)])
    textes = [lecture.ecrit.texte for lecture, _ in lectures]
    assert textes == ["D\n\nun deux\n\ntrois quatre", "D\n\nneuf dix"]


def test_le_contexte_voisin_est_retrouve():
    question = Question(
        "q", "texte", None, "?", (Preuve("d", _zone("cinq six"), (_zone("un deux"),)),)
    )
    lecteur = _creer_lecteur(6)
    seul = mesurer_question(question, lecteur.passages, [(k, 0.0) for k in (2, 1, 0)])
    assert seul.etat is Etat.TITRE_PERDU
    lectures = lecteur.lire([(1, 1.0)])
    grand = mesurer_question(question, [lectures[0][0]], [(0, 1.0)])
    assert grand.etat is Etat.TROUVEE


def test_a_egalite_la_lecture_la_plus_courte_gagne():
    def ligne(recherche, lecture, trouvees):
        return Ligne(
            corpus="c",
            recherche=recherche,
            lecture=lecture,
            essai=1,
            questions=9,
            trouvees={1000: trouvees},
        )

    lignes = [
        ligne(512, 0, 9),
        ligne(512, 768, 7),
        ligne(256, 512, 7),
        ligne(512, 512, 7),
        ligne(256, 1000, 6),
    ]
    assert choisir(lignes) == ((512, 512, 0), 7)
