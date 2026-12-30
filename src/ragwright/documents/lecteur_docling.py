"""Lecture de n'importe quel PDF avec Docling, puis réparation de ses défauts.

Docling reconnaît la mise en page avec des modèles d'IA : colonnes, titres, tableaux
avec ou sans traits. Ce module corrige trois défauts :
- un tableau qui continue sur la page suivante est recollé ;
- un tableau non reconnu, éparpillé en petits textes, est relu avec un autre modèle ;
- les titres suivent le sommaire du PDF quand il est complet. Sinon, leur niveau vient
  de Docling, qui regarde leur numéro et leur police.

Docling (https://github.com/docling-project/docling, licence MIT) est une dépendance
facultative : uv sync --extra docling
"""

import re
from collections import Counter
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path

import pdfplumber
from pdfminer.pdfdocument import PDFNoOutlines

from ragwright.documents.modele import Document, SorteBloc
from ragwright.documents.pdf import (
    Morceau,
    Sommaire,
    TitreAttendu,
    _joindre_cellules,
    _lire_sommaire,
    _simplifier,
    assembler,
)

# Deux colonnes au même endroit, à quelques points près
TOLERANCE_BORDS = 8
# Un titre sans numéro écrit au moins trois fois est une étiquette, comme « Note »
REPETITIONS = 3
NIVEAU_INCONNU = 6
# Nombre de valeurs seules qui se suivent dans un tableau éparpillé
VALEURS_SEULES = 6
# Part des titres du sommaire à retrouver pour lui faire confiance
SOMMAIRE_FIABLE = 0.9

MOTIF_NUMERO = re.compile(
    r"^(?:(?:Chapter|Chapitre|Section) )?"
    r"(?P<numero>\d{1,2}(?:\.\d{1,2})*|[A-Z](?:\.\d{1,2})+|[A-Z]\d{1,2}"
    r"|[A-Z](?=[.:] )|[IVX]+(?=\. ))"
    r"[.:)]?\s+\S"
)
# « Note 4 » et « 4.1 » donnent une suite, mais « 30 juin » n'est pas un numéro
MOTIF_SUITE = re.compile(
    r"^(?:note )?(?P<numero>\d{1,2}(?:\.\d{1,2})+)\b"
    r"|^note (?P<note>\d{1,2})\b"
    r"|^(?P<seul>\d{1,2})[.)] ",
    re.IGNORECASE,
)
# « B Data » est une annexe, mais « A new method » est un titre ordinaire : la lettre
# seule ne compte que si le document contient aussi une annexe « B »
MOTIF_ANNEXE = re.compile(r"^(?:Appendix |Annexe )?(?P<lettre>[A-Z])\b[.:]? \S")
MOTIF_VALEUR = re.compile(r"^[-+−(]?\d[\d\s.,]*\)?\s?%?$")
MOTIF_LEGENDE = re.compile(
    r"^(?:Table|Tableau|Figure|Fig\.|Algorithm|Algorithme)\s*[A-Z]?\d+", re.IGNORECASE
)
# Titres sans numéro qui sont au premier niveau dans la plupart des documents
TITRES_PRINCIPAUX = {
    "abstract",
    "acknowledgements",
    "acknowledgments",
    "bibliographie",
    "bibliography",
    "conclusion",
    "introduction",
    "references",
    "remerciements",
    "resume",
    "résumé",
    "sommaire",
}


@dataclass
class Element:
    """Bloc reconnu par Docling, avec sa place sur la page.

    Attributes:
        morceau: Contenu du bloc.
        etiquette: Nom donné par Docling ("section_header").
        gauche: Bord gauche, en points.
        droite: Bord droit.
        legende: Vrai pour un tableau qui a sa propre légende.
        bords: Bords gauche et droit de chaque colonne, pour un tableau.
        niveau: Niveau donné par Docling à un titre.
    """

    morceau: Morceau
    etiquette: str
    gauche: float
    droite: float
    legende: bool = False
    bords: tuple[tuple[float, float], ...] = ()
    niveau: int = 1


