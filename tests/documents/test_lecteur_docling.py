import pytest

from ragwright.documents.lecteur_docling import construire
from ragwright.documents.modele import SorteBloc
from ragwright.documents.pdf import TitreAttendu

LARGEURS = [(70, 150), (160, 300), (310, 500)]


class Fiche:
    """Fabrique un faux résultat de Docling, sans installer Docling."""

    def __init__(self):
        self.fiche = {"body": {"children": []}, "texts": [], "tables": []}

    def _ajouter(self, groupe, element, page, gauche, droite):
        renvoi = f"#/{groupe}/{len(self.fiche[groupe])}"
        boite = {"l": gauche, "r": droite, "t": 700, "b": 690}
        self.fiche[groupe].append(
            {
                "self_ref": renvoi,
                "content_layer": "body",
                "prov": [{"page_no": page, "bbox": boite}],
                **element,
            }
        )
        self.fiche["body"]["children"].append({"$ref": renvoi})
        return self

    def texte(self, texte, page=1, label="text", gauche=70, droite=500, **autres):
        element = {"label": label, "text": texte, **autres}
        return self._ajouter("texts", element, page, gauche, droite)

    def titre(self, texte, page=1):
        return self.texte(texte, page, "section_header")

    def tableau(self, rangees, page, entetes=1, label="table"):
        grille = [
            [
                {
                    "text": texte,
                    "column_header": i < entetes,
                    "col_span": 1,
                    "start_col_offset_idx": j,
                    "bbox": {"l": LARGEURS[j][0], "r": LARGEURS[j][1]},
                }
                for j, texte in enumerate(rangee)
            ]
            for i, rangee in enumerate(rangees)
        ]
        donnees = {
            "grid": grille,
            "table_cells": [cellule for ligne in grille for cellule in ligne],
            "num_cols": len(rangees[0]),
        }
        element = {"label": label, "captions": [], "data": donnees}
        return self._ajouter("tables", element, page, 70, 500)

    def lire(self, sommaire=()):
        return construire(self.fiche, list(sommaire), "d", "Document")


def lister_tableaux(document):
    return [
        document.texte[bloc.debut : bloc.fin].split("\n")
        for bloc in document.blocs
        if bloc.sorte is SorteBloc.TABLEAU
    ]


def lister_titres(document):
    return [(titre.niveau, titre.texte) for titre in document.titres]


ENTETE = ["Pin", "Signal", "Description"]


@pytest.mark.parametrize("rappel", [[], [ENTETE]])
def test_tableau_recolle(rappel):
    document = (
        Fiche()
        .tableau([ENTETE, ["1", "GND", "Masse"]], 1)
        .tableau([*rappel, ["2", "VIN", "5 V"]], 2, entetes=len(rappel))
        .lire()
    )
    assert lister_tableaux(document) == [
        ["| Pin | Signal | Description |", "| 1 | GND | Masse |", "| 2 | VIN | 5 V |"]
    ]
    assert document.blocs[0].page_fin == 2


def test_ligne_prise_pour_un_entete():
    # Docling croit que la première ligne de la page suivante est un en-tête
    document = (
        Fiche()
        .tableau([ENTETE, ["1", "GND", "Masse"]], 1)
        .tableau([["Pin", "Pin", "Pin"], ["2", "VIN", "5 V"]], 2, entetes=2)
        .lire()
    )
    assert lister_tableaux(document)[0][1:] == [
        "| 1 | GND | Masse |",
        "| 2 | VIN | 5 V |",
    ]
    assert document.blocs[0].lignes_entete == 1


def test_tableaux_separes_par_un_texte():
    document = (
        Fiche()
        .tableau([ENTETE, ["1", "GND", "Masse"]], 1)
        .texte("Un paragraphe.", 2)
        .tableau([ENTETE, ["1", "VIN", "5 V"]], 2)
        .lire()
    )
    assert len(lister_tableaux(document)) == 2


def test_nouveau_tableau_avec_les_memes_colonnes():
    # Le tableau de 2025 suit celui de 2026 : ce n'est pas sa suite
    document = (
        Fiche()
        .tableau([["2026", "Europe", "Asie"], ["Ventes", "12", "8"]], 1, entetes=0)
        .tableau([["2025", "Europe", "Asie"], ["Ventes", "11", "7"]], 2, entetes=0)
        .lire()
    )
    assert len(lister_tableaux(document)) == 2


def test_case_du_coin_non_signalee():
    fiche = Fiche().tableau([["en M€", "2026", "2025"], ["Ventes", "12", "11"]], 1)
    fiche.fiche["tables"][0]["data"]["grid"][0][0]["column_header"] = False
    assert fiche.lire().blocs[0].lignes_entete == 1


def test_tableau_eparpille():
    # Docling a lu chaque valeur comme un paragraphe : la page est relue
    fiche = Fiche().texte("Avant").texte("Net")
    for valeur in ["2025", "1,5", "-2", "2026", "3,5", "4 %"]:
        fiche.texte(valeur)
    fiche.texte("Après")
    tableau = [["Net", "A", "B"], ["2025", "1,5", "-2"], ["2026", "3,5", "4 %"]]
    pages = []

    def relire(page):
        pages.append(page)
        return Fiche().texte("Avant").tableau(tableau, page).fiche

    document = construire(fiche.fiche, [], "d", "Document", relire)
    assert pages == [1]
    assert len(lister_tableaux(document)[0]) == 3
    assert document.texte.startswith("Avant\n\n| Net | A | B |")
    assert document.texte.endswith("| 4 % |\n\nAprès")


