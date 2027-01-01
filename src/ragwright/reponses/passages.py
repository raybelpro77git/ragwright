"""Prépare ce que le LLM lit pour chaque question, avec plusieurs limites de tokens.

La recherche est celle d'un essai déjà fait. Les mêmes passages servent ensuite à tous
les LLM : seul le LLM change, et on sait si la preuve était dans ce qu'il a lu.
"""

import re
from pathlib import Path

from ragwright.essais.atelier import (
    DOSSIER_CACHE,
    Atelier,
    chercher,
    decouper_tout,
    indexer,
    preparer_lectures,
)
from ragwright.essais.fichiers import lire_fiches
from ragwright.essais.modele import Fiche, Modele
from ragwright.mesure.mesurer import PassageIndexe, contient_preuve
from ragwright.questions.modele import Question

LIMITES = (500, 1000, 2000, 4000)
# Fin d'une ligne ou d'une phrase : on ne coupe pas au milieu d'un nombre
MOTIF_FIN = re.compile(r"\n|(?<=[.!?;:])\s")


class PassageLu(Modele):
    """Passage donné au LLM.

    Attributes:
        document: Identifiant du document.
        zones: Positions du texte lu dans le document, sans les titres ajoutés.
        texte: Texte donné au LLM.
        preuve: Vrai si une preuve entière de la question est dedans.
    """

    document: str
    zones: list[tuple[int, int]]
    texte: str
    preuve: bool


class Lecture(Modele):
    """Ce qui est lu pour une question, pour chaque limite de tokens.

    Attributes:
        question: Identifiant de la question.
        texte: Question posée.
        passages: Passages lus, rangés par limite.
    """

    question: str
    texte: str
    passages: dict[int, list[PassageLu]]


def _couper(indexe: PassageIndexe, tokens: int) -> int | None:
    """Donne l'endroit où arrêter un passage trop long, ou None s'il n'en reste rien."""
    limite = indexe.debuts[tokens]
    texte = indexe.ecrit.texte
    fins = [m.start() for m in MOTIF_FIN.finditer(texte[: limite + 1])]
    debut = indexe.ecrit.places[-len(indexe.passage.zones)][1]
    return fins[-1] if fins and fins[-1] > debut else None


def _est_dans(petit: PassageIndexe, grand: PassageIndexe) -> bool:
    """Dit si un passage est entièrement dans un autre."""
    return petit.passage.document == grand.passage.document and all(
        any(g.debut <= p.debut and p.fin <= g.fin for g in grand.passage.zones)
        for p in petit.passage.zones
    )


def choisir_passages(
    question: Question,
    passages: list[PassageIndexe],
    classement: list[tuple[int, float]],
    limite: int,
) -> list[PassageLu]:
    """Prend les passages dans l'ordre, jusqu'à la limite de tokens.

    Le dernier est coupé à la fin d'une ligne ou d'une phrase. Une lecture qui en
    réunit d'autres les remplace : le LLM ne lit pas deux fois le même texte.
    """
    lus: list[tuple[PassageIndexe, int]] = []
    reste = limite
    for numero, _ in classement:
        indexe = passages[numero]
        fin = len(indexe.ecrit.texte)
        if reste <= 0:
            break
        if indexe.cout > reste:
            # Le texte en plus d'une lecture réunie peut être avant ou après
            coupe = _couper(indexe, reste) if indexe.nouveaux is None else None
            if coupe:
                lus.append((indexe, coupe))
            break
        reste -= indexe.cout
        contenus = [i for i, (autre, _) in enumerate(lus) if _est_dans(autre, indexe)]
        place = contenus[0] if contenus else len(lus)
        lus = [lu for i, lu in enumerate(lus) if i not in contenus]
        lus.insert(place, (indexe, fin))

    resultats = []
    for indexe, fin in lus:
        nom = indexe.passage.document
        places = indexe.ecrit.places[-len(indexe.passage.zones) :]
        resultats.append(
            PassageLu(
                document=nom,
                zones=[
                    (z.debut, min(z.fin, z.debut + fin - place))
                    for z, place in places
                    if place < fin
                ],
                texte=indexe.ecrit.texte[:fin],
                preuve=contient_preuve(
                    indexe.ecrit,
                    tuple(p for p in question.preuves if p.document == nom),
                    fin,
                ),
            )
        )
    return resultats


def trouver_fiche(dossier: Path, numero: int) -> Fiche:
    """Donne un essai fini.

    Raises:
        ValueError: Si l'essai n'existe pas ou n'a pas de résultat.
    """
    for fiche in lire_fiches(dossier):
        if fiche.numero == numero and fiche.resultats:
            return fiche
    raise ValueError(f"L'essai {numero} n'existe pas, ou n'a pas de résultat")


def chercher_passages(
    atelier: Atelier, fiche: Fiche, questions: list[Question] | None = None
) -> list[Lecture]:
    """Refait la recherche d'un essai, et garde plus de passages que lui.

    Args:
        atelier: Documents, questions et modèles.
        fiche: Essai dont on reprend les réglages.
        questions: Questions à chercher, ou None pour celles de l'essai.
    """
    configuration = fiche.configuration
    vue = atelier.preparer_vue(configuration.tableaux, configuration.niveaux)
    if questions is None:
        questions = vue.questions
    atelier.suivre("decoupage", 0, 0)
    indexes = indexer(atelier, vue, decouper_tout(atelier, vue, configuration))
    classements, rangs = chercher(
        atelier,
        configuration,
        [i.ecrit.texte for i in indexes],
        [q.texte for q in questions],
        {},
    )
    lus = preparer_lectures(atelier, vue, configuration, indexes, classements, rangs)
    return [
        Lecture(
            question=question.identifiant,
            texte=question.texte,
            passages={
                limite: choisir_passages(question, passages, classement, limite)
                for limite in LIMITES
            },
        )
        for question, (passages, classement, _) in zip(questions, lus, strict=True)
    ]


def trouver_cache(racine: Path, corpus: str, essai: int) -> Path:
    """Donne le fichier des passages. Il contient du texte : il reste hors de Git."""
    return racine / DOSSIER_CACHE / "reponses" / corpus / f"{essai:04d}.jsonl"


def enregistrer_passages(lectures: list[Lecture], chemin: Path) -> None:
    """Écrit les passages de toutes les questions."""
    chemin.parent.mkdir(parents=True, exist_ok=True)
    texte = "".join(lecture.model_dump_json() + "\n" for lecture in lectures)
    chemin.write_text(texte, encoding="utf-8", newline="\n")


def lire_passages(chemin: Path) -> list[Lecture]:
    """Relit les passages.

    Raises:
        ValueError: S'ils n'ont pas encore été préparés.
    """
    if not chemin.exists():
        raise ValueError("Prépare d'abord les passages : ragwright passages")
    lignes = chemin.read_text(encoding="utf-8").splitlines()
    return [Lecture.model_validate_json(ligne) for ligne in lignes]