def _nettoyer(texte: str) -> str:
    """Remet un texte sur une seule ligne."""
    return " ".join(texte.split())


def _lire_colonnes(tableau: dict) -> tuple[tuple[float, float], ...]:
    """Donne les bords de chaque colonne, d'après ses cellules non fusionnées."""
    bords: dict[int, list[tuple[float, float]]] = {}
    for cellule in tableau["data"]["table_cells"]:
        if cellule["col_span"] == 1 and cellule.get("bbox"):
            boite = cellule["bbox"]
            colonne = cellule["start_col_offset_idx"]
            bords.setdefault(colonne, []).append((boite["l"], boite["r"]))
    return tuple(
        (min(g for g, _ in bords[i]), max(d for _, d in bords[i]))
        if i in bords
        else (0.0, 0.0)
        for i in range(tableau["data"]["num_cols"])
    )


def _lire_tableau(tableau: dict, page: int) -> Morceau:
    """Lit un tableau de Docling.

    Une cellule fusionnée est répétée dans chaque ligne et chaque colonne qu'elle
    couvre : chaque ligne se comprend ainsi seule. Une cellule qui couvre toute la
    largeur est écrite une seule fois.
    """
    largeur = tableau["data"]["num_cols"]
    rangees = []
    entetes = []
    for ligne in tableau["data"]["grid"]:
        textes = [_nettoyer(cellule["text"]) for cellule in ligne]
        if largeur > 1 and ligne[0]["col_span"] == largeur:
            textes[1:] = [""] * (largeur - 1)
        # La case du coin (« en millions d'euros ») n'est pas toujours signalée : elle
        # ne compte que si elle est seule
        pleines = [cellule for cellule in ligne[1:] if cellule["text"].strip()]
        pleines = pleines or [cellule for cellule in ligne[:1] if cellule["text"]]
        entetes.append(bool(pleines) and all(c["column_header"] for c in pleines))
        rangees.append(textes)
    lignes_entete = 0
    while lignes_entete < len(entetes) and entetes[lignes_entete]:
        lignes_entete += 1
    return Morceau(
        SorteBloc.TABLEAU, [], page, rangees=rangees, lignes_entete=lignes_entete
    )


SORTES = {"code": SorteBloc.CODE, "list_item": SorteBloc.LISTE}
TITRES = {"title", "section_header"}


def _parcourir(fiche: dict, noeud: dict) -> Iterator[dict]:
    """Donne les textes et les tableaux dans l'ordre de lecture."""
    for renvoi in noeud.get("children", []):
        _, groupe, numero = renvoi["$ref"].split("/")
        element = fiche[groupe][int(numero)]
        if element.get("content_layer", "body") != "body":
            continue  # en-tête ou pied de page
        if element.get("label") == "document_index":
            continue  # table des matières : elle ressemble à une réponse, à tort
        if groupe in ("texts", "tables"):
            yield element
        if groupe != "tables":
            yield from _parcourir(fiche, element)
        else:
            # La légende et les notes sont rangées sous leur tableau
            textes = element.get("captions", []) + element.get("footnotes", [])
            yield from _parcourir(fiche, {"children": textes})
            yield from _parcourir(fiche, element)


