"""Page HTML où une personne valide les questions, avec l'image de chaque preuve.

La page contient des extraits des documents : elle reste sur l'ordinateur.
"""

import base64
import io
import json
import re
from collections import Counter
from difflib import SequenceMatcher
from importlib.resources import files
from pathlib import Path
from typing import NamedTuple

import pdfplumber
from pdfplumber.page import Page

from ragwright.documents.modele import Document
from ragwright.questions.fichiers import charger_questions
from ragwright.questions.modele import Preuve, Question, Zone

MARQUE_DONNEES = "/*DONNEES*/"
TAILLE_GROUPE = 40
RESOLUTION = 140
JAUNE, BLEU = (255, 214, 0, 90), (70, 140, 255, 70)
# Mots écrits avant une preuve, comparés pour départager deux lignes semblables
MOTS_AVANT = 12
# Part des mots de la preuve à retrouver dans la page
NOTE_MINIMALE = 0.7
BONUS_ORDRE = 0.2
# Une coche distingue la ligne d'un tableau d'une phrase qui a les mêmes mots
COCHES = set("■●•✓✔")
COCHE = "■"
# « 1 049,0 » est un seul nombre
MOTIF_MILLIERS = re.compile(r"(?<=\d)\s(?=\d{3}(?!\d))")


class Place(NamedTuple):
    """Cadre d'une zone dans une page, avec la qualité de la ressemblance."""

    haut: float
    bas: float
    note: float
    gauche: float
    droite: float


def _simplifier(mot: str) -> str:
    """Garde les lettres et les chiffres d'un mot, ou une coche de tableau."""
    return "".join(c for c in mot.lower() if c.isalnum()) or (
        COCHE if COCHES & set(mot) else ""
    )


def _lire_mots(texte: str, reunir: bool) -> list[str]:
    """Donne les mots simplifiés d'un texte, sans les marques « | » et « # ».

    Args:
        texte: Texte à lire.
        reunir: Vrai pour lire « 1 049,0 » comme un seul mot.
    """
    if reunir:
        texte = MOTIF_MILLIERS.sub("", texte)
    return [simple for mot in texte.split() if (simple := _simplifier(mot))]


def _compter_communs(a: list[str], b: list[str]) -> int:
    """Compte les mots communs à deux listes, avec leurs répétitions."""
    return (Counter(a) & Counter(b)).total()


def _trouver_groupe(
    mots: list[str], cherches: list[str], avant: list[str]
) -> tuple[float, int, int]:
    """Trouve les mots voisins qui ressemblent le plus à ceux d'une zone.

    Returns:
        La note, la place du premier mot et le nombre de mots.
    """
    meilleur = (0.0, 0, 0)
    for debut, mot in enumerate(mots):
        if mot not in cherches:
            continue
        voisins = mots[max(0, debut - MOTS_AVANT) : debut]
        bonus = _compter_communs(avant, voisins) / (10 * MOTS_AVANT)
        for longueur in range(max(1, len(cherches) - 2), len(cherches) + 4):
            groupe = mots[debut : debut + longueur]
            communs = _compter_communs(cherches, groupe)
            # Un groupe trop long touche la ligne voisine
            note = communs / len(cherches) + bonus - longueur / 1000
            if communs / len(cherches) >= NOTE_MINIMALE:
                # Les mêmes mots dans le bon ordre sont plus sûrs
                note += BONUS_ORDRE * SequenceMatcher(None, cherches, groupe).ratio()
            meilleur = max(meilleur, (note, debut, longueur))
    return meilleur


