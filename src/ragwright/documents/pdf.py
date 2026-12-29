"""Lecture des PDF techniques, sans modèle d'IA.

Le lecteur utilise ce que le PDF contient déjà : son sommaire pour les titres,
les lignes tracées pour les tableaux, la police pour le code. Il convient aux PDF
créés par un logiciel, pas aux pages scannées.
"""

import re
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path

import pdfplumber
from pdfminer.pdftypes import resolve1
from pdfplumber.page import Page
from pdfplumber.table import Table

from ragwright.documents.modele import Bloc, Document, SorteBloc
from ragwright.documents.rcp import SEPARATEUR, calculer_zones

# Zone utile d'une page A4, en points : au-dessus et au-dessous se trouvent le nom
# du document et le numéro de page
HAUT, BAS = 55, 790
# Plus petit, c'est le texte d'un schéma. Un indice fait 4 à 6 points
TAILLE_MIN = 3.5
# Gris clair placé derrière chaque figure
FOND_FIGURE = (0.94, 0.98)
TAILLE_TITRE = 9.5
# Un tableau qui finit plus bas peut continuer sur la page suivante
BAS_TABLEAU = 700
# Un tableau qui commence plus haut peut continuer celui de la page d'avant
HAUT_TABLEAU = 100
# Écart vertical entre deux paragraphes ; deux lignes voisines sont à 12 points
ECART_PARAGRAPHE = 14
ECART_PUCE = 15.5
# Deux textes à moins de 4 points de hauteur sont sur la même ligne : un indice
# comme « IL » dans « V IL » reste ainsi avec son symbole
TOLERANCE = 4

MOTIF_PUCE = re.compile(r"[•◦▪]\s*")
MOTIF_CID = re.compile(r"^\(cid:\d+\)")
MOTIF_NUMERO = re.compile(r"\d{1,2}\.\s")
MOTIF_SOMMAIRE = re.compile(r"(?:\. ){4,}")
MOTIF_GRAS = re.compile(r"Bold|Black")
MOTIF_CHAPITRE = re.compile(r"^[\dA-Z]+(?:\.\d+)*\.\s")
MOTIF_REGISTRE = re.compile(r"[A-Z0-9_]+")
MOTIF_LEGENDE = re.compile(r"(?:Table|Figure) \d+\.")
MOTIF_FIGURE = re.compile(r"Figure \d+\.")
MOTIF_ITALIQUE = re.compile(r"Italic|Oblique")
MOTIF_CHOIX = re.compile(r"(\d+) \S")
MOTIF_COUPURE = re.compile(r"\w-$")
MOTIF_TITRE = re.compile(r"Bold|Black|Mono|mono|mplus1mn")
MOTIF_CODE = re.compile(r"Mono|mono|mplus1mn|Courier")

NOMS_ENCADRES = {"Note", "Tip", "Important", "Caution", "Warning", "NOTE", "TIP"}


@dataclass
class Morceau:
    """Bloc en cours de lecture, avant d'avoir sa position dans le texte.

    Attributes:
        sorte: Sorte du bloc.
        lignes: Lignes du bloc. Pour un tableau, voir « rangees ».
        page: Page où il commence.
        niveau: Niveau, pour un titre.
        page_fin: Page où il finit, si elle est différente.
        rangees: Cellules de chaque ligne, pour un tableau.
        lignes_entete: Nombre de lignes d'en-tête, pour un tableau.
        colonnes: Position du bord gauche de chaque colonne, pour un tableau.
        gardees: Numéros des colonnes gardées, celles qui ne sont pas toujours vides.
    """

    sorte: SorteBloc
    lignes: list[str]
    page: int
    niveau: int = 0
    page_fin: int | None = None
    rangees: list[list[str]] = field(default_factory=list)
    lignes_entete: int = 0
    colonnes: tuple[int, ...] = ()
    gardees: tuple[int, ...] = ()

    def ecrire(self) -> str:
        """Écrit le texte du bloc."""
        if self.sorte is SorteBloc.TABLEAU:
            return "\n".join(f"| {' | '.join(rangee)} |" for rangee in self.rangees)
        if self.sorte is SorteBloc.TITRE:
            return f"{'#' * min(self.niveau, 6)} {' '.join(self.lignes)}"
        if self.sorte is SorteBloc.PARAGRAPHE:
            return _joindre(self.lignes)
        return "\n".join(self.lignes)