def lire_elements(fiche: dict) -> list[Element]:
    """Transforme le résultat de Docling en blocs.

    Args:
        fiche: Document de Docling, exporté sous forme de dictionnaire.
    """
    elements = []
    vus = set()
    for brut in _parcourir(fiche, fiche["body"]):
        if brut["self_ref"] in vus or not brut["prov"]:
            continue
        vus.add(brut["self_ref"])
        page, boite = brut["prov"][0]["page_no"], brut["prov"][0]["bbox"]
        fin = brut["prov"][-1]["page_no"]
        if "data" in brut:
            if not brut["data"]["grid"]:
                continue
            morceau = _lire_tableau(brut, page)
            bords, legende = _lire_colonnes(brut), bool(brut.get("captions"))
        else:
            # Une formule illisible garde son texte brut : rien n'est supprimé
            texte = brut["text"] or brut.get("orig", "")
            code = brut["label"] == "code"
            lignes = texte.splitlines() if code else [_nettoyer(texte)]
            if not any(caractere.isalnum() for ligne in lignes for caractere in ligne):
                continue  # rien, ou seulement un décor : « . . . . »
            sorte = SORTES.get(brut["label"], SorteBloc.PARAGRAPHE)
            if sorte is SorteBloc.LISTE:
                marque = brut.get("marker") or "-"
                lignes[0] = f"{marque if marque[0].isalnum() else '-'} {lignes[0]}"
            morceau = Morceau(sorte, lignes, page)
            bords, legende = (), False
        morceau.page_fin = fin
        elements.append(
            Element(
                morceau,
                brut["label"],
                boite["l"],
                boite["r"],
                legende,
                bords,
                brut.get("level", 1),
            )
        )
    return elements


def _lire_mots(element: Element) -> set[str]:
    """Donne les mots d'un texte ou d'un tableau."""
    morceau = element.morceau
    cellules = [cellule for rangee in morceau.rangees for cellule in rangee]
    return set(" ".join([*morceau.lignes, *cellules]).split())


def trouver_eparpilles(elements: list[Element]) -> list[tuple[int, int]]:
    """Trouve les tableaux que Docling a lus comme une suite de petits textes.

    Le signe : au moins six valeurs seules (« 22,1 ») qui se suivent sur une page,
    avec au plus un autre texte entre deux valeurs.

    Returns:
        Position de la première valeur de chaque suite, et de la dernière.
    """
    suites: list[list[int]] = []
    for i, element in enumerate(elements):
        lignes = element.morceau.lignes
        if len(lignes) != 1 or not MOTIF_VALEUR.match(lignes[0].removeprefix("- ")):
            continue
        meme_page = suites and (
            elements[suites[-1][-1]].morceau.page == element.morceau.page
        )
        if meme_page and i - suites[-1][-1] <= 2:
            suites[-1].append(i)
        else:
            suites.append([i])
    return [(s[0], s[-1]) for s in suites if len(s) >= VALEURS_SEULES]


def remplacer_eparpilles(
    elements: list[Element], relire: Callable[[int], dict]
) -> list[Element]:
    """Remplace les tableaux éparpillés par ceux qu'un autre modèle a reconnus.

    Seuls les petits textes entièrement contenus dans le nouveau tableau sont
    remplacés : le reste de la page garde sa première lecture.

    Args:
        elements: Blocs du document.
        relire: Relit une page avec un autre modèle.
    """
    gardes = list(elements)
    relues: dict[int, list[Element]] = {}
    # De la fin vers le début, pour ne pas décaler les suites restantes
    for debut, fin in reversed(trouver_eparpilles(elements)):
        page = elements[debut].morceau.page
        if page not in relues:
            relues[page] = [
                e
                for e in lire_elements(relire(page))
                if e.morceau.sorte is SorteBloc.TABLEAU
            ]
        valeurs = set().union(*(_lire_mots(e) for e in elements[debut : fin + 1]))
        for tableau in relues[page]:
            mots = _lire_mots(tableau)
            if not valeurs <= mots:
                continue
            while (
                debut > 0
                and elements[debut - 1].morceau.page == page
                and elements[debut - 1].morceau.sorte is not SorteBloc.TABLEAU
                and _lire_mots(elements[debut - 1]) <= mots
            ):
                debut -= 1
            while (
                fin + 1 < len(elements)
                and elements[fin + 1].morceau.page == page
                and elements[fin + 1].morceau.sorte is not SorteBloc.TABLEAU
                and _lire_mots(elements[fin + 1]) <= mots
            ):
                fin += 1
            gardes[debut : fin + 1] = [tableau]
            break
    return gardes


