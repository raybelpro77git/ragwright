"""Page HTML pour contrôler l'extraction : l'image d'une page et son texte.

La page contient des extraits des documents : elle reste sur l'ordinateur.
"""

import base64
import io
import json
import random
from importlib.resources import files
from pathlib import Path

import pdfplumber

from ragwright.documents.modele import Document, SorteBloc

MARQUE_DONNEES = "/*DONNEES*/"
NOMBRE_PAGES = 20
# Les tirages 0 et 1 ont servi à corriger le lecteur : le juger dessus serait trop
# favorable
GRAINE = 2
RESOLUTION = 110


def choisir_pages(documents: list[Document]) -> list[tuple[str, int]]:
    """Tire des pages au sort, dont les trois quarts avec un tableau.

    Chaque document a au moins une page. Les tableaux sont plus nombreux que dans
    un tirage simple, car ce sont eux qui risquent le plus d'être abîmés.

    Returns:
        L'identifiant du document et le numéro de chaque page.
    """
    hasard = random.Random(GRAINE)
    avec: list[tuple[str, int]] = []
    sans: list[tuple[str, int]] = []
    choix: list[tuple[str, int]] = []
    for document in documents:
        tableaux = set()
        pages = set()
        for bloc in document.blocs:
            etendue = range(bloc.page, bloc.page_fin + 1)
            pages.update(etendue)
            if bloc.sorte is SorteBloc.TABLEAU:
                tableaux.update(etendue)
        choix.append((document.identifiant, hasard.choice(sorted(tableaux or pages))))
        avec += [(document.identifiant, page) for page in sorted(tableaux)]
        sans += [(document.identifiant, page) for page in sorted(pages - tableaux)]

    # Un petit document a moins de pages que demandé
    def tirer(pages: list[tuple[str, int]], nombre: int) -> list[tuple[str, int]]:
        libres = [page for page in pages if page not in choix]
        return hasard.sample(libres, max(0, min(nombre, len(libres))))

    choix += tirer(avec, NOMBRE_PAGES * 3 // 4 - len(choix))
    choix += tirer(sans, NOMBRE_PAGES - len(choix))
    return choix


def _dessiner(chemin: Path, numero: int) -> str:
    """Donne l'image d'une page, prête à être mise dans du HTML."""
    with pdfplumber.open(chemin) as pdf:
        image = pdf.pages[numero - 1].to_image(resolution=RESOLUTION).original
    tampon = io.BytesIO()
    image.convert("RGB").save(tampon, "JPEG", quality=80)
    return "data:image/jpeg;base64," + base64.b64encode(tampon.getvalue()).decode()


def _lire_blocs(document: Document, numero: int) -> list[dict]:
    """Donne les blocs d'une page, y compris un tableau commencé avant."""
    return [
        {
            "sorte": bloc.sorte,
            "texte": document.texte[bloc.debut : bloc.fin],
            "entete": bloc.lignes_entete,
            "debut": bloc.page,
            "fin": bloc.page_fin,
        }
        for bloc in document.blocs
        if bloc.page <= numero <= bloc.page_fin
    ]


def creer_controle(documents: list[Document], dossier_pdf: Path, sortie: Path) -> None:
    """Écrit la page de contrôle.

    Args:
        documents: Documents extraits.
        dossier_pdf: Dossier des PDF d'origine.
        sortie: Fichier HTML à écrire.
    """
    par_nom = {document.identifiant: document for document in documents}
    pages = []
    for nom, numero in choisir_pages(documents):
        blocs = _lire_blocs(par_nom[nom], numero)
        # Un bloc coupé par un changement de page se juge avec la page voisine
        voisines = {numero}
        voisines |= {numero - 1 for bloc in blocs if bloc["debut"] < numero}
        voisines |= {numero + 1 for bloc in blocs if bloc["fin"] > numero}
        pages.append(
            {
                "document": par_nom[nom].nom,
                "identifiant": nom,
                "page": numero,
                "images": [
                    {"page": n, "image": _dessiner(dossier_pdf / f"{nom}.pdf", n)}
                    for n in sorted(voisines)
                ],
                "blocs": blocs,
            }
        )
    modele = files("ragwright.extraction").joinpath("controle.html")
    texte = json.dumps(pages, ensure_ascii=False).replace("<", "\\u003c")
    sortie.parent.mkdir(parents=True, exist_ok=True)
    sortie.write_text(
        modele.read_text(encoding="utf-8").replace(MARQUE_DONNEES, texte),
        encoding="utf-8",
    )