def situer(page: Page, texte: str, zone: Zone) -> Place | None:
    """Trouve la hauteur d'une zone dans une page.

    L'ordre des mots change un peu dans une cellule sur plusieurs lignes : le code
    cherche donc le groupe de mots voisins qui a le plus de mots communs avec la
    zone. À égalité, les mots écrits juste avant la zone départagent.

    Args:
        page: Page du PDF.
        texte: Texte complet du document extrait.
        zone: Zone à trouver.

    Returns:
        La place de la zone, ou None si elle n'est pas dans la page.
    """
    precedent = texte[max(0, zone.debut - 300) : zone.debut]
    # Selon le PDF, « 1 049,0 » est écrit en un ou deux mots : on essaie les deux.
    # Avec deux colonnes, lire ligne par ligne mélange les textes : on essaie aussi
    # l'ordre dans lequel le PDF a été écrit
    essais = []
    for ordre_du_pdf in (False, True):
        places = [
            (simple, mot)
            for mot in page.extract_words(y_tolerance=4, use_text_flow=ordre_du_pdf)
            if (simple := _simplifier(mot["text"]))
        ]
        mots = [simple for simple, _ in places]
        for reunir in (True, False):
            note, debut, longueur = _trouver_groupe(
                mots,
                _lire_mots(texte[zone.debut : zone.fin], reunir),
                _lire_mots(precedent, reunir)[-MOTS_AVANT:],
            )
            trouves = [mot for _, mot in places[debut : debut + longueur]]
            essais.append((note, trouves))
    # À note égale, le premier essai est gardé
    note, trouves = max(essais, key=lambda essai: essai[0])
    if note < NOTE_MINIMALE:
        return None
    return Place(
        min(m["top"] for m in trouves),
        max(m["bottom"] for m in trouves),
        note,
        min(m["x0"] for m in trouves),
        max(m["x1"] for m in trouves),
    )


def _lister_pages(document: Document, preuve: Preuve) -> list[int]:
    """Donne les pages des blocs qui contiennent la preuve."""
    pages = set()
    for zone in (preuve.reponse, *preuve.contextes):
        for bloc in document.blocs:
            if bloc.debut <= zone.debut < bloc.fin:
                pages.update(range(bloc.page, bloc.page_fin + 1))
    return sorted(pages)


def _situer_partout(pages: dict[int, Page], texte: str, zone: Zone) -> dict[int, Place]:
    """Trouve la hauteur d'une zone dans plusieurs pages."""
    return {
        numero: place
        for numero, page in pages.items()
        if (place := situer(page, texte, zone))
    }


def _situer_reponse(pages: dict[int, Page], texte: str, zone: Zone) -> dict[int, Place]:
    """Trouve la page de la réponse, celle qui lui ressemble le plus.

    Une longue cellule peut commencer en bas d'une page et finir sur la suivante :
    si la réponse entière n'est nulle part, chaque moitié est cherchée.
    """
    milieu = (zone.debut + zone.fin) // 2
    for parties in ([zone], [Zone(zone.debut, milieu), Zone(milieu, zone.fin)]):
        choisies = {}
        for partie in parties:
            places = _situer_partout(pages, texte, partie)
            if places:
                numero = max(places, key=lambda n: places[n].note)
                choisies[numero] = places[numero]
        if choisies:
            return choisies
    return {}


def trouver_suites(texte: str, preuve: Preuve) -> list[bool]:
    """Dit quels contextes sont la suite directe de la réponse.

    Dans une liste, la réponse tient sur plusieurs lignes : elles se suivent sans rien
    entre elles, sauf parfois les deux-points d'une phrase d'annonce. La mesure ne
    change pas, seule la couleur montrée change.
    """
    fin = preuve.reponse.fin
    suites = {}
    for zone in sorted(preuve.contextes):
        if zone.debut >= fin and not texte[fin : zone.debut].strip(" \n:"):
            suites[zone] = True
            fin = zone.fin
    return [zone in suites for zone in preuve.contextes]