def _ont_memes_colonnes(a: Element, b: Element) -> bool:
    """Compare la largeur et le nombre de colonnes de deux tableaux."""
    return (
        len(a.bords) == len(b.bords)
        and abs(a.gauche - b.gauche) <= TOLERANCE_BORDS
        and abs(a.droite - b.droite) <= TOLERANCE_BORDS
    )


def _a_son_entete(avant: Element, apres: Element) -> bool:
    """Reconnaît un nouveau tableau qui ressemble au précédent.

    Une suite recopie l'en-tête à l'identique, ou n'en a pas. Si la première ligne
    reprend la plupart des noms des colonnes mais pas tous (« 2025 » à la place de
    « 2026 »), c'est un autre tableau.
    """
    haut = avant.morceau.rangees[: max(1, avant.morceau.lignes_entete)]
    connus = {cellule for rangee in haut for cellule in rangee if cellule}
    noms = [cellule for cellule in apres.morceau.rangees[0] if cellule]
    communs = sum(nom in connus for nom in noms)
    return len(noms) / 2 <= communs < len(noms)


def _elargir(entete: Element, suite: Element) -> None:
    """Donne à un en-tête seul en bas de page les colonnes de sa suite.

    Des cellules fusionnées cachent une partie des colonnes : « Temperature » couvre
    par exemple les colonnes « 25 » et « 85 » de la page suivante. L'en-tête est
    alors répété au-dessus de chacune.
    """
    seul = all(not rangee[0] for rangee in entete.morceau.rangees[1:])
    memes_bords = (
        abs(entete.gauche - suite.gauche) <= TOLERANCE_BORDS
        and abs(entete.droite - suite.droite) <= TOLERANCE_BORDS
    )
    debuts = [gauche for gauche, _ in entete.bords]
    if not seul or not memes_bords or not 1 < len(debuts) < len(suite.bords):
        return
    if debuts != sorted(debuts):
        return  # une colonne n'a pas de position connue
    places = [
        max(0, sum(debut <= droite for debut in debuts) - 1)
        for _, droite in suite.bords
    ]
    entete.morceau.rangees = [
        [rangee[place] for place in places] for rangee in entete.morceau.rangees
    ]
    entete.morceau.lignes_entete = len(entete.morceau.rangees)
    entete.bords = suite.bords


def _ajouter_suite(avant: Element, apres: Element) -> None:
    """Ajoute à un tableau les lignes de sa suite."""
    debut, suite = avant.morceau, apres.morceau.rangees
    reecrit = 0
    entete = debut.rangees[: debut.lignes_entete]
    for ancienne, nouvelle in zip(entete, suite, strict=False):
        if ancienne != nouvelle:
            break
        reecrit += 1
    suite = suite[reecrit:]
    if debut.lignes_entete == len(debut.rangees):
        # L'en-tête continue : « −25 | 25 | 85 » précise encore « Temperature »
        while suite and (not suite[0][0] or suite[0][0] == debut.rangees[0][0]):
            debut.rangees.append(suite[0])
            debut.lignes_entete += 1
            suite = suite[1:]
    if not reecrit and apres.morceau.lignes_entete > 1:
        # Docling a cru voir plusieurs lignes d'en-tête. La première répète le haut
        # du vrai en-tête, les autres sont des lignes de valeurs
        connus = {cellule for rangee in entete for cellule in rangee if cellule}
        if {cellule for cellule in suite[0] if cellule} <= connus:
            suite = suite[1:]
    if suite and not suite[0][0] and debut.rangees[-1][0]:
        # La première cellule est vide : c'est la fin de la ligne précédente
        debut.rangees[-1] = [
            _joindre_cellules(a, b)
            for a, b in zip(debut.rangees[-1], suite[0], strict=True)
        ]
        suite = suite[1:]
    debut.rangees += suite
    debut.page_fin = apres.morceau.page_fin


