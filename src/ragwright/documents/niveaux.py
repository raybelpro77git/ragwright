"""Niveaux des titres, retrouvés avec leur aspect dans le PDF.

Docling donne souvent le même niveau à des titres très différents. Leur taille dit
pourtant lequel contient l'autre : un petit titre va sous le dernier titre plus grand.
Le texte du document ne change jamais, seulement le niveau et la zone des titres.
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass, replace
from pathlib import Path

import pdfplumber

from ragwright.documents.modele import Document, Titre

NIVEAU_MAXIMUM = 6
# Deux tailles aussi proches sont la même taille
TOLERANCE_TAILLE = 0.6
PUCES = "■●•·▪◦-–"
# Les premiers mots suffisent pour retrouver un titre dans sa page
MOTS_CHERCHES = 8
# « 3.1.4. Registers », mais pas « 30 juin »
MOTIF_NUMERO = re.compile(r"^(\d{1,2}(?:\.\d{1,2})+)\.?\s|^(\d{1,2})[.)]\s")


@dataclass(frozen=True)
class Aspect:
    """Façon dont un titre est écrit dans le PDF.

    Attributes:
        taille: Taille des lettres, en points.
        puce: Vrai si le titre commence par une puce.
        profondeur: Nombre de parties de son numéro : 2 pour « 3.1 », 0 sans numéro.
    """

    taille: float
    puce: bool = False
    profondeur: int = 0


def _simplifier(mot: str) -> str:
    """Garde seulement les lettres et les chiffres."""
    return "".join(c for c in mot.lower() if c.isalnum())


def _chercher_taille(
    mots: list[tuple[str, float]], cherches: list[str]
) -> float | None:
    """Trouve la taille d'un titre parmi les mots de sa page.

    Un titre est parfois cité dans le texte : on garde l'endroit le plus grand.
    """
    nombre = len(cherches)
    tailles = [
        mots[i][1]
        for i in range(len(mots) - nombre + 1)
        if [mot for mot, _ in mots[i : i + nombre]] == cherches
    ]
    return max(tailles, default=None)


def _decrire(texte: str, taille: float) -> Aspect:
    """Ajoute à la taille ce que le texte du titre montre déjà."""
    numero = MOTIF_NUMERO.match(texte)
    profondeur = (numero[1] or numero[2]).count(".") + 1 if numero else 0
    return Aspect(taille, texte[:1] in PUCES, profondeur)


def lire_aspects(chemin: Path, document: Document) -> list[Aspect | None]:
    """Lit l'aspect de chaque titre, ou None s'il est introuvable dans sa page."""
    pages = {bloc.debut: bloc.page for bloc in document.blocs}
    mots: dict[int, list[tuple[str, float]]] = {}
    aspects: list[Aspect | None] = []
    with pdfplumber.open(chemin) as pdf:
        for titre in document.titres:
            page = pages.get(titre.debut)
            cherches = [s for mot in titre.texte.split() if (s := _simplifier(mot))]
            if page is None or not cherches:
                aspects.append(None)
                continue
            if page not in mots:
                lus = pdf.pages[page - 1].extract_words(
                    use_text_flow=True, extra_attrs=["size"]
                )
                mots[page] = [
                    (simple, mot["size"])
                    for mot in lus
                    if (simple := _simplifier(mot["text"]))
                ]
            taille = _chercher_taille(mots[page], cherches[:MOTS_CHERCHES])
            aspects.append(None if taille is None else _decrire(titre.texte, taille))
    return aspects


def _contient(grand: Aspect, petit: Aspect) -> bool:
    """Dit si un titre contient le suivant, d'après leur aspect."""
    if abs(grand.taille - petit.taille) > TOLERANCE_TAILLE:
        return grand.taille > petit.taille
    if grand.puce or petit.puce:
        return petit.puce and not grand.puce
    # À la même taille, « 3.1 » contient « 3.1.4 », qui contient un titre sans numéro.
    # Mais une annexe sans numéro n'est pas dans le chapitre « 4 »
    if petit.profondeur == 0:
        return grand.profondeur > 1
    return 0 < grand.profondeur < petit.profondeur


def deduire_niveaux(aspects: Sequence[Aspect | None]) -> list[int | None]:
    """Donne le niveau de chaque titre, avec les titres écrits avant lui."""
    ouverts: list[Aspect] = []
    niveaux: list[int | None] = []
    for aspect in aspects:
        if aspect is None:
            niveaux.append(None)
            continue
        while ouverts and not _contient(ouverts[-1], aspect):
            ouverts.pop()
        ouverts.append(aspect)
        niveaux.append(min(len(ouverts), NIVEAU_MAXIMUM))
    return niveaux


def changer_niveaux(document: Document, niveaux: Sequence[int]) -> Document:
    """Donne le même document, avec d'autres niveaux et donc d'autres zones."""
    titres: list[Titre] = []
    for rang, (titre, niveau) in enumerate(zip(document.titres, niveaux, strict=True)):
        suivants = zip(document.titres[rang + 1 :], niveaux[rang + 1 :], strict=True)
        fin = next(
            (autre.debut for autre, n in suivants if n <= niveau), len(document.texte)
        )
        titres.append(replace(titre, niveau=niveau, fin=fin))
    return replace(document, titres=tuple(titres))


def corriger_niveaux(chemin: Path, document: Document) -> Document:
    """Donne le document avec les niveaux trouvés dans son PDF.

    Un titre introuvable garde son niveau de lecture.

    Args:
        chemin: Fichier PDF.
        document: Document déjà lu. Il n'est pas modifié.
    """
    niveaux = deduire_niveaux(lire_aspects(chemin, document))
    return changer_niveaux(
        document,
        [n or t.niveau for n, t in zip(niveaux, document.titres, strict=True)],
    )
