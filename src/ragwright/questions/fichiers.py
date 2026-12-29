"""Enregistrement et lecture des questions, avec leurs preuves relues."""

import json
from pathlib import Path

from ragwright.documents.modele import Document
from ragwright.questions.modele import Preuve, Question, Zone


def enregistrer_questions(
    questions: list[Question], documents: dict[str, Document], chemin: Path
) -> None:
    """Enregistre des questions, sans le texte des documents.

    Args:
        questions: Questions à enregistrer.
        documents: Documents cités par les preuves, rangés par identifiant.
        chemin: Fichier JSONL à écrire, avec une question par ligne.
    """
    chemin.parent.mkdir(parents=True, exist_ok=True)
    with chemin.open("w", encoding="utf-8", newline="\n") as fichier:
        for question in questions:
            fiche = {
                "id": question.identifiant,
                "type": question.type,
                "difficulte": question.difficulte,
                "question": question.texte,
                "preuves": [
                    {
                        "document": preuve.document,
                        # Les positions ne valent que pour ce texte exact
                        "empreinte": documents[preuve.document].empreinte,
                        "reponse": [preuve.reponse.debut, preuve.reponse.fin],
                        "contextes": [[z.debut, z.fin] for z in preuve.contextes],
                    }
                    for preuve in question.preuves
                ],
            }
            fichier.write(json.dumps(fiche, ensure_ascii=False) + "\n")


def _lire_preuve(fiche: dict, documents: dict[str, Document]) -> Preuve:
    """Lit une preuve et vérifie que ses positions sont encore valables."""
    document = documents.get(fiche["document"])
    if document is None:
        raise ValueError(f"Document {fiche['document']} absent")
    if document.empreinte != fiche["empreinte"]:
        raise ValueError(
            f"Le document {document.identifiant} a changé : ses preuves sont à refaire"
        )

    preuve = Preuve(
        document=document.identifiant,
        reponse=Zone(*fiche["reponse"]),
        contextes=tuple(Zone(*zone) for zone in fiche["contextes"]),
    )
    if any(z.fin > len(document.texte) for z in (preuve.reponse, *preuve.contextes)):
        raise ValueError(f"Preuve hors du document {document.identifiant}")
    return preuve


def charger_questions(chemin: Path, documents: dict[str, Document]) -> list[Question]:
    """Charge des questions et refuse celles dont le document a changé.

    Args:
        chemin: Fichier écrit par enregistrer_questions.
        documents: Documents cités par les preuves, rangés par identifiant.

    Returns:
        Les questions, dans l'ordre du fichier.

    Raises:
        ValueError: Si une question n'a pas de preuve, si un document manque ou
            a changé, ou si une position en sort.
    """
    questions = []
    with chemin.open(encoding="utf-8") as fichier:
        for ligne in fichier:
            fiche = json.loads(ligne)
            if not fiche["preuves"]:
                raise ValueError(f"Question {fiche['id']} sans preuve")
            questions.append(
                Question(
                    identifiant=fiche["id"],
                    type=fiche["type"],
                    difficulte=fiche["difficulte"],
                    texte=fiche["question"],
                    preuves=tuple(
                        _lire_preuve(preuve, documents) for preuve in fiche["preuves"]
                    ),
                )
            )
    return questions