def _trouver_colonne(tableau: Element, element: Element) -> int | None:
    """Trouve la colonne d'un tableau où un texte de la page suivante est écrit.

    La première colonne ne compte pas : un paragraphe normal commence aussi à la
    marge.
    """
    for i, (gauche, _) in enumerate(tableau.bords[1:], start=1):
        suivantes = [g for g, _ in tableau.bords[i + 1 :] if g]
        limite = min(suivantes, default=tableau.droite)
        if gauche and gauche - 3 <= element.gauche and element.droite <= limite + 3:
            return i
    return None


def recoller(elements: list[Element]) -> list[Element]:
    """Recolle les tableaux et les cellules coupés par un changement de page.

    Un tableau continue le précédent s'il est le premier bloc de la page suivante,
    s'il a les mêmes colonnes au même endroit et s'il n'a ni légende ni en-tête à lui.
    """
    gardes: list[Element] = []
    haut = False  # tout ce qui a été lu sur cette page continue un tableau
    page = 0
    for element in elements:
        morceau = element.morceau
        if morceau.page != page:
            page, haut = morceau.page, True
        dernier = next((e for e in reversed(gardes) if e.etiquette != "footnote"), None)
        if dernier and dernier.etiquette == "caption" and len(gardes) > 1:
            dernier = gardes[-2]  # la légende est écrite sous le tableau
        suit = (
            haut
            and dernier is not None
            and dernier.morceau.sorte is SorteBloc.TABLEAU
            and dernier.morceau.page_fin in (page - 1, page)
            and dernier.morceau.page < page
        )
        if suit and morceau.sorte is SorteBloc.TABLEAU:
            nouveau = element.legende or _a_son_entete(dernier, element)
            if not nouveau:
                _elargir(dernier, element)
            if not nouveau and _ont_memes_colonnes(dernier, element):
                _ajouter_suite(dernier, element)
                continue
        elif suit and element.etiquette not in TITRES:
            colonne = _trouver_colonne(dernier, element)
            if colonne is not None:
                rangee = dernier.morceau.rangees[-1]
                texte = morceau.lignes[0].removeprefix("- ")
                lie = " ; " if morceau.sorte is SorteBloc.LISTE else " "
                rangee[colonne] += (lie if rangee[colonne] else "") + texte
                dernier.morceau.page_fin = page
                continue
        haut = False
        gardes.append(element)
    return gardes


def _lire_niveau(texte: str, annexes: bool) -> int | None:
    """Déduit le niveau d'un titre de son numéro : « 3.1 » donne 2."""
    trouve = MOTIF_NUMERO.match(texte)
    if trouve:
        return trouve["numero"].count(".") + 1
    nommee = texte.startswith(("Appendix ", "Annexe "))
    return 1 if (annexes or nommee) and MOTIF_ANNEXE.match(texte) else None


def _lire_suite(texte: str) -> tuple[int, ...] | None:
    """Lit la place d'un titre dans une suite : « Note 4 » donne (4,)."""
    trouve = MOTIF_SUITE.match(texte)
    if not trouve:
        return None
    return tuple(int(n) for n in next(filter(None, trouve.groups())).split("."))


def _continue(avant: tuple[int, ...], apres: tuple[int, ...]) -> bool:
    """Dit si un numéro continue la suite : après 4.2 viennent 4.2.1, 4.3 ou 5."""
    return apres > avant and (apres[0] == avant[0] or apres == (avant[0] + 1,))