def _joindre(lignes: list[str]) -> str:
    """Met des lignes bout à bout, sans espace après un mot coupé par un tiret."""
    texte = ""
    for ligne in lignes:
        coupe = MOTIF_COUPURE.search(texte) and ligne[:1].isalnum()
        texte += ligne if coupe or not texte else f" {ligne}"
    return texte


def _simplifier(texte: str) -> str:
    """Garde les lettres et les chiffres, pour comparer deux titres."""
    simple = "".join(c for c in texte.lower() if c.isalnum())
    # « Appendix A: Availability » est écrit « A. Availability » dans le sommaire
    return simple.removeprefix("appendix")


def _lire_police(caracteres: list[dict], motif: re.Pattern[str]) -> bool:
    """Dit si presque tout un texte est écrit avec une sorte de police."""
    visibles = [c for c in caracteres if not c["text"].isspace()]
    nombre = sum(bool(motif.search(c["fontname"])) for c in visibles)
    return bool(visibles) and nombre > 0.6 * len(visibles)


def _est_fond_figure(couleur: float | tuple | None) -> bool:
    """Reconnaît le gris clair des figures."""
    valeurs = couleur if isinstance(couleur, tuple | list) else (couleur,)
    bas, haut = FOND_FIGURE
    return all(isinstance(v, int | float) and bas < v < haut for v in valeurs)


def _lire_cellule(cellule: str | None) -> str:
    """Remet une cellule sur une seule ligne.

    Un nom de registre trop long est coupé sans tiret : « CPERSTN_ASSER » puis
    « T ». Il est recollé sans espace. Les choix numérotés, « 0 apb » puis « 1 sram »,
    sont séparés par un point-virgule.
    """
    texte = ""
    lignes = [" ".join(ligne.split()) for ligne in (cellule or "").split("\n")]
    numeros = {int(m[1]) for ligne in lignes if (m := MOTIF_CHOIX.match(ligne))}
    premier = True  # aucun choix lu pour le moment
    for ligne in lignes:
        nom = MOTIF_REGISTRE.fullmatch(texte) and "_" in texte
        choix = MOTIF_CHOIX.match(ligne)
        if nom and MOTIF_REGISTRE.fullmatch(ligne):
            texte += ligne
        elif not premier and choix and numeros & {int(choix[1]) - 1, int(choix[1]) + 1}:
            texte += f" ; {ligne}"
        else:
            texte = _joindre([texte, ligne]) if ligne else texte
        premier = premier and not choix
    return texte


def _joindre_cellules(debut: str, suite: str) -> str:
    """Recolle une cellule coupée par un changement de page."""
    if not debut or not suite:
        return debut or suite
    if " ; " in debut and MOTIF_CHOIX.match(suite):
        return f"{debut} ; {suite}"
    return _joindre([debut, suite])


def _ont_memes_bords(a: tuple[int, ...], b: tuple[int, ...]) -> bool:
    """Compare les colonnes de deux tableaux, à 3 points près."""
    return len(a) == len(b) and all(abs(x - y) <= 3 for x, y in zip(a, b, strict=True))


def _garder_texte(page: Page) -> Page:
    """Retire l'en-tête, le pied de page, les filigranes et les figures."""
    figures = [
        fond
        for fond in page.rects
        if fond["fill"]
        and fond["width"] > 60
        and fond["height"] > 30
        and _est_fond_figure(fond["non_stroking_color"])
    ]

    def est_utile(objet: dict) -> bool:
        x = (objet["x0"] + objet["x1"]) / 2
        y = (objet["top"] + objet["bottom"]) / 2
        if any(
            f["x0"] <= x <= f["x1"] and f["top"] <= y <= f["bottom"] for f in figures
        ):
            return False
        if objet["object_type"] != "char":
            return True
        return (
            objet["upright"]
            and objet["size"] >= TAILLE_MIN
            and HAUT < objet["top"] < BAS
            and objet["size"] < 40
            and "FontAwesome" not in objet["fontname"]  # icônes
        )

    return page.filter(est_utile)