def test_niveaux_de_docling():
    # Sans sommaire, la police vue par Docling donne le niveau
    fiche = Fiche().titre("Bilan").titre("Ventes").titre("Europe")
    for texte, niveau in zip(fiche.fiche["texts"], [1, 2, 3], strict=True):
        texte["level"] = niveau
    assert lister_titres(fiche.lire()) == [(1, "Bilan"), (2, "Ventes"), (3, "Europe")]


def test_note_sous_un_tableau():
    fiche = Fiche().tableau([ENTETE], 1).texte("1 Hors taxes.", label="footnote")
    note = fiche.fiche["body"]["children"].pop()
    fiche.fiche["tables"][0]["footnotes"] = [note]
    assert fiche.lire().texte.endswith("1 Hors taxes.")


def test_cellule_continuee_en_liste():
    document = (
        Fiche()
        .tableau([ENTETE, ["4:0", "SEL", "0 apb"]], 1)
        .texte("1 sram", 2, "list_item", gauche=312, droite=400)
        .texte("Un paragraphe normal.", 2)
        .lire()
    )
    assert lister_tableaux(document)[0][-1] == "| 4:0 | SEL | 0 apb ; 1 sram |"
    assert document.texte.endswith("Un paragraphe normal.")


def test_ligne_coupee_par_la_page():
    document = (
        Fiche()
        .tableau([ENTETE, ["1", "GND", "Relié à la"]], 1)
        .tableau([["", "", "masse"], ["2", "VIN", "5 V"]], 2, entetes=0)
        .lire()
    )
    assert lister_tableaux(document)[0][1] == "| 1 | GND | Relié à la masse |"


def test_niveaux_avec_les_numeros():
    document = (
        Fiche()
        .titre("Un titre d'article")
        .titre("1 Introduction")
        .titre("2.1 Données")
        .titre("2.1.3 Mesures")
        .titre("Détails")
        .titre("S1 Annexe")
        .texte("Fin.")
        .lire()
    )
    assert [niveau for niveau, _ in lister_titres(document)] == [1, 1, 2, 3, 4, 1]


def test_lettre_seule():
    assert lister_titres(Fiche().titre("1 Début").titre("A new method").lire()) == [
        (1, "1 Début"),
        (2, "A new method"),
    ]
    annexes = Fiche().titre("1 Début").titre("A Données").titre("B Mesures").lire()
    assert [niveau for niveau, _ in lister_titres(annexes)] == [1, 1, 1]


def test_sommaire_complet():
    sommaire = [TitreAttendu(1, "Bilan", 1), TitreAttendu(3, "Dettes", 2)]
    document = (
        Fiche()
        .titre("Bilan")
        .titre("Note")
        .titre("Dettes", 2)
        .texte("x")
        .lire(sommaire)
    )
    # « Note » n'est pas dans le sommaire : son texte reste, sans être un titre
    assert lister_titres(document) == [(1, "Bilan"), (3, "Dettes")]
    assert "\n\nNote\n\n" in document.texte


def test_legende_et_etiquettes_ne_sont_pas_des_titres():
    fiche = Fiche().titre("1 Début").titre("Table 192.")
    for _ in range(3):
        fiche.titre("Note")
    assert lister_titres(fiche.lire()) == [(1, "1 Début")]


def test_table_des_matieres_ignoree():
    document = (
        Fiche()
        .tableau([["1 Bilan", "", "3"]], 1, 0, label="document_index")
        .texte("Le bilan.")
        .lire()
    )
    assert document.texte == "Le bilan."


def _donner_niveaux(fiche, niveaux):
    for texte, niveau in zip(fiche.fiche["texts"], niveaux, strict=True):
        texte["level"] = niveau
    return lister_titres(fiche.lire())


def test_numero_sous_son_parent():
    # Docling a vu « 3.1.2 » trop haut : son numéro le remet sous 3.1
    fiche = Fiche().titre("Note 3. Groupe").titre("3.1 Cessions").titre("3.1.2 Ventes")
    niveaux = [niveau for niveau, _ in _donner_niveaux(fiche, [1, 2, 1])]
    assert niveaux == [1, 2, 3]


def test_titre_entre_deux_numeros():
    # « Europe » est entre 1.1 et 1.2 : il est sous 1.1. « Contacts » est après la fin
    fiche = Fiche().titre("1.1 Ventes").titre("Europe").titre("1.2 Dette")
    fiche.titre("Contacts")
    niveaux = [niveau for niveau, _ in _donner_niveaux(fiche, [2, 1, 2, 1])]
    assert niveaux == [2, 3, 2, 1]


def test_date_et_nouvelle_suite():
    # « 30 juin » n'est pas un numéro. Après 2.1, « 1.1 » commence une autre partie
    fiche = Fiche().titre("2.1 Ventes").titre("30 juin 2026").titre("1.1 Notes")
    niveaux = [niveau for niveau, _ in _donner_niveaux(fiche, [2, 1, 2])]
    assert niveaux == [2, 1, 2]


def test_decor_supprime():
    fiche = Fiche().texte(". . . . .").texte("Le capital est de 4 euros.")
    assert fiche.lire().texte == "Le capital est de 4 euros."