def ranger_titres(morceaux: list[Morceau]) -> None:
    """Corrige les niveaux de Docling avec les numéros des titres.

    Docling devine les niveaux avec la taille du texte. Deux erreurs se voient grâce
    aux numéros : « 3.1.2 » doit être sous « 3.1 », et un titre sans numéro placé
    entre 3.1 et 3.2 est sous 3.1.

    Args:
        morceaux: Titres du document, dans l'ordre. Leur niveau est modifié.
    """
    niveaux: dict[tuple[int, ...], int] = {}
    dernier: tuple[int, ...] | None = None
    attente: list[Morceau] = []
    for morceau in morceaux:
        numero = _lire_suite(morceau.lignes[0])
        if numero is None:
            attente.append(morceau)
            continue
        if dernier and _continue(dernier, numero):
            for titre in attente:
                niveau = max(titre.niveau, niveaux[dernier] + 1)
                titre.niveau = min(niveau, NIVEAU_INCONNU)
        else:
            niveaux = {}  # une nouvelle suite commence
        parent = niveaux.get(numero[:-1], 0)
        morceau.niveau = min(max(morceau.niveau, parent + 1), NIVEAU_INCONNU)
        niveaux[numero] = morceau.niveau
        dernier, attente = numero, []


def placer_titres(elements: list[Element], sommaire: list[TitreAttendu]) -> None:
    """Donne son niveau à chaque titre, et retire ceux qui n'en sont pas.

    Si le sommaire du PDF est complet, il décide, et un titre sans numéro qui n'y est
    pas est une étiquette : il reste un paragraphe. Sinon, le niveau vient de Docling.
    S'il n'en a pas trouvé, il vient du numéro du titre, puis de sa place : un titre
    sans numéro est rangé sous le dernier titre numéroté.

    Args:
        elements: Blocs du document. Ils sont modifiés.
        sommaire: Titres du sommaire du PDF, vide s'il n'y en a pas.
    """
    attendus = Sommaire(sommaire)
    titres = [e for e in elements if e.etiquette in TITRES]
    compte = Counter(_simplifier(e.morceau.lignes[0]) for e in titres)
    lettres = {
        trouve["lettre"]
        for e in titres
        if (trouve := MOTIF_ANNEXE.match(e.morceau.lignes[0]))
    }
    annexes = {"A", "B"} <= lettres
    numerotes = any(_lire_niveau(e.morceau.lignes[0], annexes) for e in titres)
    trouves = [attendus.chercher(e.morceau.lignes[0], e.morceau.page) for e in titres]
    retrouves = sum(trouve is not None for trouve in trouves)
    complet = bool(sommaire) and retrouves >= SOMMAIRE_FIABLE * len(sommaire)
    docling = not complet and any(element.niveau > 1 for element in titres)
    dernier = 0
    for rang, (element, trouve) in enumerate(zip(titres, trouves, strict=True)):
        texte = element.morceau.lignes[0]
        simple = _simplifier(texte)
        niveau = trouve.niveau if trouve else _lire_niveau(texte, annexes)
        if niveau and docling and not trouve:
            niveau = element.niveau
        if niveau:
            dernier = niveau
        elif MOTIF_LEGENDE.match(texte) or compte[simple] >= REPETITIONS:
            continue  # une légende ou une étiquette
        elif docling:
            niveau = element.niveau
        elif rang == 0 or simple in TITRES_PRINCIPAUX or not (numerotes or sommaire):
            niveau = dernier = 1
        elif complet:
            continue
        else:
            niveau = min(dernier + 1, NIVEAU_INCONNU)
        element.morceau.sorte = SorteBloc.TITRE
        element.morceau.niveau = min(niveau, NIVEAU_INCONNU)
    if docling:
        ranger_titres([e.morceau for e in titres if e.morceau.sorte is SorteBloc.TITRE])


def _reunir_listes(elements: list[Element]) -> list[Morceau]:
    """Réunit les éléments voisins d'une même liste dans un seul bloc."""
    morceaux: list[Morceau] = []
    for element in elements:
        morceau = element.morceau
        if (
            morceaux
            and morceau.sorte is SorteBloc.LISTE
            and morceaux[-1].sorte is SorteBloc.LISTE
        ):
            morceaux[-1].lignes += morceau.lignes
            morceaux[-1].page_fin = morceau.page_fin
        else:
            morceaux.append(morceau)
    return morceaux