def _lire_tableau(
    page: Page, tableau: Table, numero: int, precedent: Morceau | None
) -> Morceau | None:
    """Lit un tableau, ou renvoie None si ce cadre n'en est pas un.

    Un cadre d'une seule colonne est une note, et un cadre écrit avec une police à
    largeur fixe est du code : leurs lignes sont lues comme du texte.

    Args:
        page: Page nettoyée.
        tableau: Cadre trouvé par pdfplumber.
        numero: Numéro de la page.
        precedent: Tableau qui finit la page d'avant, si ce cadre peut en être la
            suite. Il dit quelles colonnes existent, même si elles sont vides ici.
    """
    dedans = page.crop(tableau.bbox, strict=False)
    rangees = [
        [_lire_cellule(cellule) for cellule in rangee]
        for rangee in tableau.extract(y_tolerance=TOLERANCE)
    ]
    # Une colonne toujours vide vient d'un trait en trop
    pleines = [i for i in range(len(rangees[0])) if any(r[i] for r in rangees)]
    est_suite = False
    bords = tuple(sorted({round(c[0]) for r in tableau.rows for c in r.cells if c}))
    if (
        precedent
        and _ont_memes_bords(precedent.colonnes, bords)
        and set(pleines) <= set(precedent.gardees)
        and max(precedent.gardees) < len(rangees[0])
    ):
        pleines = list(precedent.gardees)
        est_suite = True
    rangees = [[r[i] for i in pleines] for r in rangees if any(r)]
    if not est_suite and (len(pleines) < 2 or _lire_police(dedans.chars, MOTIF_CODE)):
        return None

    entete = 0
    for rangee in tableau.rows:
        # La plupart des cellules sont en gras. Un nom de registre l'est parfois
        # aussi, mais pas les autres cellules de sa ligne
        cellules = [
            page.crop(cellule, strict=False).chars
            for cellule in rangee.cells
            if cellule
        ]
        remplies = [c for c in cellules if any(not x["text"].isspace() for x in c)]
        grasses = sum(_lire_police(c, MOTIF_GRAS) for c in remplies)
        if grasses <= len(remplies) / 2:
            break
        entete += 1
    # Sous un en-tête, une ligne sans nom précise encore les colonnes
    while 0 < entete < len(rangees) - 1 and not rangees[entete][0]:
        entete += 1
    # Un titre seul au-dessus des colonnes : les noms des colonnes sont dessous
    if entete == 1 < len(rangees) - 1 and sum(map(bool, rangees[0])) == 1:
        entete = 2
    if entete == len(rangees) and tableau.bbox[3] < BAS_TABLEAU:
        entete = min(1, entete - 1)  # tout est en gras : rien ne distingue l'en-tête
    return Morceau(
        SorteBloc.TABLEAU,
        [],
        numero,
        rangees=rangees,
        lignes_entete=entete,
        colonnes=bords,
        gardees=tuple(pleines),
    )


@dataclass(frozen=True)
class TitreAttendu:
    """Titre du sommaire du PDF.

    Attributes:
        niveau: 1 pour le plus général.
        texte: Texte exact du titre.
        page: Page où il est écrit.
    """

    niveau: int
    texte: str
    page: int


