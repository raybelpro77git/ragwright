"""Essais de la lecture agrandie : on cherche petit, on lit grand.

Le choix se fait avec les questions de travail de plusieurs corpus. Le réglage choisi
est ensuite comparé une seule fois au réglage actuel, sur les questions cachées. Les
règles sont dans docs/plan-parent.md.
"""

import json
from collections.abc import Callable, Iterator
from pathlib import Path

import numpy as np

from ragwright.essais.atelier import Atelier, obtenir_essai
from ragwright.essais.corpus import Corpus
from ragwright.essais.fichiers import lire_questions
from ragwright.essais.modele import Configuration, Modele
from ragwright.mesure.mesurer import Etat
from ragwright.mesure.tirages import SEUIL, calculer_parts_premier

DOSSIER = Path("essais/parent")
RECHERCHES = (512, 256)
LECTURES = (512, 768, 1000)


class Ligne(Modele):
    """Résultat d'un réglage sur un corpus.

    Attributes:
        corpus: Nom du corpus.
        recherche: Taille maximale des passages cherchés.
        lecture: Taille lue autour de chacun, ou 0 pour le passage seul.
        essai: Numéro de l'essai.
        questions: Nombre de questions.
        trouvees: Questions trouvées pour chaque limite de tokens.
    """

    corpus: str
    recherche: int
    lecture: int
    essai: int
    questions: int
    trouvees: dict[int, int]


class Choix(Modele):
    """Réglage choisi avec les questions de travail."""

    recherche: int
    lecture: int
    trouvees: int
    corpus: list[str]
    lignes: list[Ligne]


class Verdict(Modele):
    """Comparaison du réglage choisi avec le réglage actuel.

    Attributes:
        lignes: Résultats sur chaque corpus, réglage actuel d'abord.
        gagnees: Questions trouvées seulement avec le réglage choisi.
        perdues: Questions trouvées seulement avec le réglage actuel.
        part: Part des tirages au sort où le réglage choisi est premier.
        meilleur: Vrai si cette part atteint le seuil écrit d'avance.
    """

    lignes: list[Ligne]
    gagnees: list[str]
    perdues: list[str]
    part: float
    meilleur: bool


def lire_base(racine: Path, corpus: Corpus) -> Configuration:
    """Donne le réglage que l'agent a choisi sur un corpus."""
    chemin = racine / corpus.essais / "agent/auto-1.json"
    journal = json.loads(chemin.read_text(encoding="utf-8"))
    return Configuration(**journal["configuration"])


def mesurer(
    atelier: Atelier, corpus: Corpus, recherche: int | None, lecture: int
) -> tuple[Ligne, dict[str, bool]]:
    """Mesure un réglage. Seules les deux tailles changent.

    Sans taille de recherche, celle que l'agent a choisie est gardée.

    Returns:
        Le résultat, et pour chaque question si elle est trouvée.
    """
    base = lire_base(atelier.racine, corpus)
    recherche = recherche or base.taille
    fiche = obtenir_essai(
        atelier,
        base.model_copy(update={"taille": recherche, "lecture": lecture}),
        f"Chercher avec {recherche} tokens, lire jusqu'à {lecture or 'la fin'}",
        None,
    )
    ligne = Ligne(
        corpus=corpus.nom,
        recherche=recherche,
        lecture=lecture,
        essai=fiche.numero,
        questions=fiche.resultats.questions,
        trouvees=fiche.resultats.trouvees,
    )
    etats = lire_questions(atelier.essais, fiche.numero)
    return ligne, {f"{corpus.nom}/{q.question}": q.etat is Etat.TROUVEE for q in etats}


def choisir(lignes: list[Ligne]) -> tuple[int, int, int]:
    """Donne la recherche, la lecture et le total du meilleur réglage.

    En cas d'égalité, la lecture la plus courte passe d'abord, puis la recherche avec
    les passages les plus grands.
    """
    totaux: dict[tuple[int, int], int] = {}
    for ligne in lignes:
        if ligne.lecture:
            cle = (ligne.recherche, ligne.lecture)
            totaux[cle] = totaux.get(cle, 0) + ligne.trouvees[1000]
    meilleur = max(totaux, key=lambda c: (totaux[c], -c[1], c[0]))
    return *meilleur, totaux[meilleur]


def essayer(
    ouvrir: Callable[[Corpus], Atelier], corpus: list[Corpus], racine: Path
) -> Iterator[Ligne | Choix]:
    """Lance les six essais sur chaque corpus, puis enregistre le choix.

    Yields:
        Chaque résultat, réglage actuel d'abord, puis le choix.
    """
    lignes = []
    reglages = [(None, 0), *((r, lu) for r in RECHERCHES for lu in LECTURES)]
    for un in corpus:
        atelier = ouvrir(un)
        for reglage in reglages:
            ligne, _ = mesurer(atelier, un, *reglage)
            lignes.append(ligne)
            yield ligne
    recherche, lecture, total = choisir(lignes)
    choix = Choix(
        recherche=recherche,
        lecture=lecture,
        trouvees=total,
        corpus=[c.nom for c in corpus],
        lignes=lignes,
    )
    _enregistrer(racine / DOSSIER / "choix.json", choix)
    yield choix


def comparer(
    ouvrir: Callable[[Corpus], Atelier],
    corpus: Callable[[str], Corpus],
    cacher: Callable[[Corpus], Corpus],
    racine: Path,
) -> Verdict:
    """Compare le réglage choisi au réglage actuel, sur les questions cachées.

    Raises:
        FileNotFoundError: Si aucun réglage n'a encore été choisi.
    """
    texte = (racine / DOSSIER / "choix.json").read_text(encoding="utf-8")
    choix = Choix.model_validate_json(texte)
    lignes = []
    trouvees: list[dict[str, bool]] = [{}, {}]
    for nom in choix.corpus:
        atelier = ouvrir(cacher(corpus(nom)))
        for k, reglage in enumerate(((None, 0), (choix.recherche, choix.lecture))):
            ligne, etats = mesurer(atelier, corpus(nom), *reglage)
            lignes.append(ligne)
            trouvees[k] |= etats
    avant, apres = trouvees
    tableau = np.array([[avant[q], apres[q]] for q in avant])
    part = round(float(calculer_parts_premier(tableau)[1]), 4)
    verdict = Verdict(
        lignes=lignes,
        gagnees=[q for q in avant if apres[q] and not avant[q]],
        perdues=[q for q in avant if avant[q] and not apres[q]],
        part=part,
        meilleur=part >= SEUIL,
    )
    _enregistrer(racine / DOSSIER / "comparaison.json", verdict)
    return verdict


def decrire_verdict(verdict: Verdict) -> str:
    """Dit en une phrase ce que la comparaison montre."""
    if verdict.meilleur:
        return "Le nouveau réglage est meilleur"
    if verdict.part <= round(1 - SEUIL, 4):
        return "Le réglage actuel est meilleur"
    return "Pas de gagnant net"


def _enregistrer(chemin: Path, resultat: Modele) -> None:
    """Écrit un résultat. Le premier n'est jamais remplacé."""
    chemin.parent.mkdir(parents=True, exist_ok=True)
    if not chemin.exists():
        texte = resultat.model_dump_json(indent=2) + "\n"
        chemin.write_text(texte, encoding="utf-8", newline="\n")
