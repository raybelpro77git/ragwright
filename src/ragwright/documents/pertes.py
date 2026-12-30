"""Cherche les mots d'un PDF qui ont disparu pendant la lecture.

Un lecteur peut supprimer du texte sans le dire. Ce contrôle compare le document lu
avec le texte brut du PDF, page par page. Il ne dit pas si l'ordre est bon.
"""

import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path

import pypdfium2

from ragwright.documents.modele import Document

MOTIF_MOT = re.compile(r"\w{3,}")


@dataclass(frozen=True)
class Perte:
    """Mots absents du document pour une page.

    Attributes:
        page: Numéro de la page dans le PDF.
        mots: Mots introuvables, dans l'ordre de la page.
        total: Nombre de mots de la page.
    """

    page: int
    mots: tuple[str, ...]
    total: int


def _simplifier(texte: str) -> str:
    """Garde les lettres et les chiffres : les coupures de mots ne gênent plus."""
    texte = unicodedata.normalize("NFKD", texte).lower()
    return "".join(caractere for caractere in texte if caractere.isalnum())


def chercher_pertes(
    chemin: Path, document: Document, repetitions: int = 3
) -> list[Perte]:
    """Liste les mots de chaque page qui ne sont pas dans le document.

    Un mot est cherché près de sa page : un tableau recollé garde la page de son
    début. Une ligne écrite sur plusieurs pages, comme un en-tête de page, ne compte
    pas.

    Args:
        chemin: Fichier PDF.
        document: Document lu à partir de ce fichier.
        repetitions: Nombre de pages à partir duquel une ligne est un en-tête.

    Returns:
        Les pages où il manque au moins un mot.
    """
    pdf = pypdfium2.PdfDocument(chemin)
    pages = [page.get_textpage().get_text_range().splitlines() for page in pdf]
    pdf.close()

    lignes: dict[str, int] = {}
    for page in pages:
        # Les numéros changent d'une page à l'autre : ils sont ignorés
        for ligne in {re.sub(r"\d+", "", _simplifier(ligne)) for ligne in page}:
            lignes[ligne] = lignes.get(ligne, 0) + 1

    lus: dict[int, str] = {}
    for bloc in document.blocs:
        texte = _simplifier(document.texte[bloc.debut : bloc.fin])
        for numero in range((bloc.page or 1) - 1, (bloc.page_fin or 1) + 2):
            lus[numero] = lus.get(numero, "") + texte

    pertes = []
    for numero, page in enumerate(pages, start=1):
        mots = [
            mot
            for ligne in page
            if lignes[re.sub(r"\d+", "", _simplifier(ligne))] < repetitions
            for mot in MOTIF_MOT.findall(ligne)
        ]
        manques = tuple(m for m in mots if _simplifier(m) not in lus.get(numero, ""))
        if manques:
            pertes.append(Perte(numero, manques, len(mots)))
    return pertes
