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
PREMIER_CHOIX = "choix.json"
SECOND_CHOIX = "choix-premier-agrandi.json"
RECHERCHES = (512, 256)
LECTURES = (512, 768, 1000)
# Essais ajoutés après les six premiers : seul le premier passage est agrandi
LECTURES_DU_PREMIER = (512, 768)

# Taille cherchée (None pour celle de l'agent), taille lue, passages agrandis
Reglage = tuple[int | None, int, int]


class Ligne(Modele):
    """Résultat d'un réglage sur un corpus.

    Attributes:
        corpus: Nom du corpus.
        recherche: Taille maximale des passages cherchés.
        lecture: Taille lue autour de chacun, ou 0 pour le passage seul.
        premiers: Nombre de passages agrandis, ou 0 pour tous.
        essai: Numéro de l'essai.
        questions: Nombre de questions.
        trouvees: Questions trouvées pour chaque limite de tokens.
    """

    corpus: str
    recherche: int
    lecture: int
    premiers: int = 0
    essai: int
    questions: int
    trouvees: dict[int, int]


class Choix(Modele):
    """Réglage choisi avec les questions de travail.

    « recherche » est vide si chaque corpus garde la taille choisie par l'agent.
    """

    recherche: int | None
    lecture: int
    premiers: int = 0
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
    atelier: Atelier,
    corpus: Corpus,
    recherche: int | None,
    lecture: int,
    premiers: int = 0,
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
        base.model_copy(
            update={"taille": recherche, "lecture": lecture, "premiers": premiers}
        ),
        f"Chercher avec {recherche} tokens, lire {lecture or 'le passage seul'}",
        None,
    )
    ligne = Ligne(
        corpus=corpus.nom,
        recherche=recherche,
        lecture=lecture,
        premiers=premiers,
        essai=fiche.numero,
        questions=fiche.resultats.questions,
        trouvees=fiche.resultats.trouvees,
    )
    etats = lire_questions(atelier.essais, fiche.numero)
    return ligne, {f"{corpus.nom}/{q.question}": q.etat is Etat.TROUVEE for q in etats}


def choisir(lignes: list[Ligne]) -> tuple[Reglage, int]:
    """Donne le meilleur réglage et son total de questions trouvées.

    En cas d'égalité, la lecture la plus courte passe d'abord, puis la recherche avec
    les passages les plus grands.
    """
    totaux: dict[Reglage, int] = {}
    for ligne in lignes:
        if ligne.lecture:
            # Le premier est agrandi sans changer la taille cherchée par l'agent
            recherche = None if ligne.premiers else ligne.recherche
            cle = (recherche, ligne.lecture, ligne.premiers)
            totaux[cle] = totaux.get(cle, 0) + ligne.trouvees[1000]
    meilleur = max(totaux, key=lambda c: (totaux[c], -c[1], c[0] or 0))
    return meilleur, totaux[meilleur]


def essayer(
    ouvrir: Callable[[Corpus], Atelier],
    corpus: list[Corpus],
    racine: Path,
    du_premier: bool = False,
) -> Iterator[Ligne | Choix]:
    """Lance les essais sur chaque corpus, puis enregistre le choix.

    Args:
        ouvrir: Prépare les documents et les questions d'un corpus.
        corpus: Corpus utilisés pour choisir.
        racine: Dossier du projet.
        du_premier: Vrai pour les deux essais ajoutés, où seul le premier passage est
            agrandi. Le choix se fait alors parmi les huit essais.

    Yields:
        Chaque résultat, réglage actuel d'abord, puis le choix.
    """
    lignes = []
    reglages: list[Reglage] = [(None, 0, 0)]
    if du_premier:
        reglages += [(None, lu, 1) for lu in LECTURES_DU_PREMIER]
    else:
        reglages += [(r, lu, 0) for r in RECHERCHES for lu in LECTURES]
    for un in corpus:
        atelier = ouvrir(un)
        for reglage in reglages:
            ligne, _ = mesurer(atelier, un, *reglage)
            lignes.append(ligne)
            yield ligne
    if du_premier:
        lignes = lire_choix(racine / DOSSIER / PREMIER_CHOIX).lignes + lignes
    (recherche, lecture, premiers), total = choisir(lignes)
    choix = Choix(
        recherche=recherche,
        lecture=lecture,
        premiers=premiers,
        trouvees=total,
        corpus=[c.nom for c in corpus],
        lignes=lignes,
    )
    nom = SECOND_CHOIX if du_premier else PREMIER_CHOIX
    _enregistrer(racine / DOSSIER / nom, choix)
    yield choix


def lire_choix(chemin: Path) -> Choix:
    """Relit un choix enregistré."""
    return Choix.model_validate_json(chemin.read_text(encoding="utf-8"))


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
    second = racine / DOSSIER / SECOND_CHOIX
    choix = lire_choix(second if second.exists() else racine / DOSSIER / PREMIER_CHOIX)
    choisi = (choix.recherche, choix.lecture, choix.premiers)
    lignes = []
    trouvees: list[dict[str, bool]] = [{}, {}]
    for nom in choix.corpus:
        atelier = ouvrir(cacher(corpus(nom)))
        for k, reglage in enumerate(((None, 0, 0), choisi)):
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