class Sommaire:
    """Titres du sommaire qui restent à trouver dans les pages."""

    def __init__(self, titres: list[TitreAttendu]) -> None:
        """Range les titres par page.

        La page évite de confondre deux titres identiques, comme les nombreux
        titres « Registers » d'une fiche technique.
        """
        self.restants: dict[int, list[TitreAttendu]] = {}
        for titre in titres:
            self.restants.setdefault(titre.page, []).append(titre)

    def chercher(self, texte: str, page: int) -> TitreAttendu | None:
        """Cherche un texte parmi les titres attendus sur cette page.

        Le titre trouvé est retiré : il ne peut pas servir deux fois.
        """
        simple = _simplifier(texte)
        for titre in self.restants.get(page, []):
            sans_numero = MOTIF_CHAPITRE.sub("", titre.texte)
            if simple in (_simplifier(titre.texte), _simplifier(sans_numero)):
                self.restants[page].remove(titre)
                return titre
        return None

    def commence(self, texte: str, page: int) -> bool:
        """Dit si un titre de cette page commence par ce texte et continue."""
        simple = _simplifier(texte)
        return bool(simple) and any(
            _simplifier(titre.texte).startswith(simple)
            for titre in self.restants.get(page, [])
        )

    def lister_manques(self) -> list[str]:
        """Donne les titres qui n'ont pas été trouvés."""
        return [titre.texte for liste in self.restants.values() for titre in liste]


def _lire_sommaire(pdf: pdfplumber.PDF) -> list[TitreAttendu]:
    """Lit le sommaire intégré au PDF, avec la page de chaque titre."""
    numeros = {page.page_obj.pageid: n for n, page in enumerate(pdf.pages, start=1)}
    titres = []
    for niveau, texte, destination, action, _ in pdf.doc.get_outlines():
        cible = destination or resolve1(action)["D"]
        if isinstance(cible, bytes | str):
            cible = pdf.doc.get_dest(cible)  # destination désignée par un nom
        cible = resolve1(cible)
        if isinstance(cible, dict):
            cible = resolve1(cible["D"])
        titres.append(
            TitreAttendu(niveau, " ".join(texte.split()), numeros[cible[0].objid])
        )
    return titres


def _lire_lignes(page: Page, tableaux: list[Table]) -> Iterator[dict]:
    """Donne les lignes de texte qui ne sont pas dans un tableau."""

    def est_dehors(objet: dict) -> bool:
        if objet["object_type"] != "char":
            return False
        x = (objet["x0"] + objet["x1"]) / 2
        y = (objet["top"] + objet["bottom"]) / 2
        return not any(
            t.bbox[0] <= x <= t.bbox[2] and t.bbox[1] <= y <= t.bbox[3]
            for t in tableaux
        )

    for ligne in page.filter(est_dehors).extract_text_lines(
        return_chars=True, y_tolerance=TOLERANCE
    ):
        if not MOTIF_SOMMAIRE.search(ligne["text"]):
            yield ligne


def _retirer_dessins(elements: list[tuple[float, Morceau | dict]]) -> list:
    """Retire les mots d'un schéma dessiné sur fond blanc, sous sa légende.

    Le texte normal reprend à la marge, à la même taille que la légende. Entre les
    deux, tout ce qui est décalé appartient au dessin.
    """
    gardes = []
    legende: dict | None = None
    for haut, element in elements:
        if isinstance(element, Morceau):
            # Le bord gauche d'un tableau est à la marge
            if legende and element.colonnes[0] > legende["x0"] + 3:
                continue
            legende = None
        else:
            texte = element["text"].strip()
            taille = max(c["size"] for c in element["chars"])
            if MOTIF_FIGURE.fullmatch(texte):
                legende = element
            elif legende:
                a_la_marge = element["x0"] <= legende["x0"] + 1
                meme_taille = taille >= legende["chars"][0]["size"] - 0.1
                connu = (
                    texte in NOMS_ENCADRES
                    or MOTIF_PUCE.match(texte)
                    or _lire_police(element["chars"], MOTIF_CODE)
                )
                if not connu and not (a_la_marge and meme_taille):
                    continue
                if not _lire_police(element["chars"], MOTIF_ITALIQUE):
                    legende = None
        gardes.append((haut, element))
    return gardes