def dessiner(chemin: Path, document: Document, preuve: Preuve) -> list[dict]:
    """Donne l'image des pages de la preuve, avec ses zones surlignées.

    Sur une page en deux colonnes, le PDF mélange les lignes et la réponse peut rester
    introuvable. La page est alors montrée sans surlignage, et la personne est prévenue.
    """
    suites = trouver_suites(document.texte, preuve)
    fins = [z.fin for z, suite in zip(preuve.contextes, suites, strict=True) if suite]
    # D'un seul tenant : une ligne courte peut exister ailleurs dans la page
    entiere = Zone(preuve.reponse.debut, max(fins, default=preuve.reponse.fin))
    contextes = [
        z for z, suite in zip(preuve.contextes, suites, strict=True) if not suite
    ]
    couleurs = [JAUNE, *(BLEU for _ in contextes)]
    images = []
    with pdfplumber.open(chemin) as pdf:
        pages = {n: pdf.pages[n - 1] for n in _lister_pages(document, preuve)}
        places = [
            _situer_reponse(pages, document.texte, entiere),
            *(_situer_partout(pages, document.texte, z) for z in contextes),
        ]
        # Un en-tête est réécrit sur chaque page d'un long tableau : une page n'est
        # montrée que pour une zone qui n'est pas encore visible
        choisies = set(places[0]) or set(pages)
        for hauteurs in places[1:]:
            if hauteurs and not choisies & set(hauteurs):
                choisies.add(min(hauteurs))

        for numero in sorted(choisies):
            page = pages[numero]
            image = page.to_image(resolution=RESOLUTION)
            for hauteurs, couleur in zip(places, couleurs, strict=True):
                if numero not in hauteurs:
                    continue
                place = hauteurs[numero]
                cadre = (
                    place.gauche - 3,
                    place.haut - 2,
                    place.droite + 3,
                    place.bas + 2,
                )
                image.draw_rect(cadre, fill=couleur, stroke=couleur)
            tampon = io.BytesIO()
            image.annotated.convert("RGB").save(tampon, "JPEG", quality=80)
            code = base64.b64encode(tampon.getvalue()).decode()
            images.append(
                {
                    "page": numero,
                    "image": f"data:image/jpeg;base64,{code}",
                    "situee": bool(places[0]),
                }
            )
    return images


def creer_validation(
    chemin: Path,
    documents: dict[str, Document],
    dossier_pdf: Path,
    sortie: Path,
) -> int:
    """Écrit la page de validation des prochaines questions.

    Une question sans « avis » dans sa fiche n'a pas encore été acceptée.

    Args:
        chemin: Fichier des questions, avec leur traduction si besoin.
        documents: Documents extraits, rangés par identifiant.
        dossier_pdf: Dossier des PDF d'origine.
        sortie: Fichier HTML à écrire.

    Returns:
        Le nombre de questions de la page.
    """
    questions = charger_questions(chemin, documents)
    lignes = chemin.read_text(encoding="utf-8").splitlines()
    fiches = [json.loads(ligne) for ligne in lignes]
    choisies = [
        (question, fiche)
        for question, fiche in zip(questions, fiches, strict=True)
        if "avis" not in fiche
    ][:TAILLE_GROUPE]
    ecrire_validation(choisies, documents, dossier_pdf, sortie)
    return len(choisies)


def ecrire_validation(
    choisies: list[tuple[Question, dict]],
    documents: dict[str, Document],
    dossier_pdf: Path,
    sortie: Path,
) -> None:
    """Écrit la page où une personne juge des questions et leurs preuves.

    Args:
        choisies: Questions, avec leur fiche : réponse attendue, traduction si besoin,
            et raison donnée par le LLM s'il a proposé la preuve.
        documents: Documents extraits, rangés par identifiant.
        dossier_pdf: Dossier des PDF d'origine.
        sortie: Fichier HTML à écrire.
    """

    def lire(document: Document, zone: Zone) -> str:
        return document.texte[zone.debut : zone.fin]

    donnees = []
    for question, fiche in choisies:
        preuves = []
        for preuve in question.preuves:
            document = documents[preuve.document]
            pdf = dossier_pdf / f"{preuve.document}.pdf"
            preuves.append(
                {
                    "document": document.nom,
                    "reponse": lire(document, preuve.reponse),
                    "contextes": [lire(document, zone) for zone in preuve.contextes],
                    "images": dessiner(pdf, document, preuve),
                }
            )
        donnees.append(
            {
                "id": question.identifiant,
                "question": question.texte,
                "traduction": fiche.get("traduction", ""),
                "attendu": fiche["attendu"],
                "raison": fiche.get("raison", ""),
                "preuves": preuves,
            }
        )
    modele = files("ragwright.questions").joinpath("validation.html")
    texte = json.dumps(donnees, ensure_ascii=False).replace("<", "\\u003c")
    sortie.parent.mkdir(parents=True, exist_ok=True)
    sortie.write_text(
        modele.read_text(encoding="utf-8").replace(MARQUE_DONNEES, texte),
        encoding="utf-8",
    )
