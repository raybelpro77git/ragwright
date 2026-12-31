"""Mesure la recherche de preuves oubliées, sur des questions déjà corrigées.

Une seule preuve de chaque question est donnée. Les autres servent de corrigé. Les
règles sont dans docs/plan-questions.md.
"""

import json
import random
import re
from collections.abc import Iterator
from pathlib import Path

from ragwright.agent.preuves import PreuveProposee, Recherche, se_touchent
from ragwright.essais.modele import Modele
from ragwright.questions.modele import Preuve, Question

DOSSIER = Path("essais/oublis")
# Preuves vraiment oubliées au départ, puis ajoutées après un essai, avec le début de
# leur réponse. Les corrections d'une preuve trop stricte n'y sont pas : l'endroit était
# déjà connu
OUBLIEES = {
    "finance": {"f026": [75834], "f035": [56616, 94553]},
    "finance-cachees": {"fc013": [140038], "fc019": [70537]},
    "pdf": {"p048": [1103657], "p060": [47588]},
}
GROUPES_MESURES = {"finance-cachees": "finance", "pdf": "pdf"}
GRAINE = 2026
NOMBRE_A_JUGER = 10
FICHIER_JUGEMENT = "jugement.jsonl"
# Certaines de nos réponses disent où chercher : « (159 dans la note 11.1.4) »
MOTIF_INDICE = re.compile(r"\s*\([^)]*\b(?:ligne|note)\b[^)]*\)")


def retirer_indices(attendu: str) -> str:
    """Retire d'une réponse attendue ce qui aiderait à trouver les autres endroits."""
    return MOTIF_INDICE.sub("", attendu)


class Bilan(Modele):
    """Résultat du test.

    Attributes:
        questions: Questions relues.
        connues: Autres endroits du corrigé.
        lisibles: Ceux qui étaient dans les passages donnés au LLM.
        retrouvees: Ceux que le LLM a proposés.
        ratees: Questions où il en manque au moins un.
        nouvelles: Endroits proposés qui ne sont pas dans le corrigé.
    """

    questions: int
    connues: int
    lisibles: int
    retrouvees: int
    ratees: list[str]
    nouvelles: int


def lister_autres(question: Question) -> list[Preuve]:
    """Donne les endroits d'une question, sans le premier ni les doublons.

    Deux preuves peuvent avoir la même réponse avec d'autres contextes.
    """
    gardees = [question.preuves[0]]
    for preuve in question.preuves[1:]:
        if not any(
            preuve.document == autre.document
            and preuve.reponse.debut < autre.reponse.fin
            and autre.reponse.debut < preuve.reponse.fin
            for autre in gardees
        ):
            gardees.append(preuve)
    return gardees[1:]


def noter(questions: list[Question], recherches: list[Recherche]) -> Bilan:
    """Compare les endroits proposés au corrigé."""
    par_question = {recherche.question: recherche for recherche in recherches}
    connues = lisibles = retrouvees = nouvelles = 0
    ratees = []
    for question in questions:
        recherche = par_question[question.identifiant]
        autres = lister_autres(question)
        connues += len(autres)
        lisibles += sum(
            any(
                document == autre.document
                and debut < autre.reponse.fin
                and autre.reponse.debut < fin
                for document, debut, fin in recherche.lus
            )
            for autre in autres
        )
        trouves = [
            any(se_touchent(autre, proposee) for proposee in recherche.proposees)
            for autre in autres
        ]
        retrouvees += sum(trouves)
        if not all(trouves):
            ratees.append(question.identifiant)
        nouvelles += len(lister_nouvelles(question, recherche))
    return Bilan(
        questions=len(questions),
        connues=connues,
        lisibles=lisibles,
        retrouvees=retrouvees,
        ratees=ratees,
        nouvelles=nouvelles,
    )


def lire_recherches(chemin: Path) -> list[Recherche]:
    """Relit les questions déjà traitées, pour reprendre après un arrêt."""
    if not chemin.exists():
        return []
    lignes = chemin.read_text(encoding="utf-8").splitlines()
    return [Recherche.model_validate_json(ligne) for ligne in lignes]


def garder_recherches(
    chemin: Path, nouvelles: Iterator[Recherche]
) -> Iterator[Recherche]:
    """Écrit chaque résultat dès qu'il arrive."""
    chemin.parent.mkdir(parents=True, exist_ok=True)
    with chemin.open("a", encoding="utf-8", newline="\n") as fichier:
        for recherche in nouvelles:
            fichier.write(recherche.model_dump_json() + "\n")
            fichier.flush()
            yield recherche


def est_retrouvee(question: Question, debut: int, recherche: Recherche) -> bool:
    """Dit si une preuve précise, repérée par son début, a été proposée."""
    preuve = next(p for p in question.preuves if p.reponse.debut == debut)
    return any(se_touchent(preuve, proposee) for proposee in recherche.proposees)


def lister_nouvelles(question: Question, recherche: Recherche) -> list[PreuveProposee]:
    """Donne les endroits proposés qui ne sont pas dans le corrigé."""
    return [
        proposee
        for proposee in recherche.proposees
        if not any(se_touchent(preuve, proposee) for preuve in question.preuves)
    ]


def tirer_nouvelles(
    groupes: dict[str, tuple[list[Question], list[Recherche]]], chemin: Path
) -> list[dict]:
    """Tire des endroits nouveaux au sort, ou relit le tirage déjà fait.

    Args:
        groupes: Questions et résultats de chaque groupe de mesure.
        chemin: Fichier du tirage. Il n'est écrit qu'une fois, et garde les avis.

    Returns:
        Une fiche par endroit, avec sa question et son avis s'il existe.
    """
    if chemin.exists():
        return [json.loads(x) for x in chemin.read_text(encoding="utf-8").splitlines()]
    toutes = []
    for groupe, (questions, recherches) in groupes.items():
        par_question = {recherche.question: recherche for recherche in recherches}
        for question in questions:
            nouvelles = lister_nouvelles(question, par_question[question.identifiant])
            toutes += [
                {
                    "id": f"{question.identifiant}-{rang}",
                    "groupe": groupe,
                    "question": question.identifiant,
                    "preuve": nouvelle.model_dump(mode="json"),
                }
                for rang, nouvelle in enumerate(nouvelles, start=1)
            ]
    tirage = random.Random(GRAINE).sample(toutes, NOMBRE_A_JUGER)
    texte = "".join(json.dumps(x, ensure_ascii=False) + "\n" for x in tirage)
    chemin.write_text(texte, encoding="utf-8", newline="\n")
    return tirage