def _lire_page(
    page: Page, numero: int, sommaire: Sommaire, precedent: Morceau | None
) -> list[Morceau]:
    """Lit les blocs d'une page, de haut en bas.

    Args:
        page: Page du PDF.
        numero: Son numéro.
        sommaire: Titres à retrouver.
        precedent: Tableau qui finit la page d'avant, s'il y en a un.
    """
    page = _garder_texte(page)
    lus = []
    tableaux = []
    for tableau in page.find_tables():
        # Seul un cadre placé tout en haut peut continuer la page d'avant
        suite = precedent if tableau.bbox[1] < HAUT_TABLEAU else None
        morceau = _lire_tableau(page, tableau, numero, suite)
        if morceau:
            tableaux.append(tableau)
            lus.append((tableau.bbox[1], morceau))

    elements = [
        *lus,
        *((ligne["top"], ligne) for ligne in _lire_lignes(page, tableaux)),
    ]
    morceaux: list[Morceau] = []
    titre: Morceau | None = None  # titre écrit sur plusieurs lignes
    bas = 0.0
    marge = 0.0  # bord gauche de la dernière puce
    for haut, element in _retirer_dessins(sorted(elements, key=lambda e: e[0])):
        if isinstance(element, Morceau):
            morceaux.append(element)
            bas = -100.0  # la suite commence toujours un nouveau bloc
            continue

        # « (cid:0) » en début de ligne : une puce sans caractère connu
        texte = MOTIF_CID.sub("•", " ".join(element["text"].split()))
        lettres = element["chars"]
        grand = max(c["size"] for c in lettres) >= TAILLE_TITRE
        gras = _lire_police(lettres, MOTIF_GRAS)
        entier = " ".join([*titre.lignes, texte]) if titre else texte
        # Certains titres du sommaire sont écrits en gras, à la taille du texte
        connu = (grand or gras) and (
            sommaire.chercher(entier, numero) or sommaire.chercher(texte, numero)
        )
        est_titre = (
            grand
            and _lire_police(lettres, MOTIF_TITRE)
            and texte not in NOMS_ENCADRES
            and sum(map(str.isalpha, texte)) >= 3  # pas la cote d'un schéma
        )
        if connu or est_titre:
            if connu:
                morceaux.append(
                    Morceau(SorteBloc.TITRE, [connu.texte], numero, connu.niveau)
                )
                titre = None
            elif sommaire.commence(entier, numero):
                titre = Morceau(SorteBloc.TITRE, [entier], numero)
            else:
                # Absent du sommaire : plus précis que tous les titres connus
                morceaux.append(Morceau(SorteBloc.TITRE, [texte], numero, 6))
                titre = None
            bas = -100.0
            continue

        # La suite d'une puce est décalée, et parfois un peu plus bas qu'une ligne
        est_suite = element["x0"] > marge + 4 and haut - bas < ECART_PUCE
        dernier = morceaux[-1] if morceaux else None
        proche = haut - bas < ECART_PARAGRAPHE or (
            est_suite and dernier and dernier.sorte is SorteBloc.LISTE
        )
        bas = haut
        if _lire_police(lettres, MOTIF_CODE) and not MOTIF_PUCE.match(texte):
            if dernier and dernier.sorte is SorteBloc.CODE and proche:
                dernier.lignes.append(texte)
            else:
                morceaux.append(Morceau(SorteBloc.CODE, [texte], numero))
        elif MOTIF_PUCE.match(texte) or MOTIF_NUMERO.match(texte):
            puce = MOTIF_PUCE.sub("- ", texte, count=1)
            marge = element["x0"]
            if texte[0] in "◦▪":
                puce = "  " + puce
            if dernier and dernier.sorte is SorteBloc.LISTE and haut - bas < 20:
                dernier.lignes.append(puce)
            else:
                morceaux.append(Morceau(SorteBloc.LISTE, [puce], numero))
        elif texte in NOMS_ENCADRES:
            morceaux.append(Morceau(SorteBloc.PARAGRAPHE, [f"{texte}:"], numero))
            bas = haut + 8  # le texte de l'encadré est un peu plus bas
        elif gras and not (dernier and dernier.sorte is SorteBloc.LISTE and proche):
            # Terme d'une liste de définitions : sa définition le suit
            complet = texte.endswith(":") or MOTIF_LEGENDE.fullmatch(texte)
            fin = "" if complet else ":"
            morceaux.append(Morceau(SorteBloc.PARAGRAPHE, [texte + fin], numero))
        elif (
            dernier
            and proche
            and dernier.sorte in (SorteBloc.PARAGRAPHE, SorteBloc.LISTE)
        ):
            if dernier.sorte is SorteBloc.LISTE:
                dernier.lignes[-1] = _joindre([dernier.lignes[-1], texte])
            else:
                dernier.lignes.append(texte)
        else:
            morceaux.append(Morceau(SorteBloc.PARAGRAPHE, [texte], numero))
    return morceaux


