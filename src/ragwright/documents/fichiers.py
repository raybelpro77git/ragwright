"""Enregistrement des documents extraits et liste des PDF utilisés.

Lire un gros PDF prend plusieurs minutes. Le document extrait est donc enregistré
une fois, puis relu à chaque essai.
"""

import hashlib
import json
from dataclasses import asdict, dataclass
from pathlib import Path

from ragwright.documents.modele import Bloc, Document, SorteBloc, Titre


@dataclass(frozen=True)
class Source:
    """PDF utilisé par le projet.

    Attributes:
        identifiant: Nom du fichier, sans « .pdf ».
        nom: Nom écrit devant chaque passage.
        url: Adresse où le PDF a été téléchargé.
        empreinte: SHA-256 du fichier. L'éditeur peut le remplacer à la même
            adresse : les positions ne vaudraient alors plus rien.
        lot: « travail » ou « cache ».
    """

    identifiant: str
    nom: str
    url: str
    empreinte: str
    lot: str


def lire_sources(chemin: Path, lot: str) -> list[Source]:
    """Lit la liste des PDF d'un lot."""
    fiches = json.loads(chemin.read_text(encoding="utf-8"))
    return [Source(**fiche) for fiche in fiches if fiche["lot"] == lot]


def verifier_pdf(chemin: Path, source: Source) -> None:
    """Vérifie que le PDF est exactement celui qui était prévu.

    Raises:
        ValueError: Si le fichier est différent.
    """
    if hashlib.sha256(chemin.read_bytes()).hexdigest() != source.empreinte:
        raise ValueError(f"{chemin.name} n'est pas la version prévue du PDF")


def enregistrer_document(document: Document, chemin: Path) -> None:
    """Enregistre un document extrait, avec ses blocs et ses titres."""
    chemin.parent.mkdir(parents=True, exist_ok=True)
    texte = json.dumps(asdict(document), ensure_ascii=False)
    chemin.write_text(texte, encoding="utf-8", newline="\n")


def lire_document(chemin: Path) -> Document:
    """Relit un document enregistré."""
    fiche = json.loads(chemin.read_text(encoding="utf-8"))
    return Document(
        fiche["identifiant"],
        fiche["nom"],
        fiche["texte"],
        tuple(
            Bloc(**{**bloc, "sorte": SorteBloc(bloc["sorte"])})
            for bloc in fiche["blocs"]
        ),
        tuple(Titre(**titre) for titre in fiche["titres"]),
    )
