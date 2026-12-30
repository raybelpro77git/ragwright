import pytest

from ragwright.decoupage.decouper import decouper_document
from ragwright.decoupage.jetons import Jetons
from ragwright.decoupage.modele import Contexte, Strategie, ecrire_passage
from ragwright.decoupage.tableaux import (
    Reecriture,
    Tableaux,
    deplacer_question,
    nommer_colonnes,
)
from ragwright.documents.modele import Bloc, Document, SorteBloc, Titre
from ragwright.questions.modele import Preuve, Question, Zone

TITRE = "# Tensions"
TABLEAU = """| Symbol | Voltage |  |
|  | Min | Max |
| VIN | −0.5 | 6.0 |
| VOUT |  | 3.6 |"""
FIN = "Fin du document."
TEXTE = f"{TITRE}\n\n{TABLEAU}\n\n{FIN}"


def situer(texte, morceau):
    debut = texte.index(morceau)
    return Zone(debut, debut + len(morceau))


def creer_document(lignes_entete=2, tableau=TABLEAU):
    texte = TEXTE.replace(TABLEAU, tableau)
    zones = [situer(texte, morceau) for morceau in (TITRE, tableau, FIN)]
    sortes = (SorteBloc.TITRE, SorteBloc.TABLEAU, SorteBloc.PARAGRAPHE)
    return Document(
        identifiant="d",
        nom="Carte",
        texte=texte,
        blocs=tuple(
            Bloc(
                sorte,
                zone.debut,
                zone.fin,
                lignes_entete=lignes_entete if sorte is SorteBloc.TABLEAU else 0,
            )
            for sorte, zone in zip(sortes, zones, strict=True)
        ),
        titres=(Titre("Tensions", 1, 0, len(texte)),),
    )


def test_nommer_colonnes():
    entetes = [["Symbol", "Voltage", ""], ["", "Min", "Max"]]
    assert nommer_colonnes(entetes) == ["Symbol", "Voltage Min", "Voltage Max"]


def test_lignes_reecrites():
    document = Reecriture(creer_document()).document
    assert document.texte == (
        "# Tensions\n\n"
        "Symbol: VIN; Voltage Min: −0.5; Voltage Max: 6.0\n"
        "Symbol: VOUT; Voltage Max: 3.6\n\n"
        "Fin du document."
    )
    morceaux = [document.texte[b.debut : b.fin] for b in document.blocs]
    assert morceaux[0] == TITRE and morceaux[2] == FIN
    assert morceaux[1].startswith("Symbol: VIN") and morceaux[1].endswith("3.6")
    assert document.titres[0].fin == len(document.texte)


@pytest.mark.parametrize(
    ("entete", "tableau"),
    [
        (0, TABLEAU),  # pas d'en-tête : rien à répéter
        (4, TABLEAU),  # seulement un en-tête : aucune ligne à réécrire
        (1, "| A | B |\n| 1 | 2 | 3 |"),  # colonnes pas sûres
    ],
)
def test_tableau_garde(entete, tableau):
    document = creer_document(entete, tableau)
    assert Reecriture(document).document == document


def test_preuve_deplacee():
    document = creer_document()
    entete = situer(TEXTE, "\n".join(TABLEAU.split("\n")[:2]))
    preuve = Preuve(
        "d", situer(TEXTE, "| VOUT |  | 3.6 |"), (entete, situer(TEXTE, TITRE))
    )
    question = Question("p1", "tableau", None, "?", (preuve,))
    reecriture = Reecriture(document)
    nouvelle = deplacer_question(question, {"d": reecriture}, {"d": document})
    (deplacee,) = nouvelle.preuves
    texte = reecriture.document.texte
    ligne = texte[deplacee.reponse.debut : deplacee.reponse.fin]
    assert ligne == "Symbol: VOUT; Voltage Max: 3.6"
    # L'en-tête est maintenant dans la ligne : seul le titre reste à part
    assert [texte[z.debut : z.fin] for z in deplacee.contextes] == [TITRE]


def test_preuve_sur_deux_lignes_refusee():
    document = creer_document()
    preuve = Preuve("d", situer(TEXTE, "6.0 |\n| VOUT"))
    with pytest.raises(ValueError, match="cheval"):
        Reecriture(document).deplacer_preuve(preuve, document)


def decouper(tableaux, taille, tokeniseur):
    document = creer_document()
    passages = decouper_document(
        document,
        Jetons(document.texte, tokeniseur),
        Strategie.RECURSIF,
        taille,
        Contexte.NOM,
        tableaux,
    )
    return [ecrire_passage(document, passage) for passage in passages]


def test_entetes_repetes(tokeniseur):
    sans = decouper(Tableaux.TEL_QUEL, 11, tokeniseur)
    avec = decouper(Tableaux.ENTETES, 11, tokeniseur)
    entete = "\n".join(TABLEAU.split("\n")[:2])
    changes = [b for a, b in zip(sans, avec, strict=True) if a != b]
    assert changes
    for ecrit in changes:
        assert ecrit.texte.startswith(f"Carte\n\n{entete}\n|")
        # Chaque zone recopiée est bien à la place notée
        for zone, place in ecrit.places:
            copie = TEXTE[zone.debut : zone.fin]
            assert ecrit.texte[place : place + len(copie)] == copie


def test_entete_pas_repete_au_debut_du_tableau(tokeniseur):
    (entier,) = decouper(Tableaux.ENTETES, 100, tokeniseur)
    assert entier.texte.count("Symbol") == 1