def _lire_nom(page: Page) -> str:
    """Lit le nom du document en haut d'une page, sous sa forme simplifiée."""
    haut = page.crop((0, 0, page.width, HAUT)).extract_text() or ""
    return _simplifier(haut)


def _elargir(entete: Morceau, colonnes: tuple[int, ...]) -> None:
    """Donne à un en-tête seul en bas de page les colonnes de sa suite.

    Des cellules fusionnées cachent une partie des colonnes : « Temperature »
    couvre par exemple les colonnes « 25 » et « 85 » de la page suivante.
    """
    places = [
        next((i for i, x in enumerate(colonnes) if abs(x - bord) <= 3), None)
        for bord in entete.colonnes
    ]
    if None in places or len(places) != len(entete.rangees[0]):
        return
    rangees = []
    for rangee in entete.rangees:
        large = [""] * len(colonnes)
        for place, cellule in zip(places, rangee, strict=True):
            large[place] = cellule
        rangees.append(large)
    entete.rangees = rangees
    entete.colonnes = colonnes


def _continuer_tableau(avant: Morceau, apres: Morceau) -> bool:
    """Ajoute au premier tableau sa suite, écrite en haut de la page suivante.

    Returns:
        Faux si ce sont deux tableaux différents.
    """
    if len(avant.rangees) == avant.lignes_entete:
        _elargir(avant, apres.colonnes)
    memes_bords = _ont_memes_bords(avant.colonnes, apres.colonnes)
    if len(avant.rangees[0]) != len(apres.rangees[0]) or not memes_bords:
        return False

    suite = apres.rangees
    n = avant.lignes_entete
    # L'en-tête réécrit sur la nouvelle page peut avoir moins de lignes
    reecrit = 0
    for ancienne, nouvelle in zip(avant.rangees[: max(1, n)], suite, strict=False):
        if ancienne != nouvelle:
            break
        reecrit += 1
    if reecrit:
        suite = suite[reecrit:]
    elif apres.lignes_entete:
        return False  # un autre en-tête : c'est un nouveau tableau
    if n == len(avant.rangees):
        # L'en-tête continue : « −25 | 25 | 85 » précise encore « Temperature »
        while suite and not suite[0][0]:
            avant.rangees.append(suite[0])
            avant.lignes_entete += 1
            suite = suite[1:]
    elif suite and not suite[0][0] and avant.rangees[-1][0]:
        # La première cellule est vide : c'est la fin de la ligne précédente
        avant.rangees[-1] = [
            _joindre_cellules(a, b)
            for a, b in zip(avant.rangees[-1], suite[0], strict=True)
        ]
        suite = suite[1:]
    avant.rangees += suite
    return True


def _continuer_texte(avant: Morceau, apres: Morceau) -> bool:
    """Recolle une liste, du code ou une phrase coupés par un changement de page."""
    # Un nouvel exemple de code commence par le nom de son fichier
    nouveau = "/" in apres.lignes[0] and ": " in apres.lignes[0] if apres.lignes else 0
    memes = avant.sorte is apres.sorte
    if memes and (
        avant.sorte is SorteBloc.LISTE
        or (avant.sorte is SorteBloc.CODE and not nouveau)
    ):
        avant.lignes += apres.lignes
        return True
    if (
        avant.sorte not in (SorteBloc.PARAGRAPHE, SorteBloc.LISTE)
        or apres.sorte is not SorteBloc.PARAGRAPHE
        or avant.lignes[-1][-1] in ".:!?"
        or not apres.lignes[0][0].islower()
    ):
        return False
    if avant.sorte is SorteBloc.LISTE:
        avant.lignes[-1] = _joindre([avant.lignes[-1], *apres.lignes])
    else:
        avant.lignes += apres.lignes
    return True