def construire(
    fiche: dict,
    sommaire: list[TitreAttendu],
    identifiant: str,
    nom: str,
    relire: Callable[[int], dict] | None = None,
) -> Document:
    """Construit un document à partir du résultat de Docling.

    Args:
        fiche: Document de Docling, exporté sous forme de dictionnaire.
        sommaire: Titres du sommaire du PDF, vide s'il n'y en a pas.
        identifiant: Identifiant du document.
        nom: Nom écrit devant chaque passage.
        relire: Relit une page avec un autre modèle, si un tableau est éparpillé.
    """
    elements = lire_elements(fiche)
    if relire:
        elements = remplacer_eparpilles(elements, relire)
    elements = recoller(elements)
    placer_titres(elements, sommaire)
    return assembler(identifiant, nom, _reunir_listes(elements))


def lire_sommaire(chemin: Path) -> list[TitreAttendu]:
    """Lit le sommaire d'un PDF, ou renvoie une liste vide s'il n'en a pas."""
    with pdfplumber.open(chemin) as pdf:
        try:
            return _lire_sommaire(pdf)
        except (PDFNoOutlines, KeyError, TypeError):
            return []  # pas de sommaire, ou des liens vers des pages absentes


def preparer(second_modele: bool = False):
    """Prépare Docling.

    Args:
        second_modele: Repère les tableaux avec EGRET_LARGE. Il en trouve d'autres,
            mais en lit moins bien certains : il ne sert qu'à relire une page.

    Raises:
        ImportError: Si Docling n'est pas installé.
    """
    try:
        from docling.datamodel.base_models import InputFormat
        from docling.datamodel.layout_model_specs import (
            DOCLING_LAYOUT_EGRET_LARGE,
            DOCLING_LAYOUT_HERON,
        )
        from docling.datamodel.pipeline_options import (
            HeadingHierarchyOptions,
            LayoutOptions,
            PdfPipelineOptions,
        )
        from docling.datamodel.settings import settings
        from docling.document_converter import DocumentConverter, PdfFormatOption
    except ImportError as erreur:
        raise ImportError(
            "Docling n'est pas installé : uv sync --extra docling"
        ) from erreur

    # Une page à la fois : une page très chargée peut remplir la mémoire
    settings.perf.page_batch_size = 1
    modele = DOCLING_LAYOUT_EGRET_LARGE if second_modele else DOCLING_LAYOUT_HERON
    options = PdfPipelineOptions()
    options.do_ocr = False  # le texte est déjà dans le PDF
    options.layout_options = LayoutOptions(model_spec=modele)
    options.heading_hierarchy_options = HeadingHierarchyOptions(enabled=True)
    options.generate_parsed_pages = True  # nécessaire pour lire la police des titres
    return DocumentConverter(
        format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=options)}
    )


def lire_avec_docling(chemin: Path, identifiant: str, nom: str) -> Document:
    """Lit un PDF avec Docling, puis répare les tableaux et les titres.

    Args:
        chemin: Fichier PDF.
        identifiant: Identifiant du document.
        nom: Nom écrit devant chaque passage.
    """
    second = None

    def relire(page: int) -> dict:
        """Relit une page, en chargeant le second modèle la première fois."""
        nonlocal second
        print(f"  Tableau éparpillé page {page} : nouvelle lecture", flush=True)
        second = second or preparer(second_modele=True)
        resultat = second.convert(chemin, page_range=(page, page))
        return resultat.document.export_to_dict()

    fiche = preparer().convert(chemin).document.export_to_dict()
    return construire(fiche, lire_sommaire(chemin), identifiant, nom, relire)