def _trouver_dernier(morceaux: list[Morceau]) -> Morceau | None:
    """Donne le bloc qui peut continuer sur la page suivante."""
    if not morceaux:
        return None
    dernier = morceaux[-1]
    if (
        len(morceaux) > 1
        and dernier.lignes
        and MOTIF_LEGENDE.match(dernier.lignes[0])
        and morceaux[-2].sorte is SorteBloc.TABLEAU
    ):
        return morceaux[-2]  # la légende est écrite sous le début du tableau
    return dernier


def assembler(identifiant: str, nom: str, morceaux: list[Morceau]) -> Document:
    """Écrit les blocs à la suite et note la position de chacun."""
    textes = [morceau.ecrire() for morceau in morceaux]
    blocs = []
    titres = []
    debut = 0
    for morceau, texte in zip(morceaux, textes, strict=True):
        fin = debut + len(texte)
        blocs.append(
            Bloc(
                morceau.sorte,
                debut,
                fin,
                morceau.page,
                morceau.page_fin or morceau.page,
                morceau.lignes_entete,
            )
        )
        if morceau.sorte is SorteBloc.TITRE:
            titres.append((" ".join(morceau.lignes), morceau.niveau, debut))
        debut = fin + len(SEPARATEUR)
    texte = SEPARATEUR.join(textes)
    return Document(
        identifiant, nom, texte, tuple(blocs), calculer_zones(titres, len(texte))
    )


def lire_pdf(chemin: Path, identifiant: str, nom: str) -> tuple[Document, list[str]]:
    """Lit un PDF.

    Tout ce qui vient avant le premier titre du sommaire est ignoré : couverture,
    mentions légales et table des matières.

    Args:
        chemin: Fichier PDF.
        identifiant: Identifiant du document.
        nom: Nom écrit devant chaque passage.

    Returns:
        Le document, puis les titres du sommaire qui n'ont pas été retrouvés.

    Raises:
        ValueError: Si le PDF n'a pas de sommaire.
    """
    with pdfplumber.open(chemin) as pdf:
        titres = _lire_sommaire(pdf)
        if titres and _simplifier(titres[0].texte) == _lire_nom(pdf.pages[-2]):
            titres = titres[1:]  # le sommaire commence par le nom du document
        if not titres:
            raise ValueError(f"{chemin.name} n'a pas de sommaire")
        sommaire = Sommaire(titres)
        premiere = titres[0].page
        morceaux: list[Morceau] = []
        for numero, page in enumerate(pdf.pages, start=1):
            avant = _trouver_dernier(morceaux)
            precedent = avant if avant and avant.sorte is SorteBloc.TABLEAU else None
            lus = _lire_page(page, numero, sommaire, precedent)
            if numero == len(pdf.pages) and sum(len(m.ecrire()) for m in lus) < 300:
                lus = []  # dos du document
            page.close()  # libère la mémoire : un PDF peut faire 1 000 pages
            if numero < premiere:
                continue
            if not morceaux:
                # Commencer exactement au premier titre du sommaire
                while lus[0].sorte is not SorteBloc.TITRE or lus[0].niveau == 6:
                    lus.pop(0)
            if avant and lus:
                apres = lus[0]
                tableaux = avant.sorte is apres.sorte is SorteBloc.TABLEAU
                if (tableaux and _continuer_tableau(avant, apres)) or _continuer_texte(
                    avant, apres
                ):
                    avant.page_fin = numero
                    lus.pop(0)
            morceaux += lus

    return assembler(identifiant, nom, morceaux), sommaire.lister_manques()
