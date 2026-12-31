"""Les groupes de documents sur lesquels ragwright fait ses essais.

Chaque corpus a ses documents, ses questions, ses fiches et sa carte. Le reste du
code est le même pour tous.
"""

import json
from collections.abc import Callable
from dataclasses import dataclass
from functools import partial
from pathlib import Path

from ragwright.documents.fichiers import lire_document, lire_sources
from ragwright.documents.modele import Document
from ragwright.documents.rcp import lire_rcp

FICHIER_DOCUMENTS = Path("data/documents/rcp_sections.jsonl")
FICHIER_QUESTIONS = Path("data/questions/travail.jsonl")
DOSSIER_ESSAIS = Path("essais")

# Listes des PDF : les notices techniques et les rapports financiers
SOURCES = {
    "pdf": Path("data/sources_pdf.json"),
    "finance": Path("data/sources_finance.json"),
}
DOSSIER_PDF = Path("data/documents/pdf")
DOSSIER_EXTRAITS = Path("data/documents/extraits")
FICHIER_PROPOSITIONS = Path("data/questions/pdf/propositions.jsonl")
PROPOSITIONS = {
    "pdf": FICHIER_PROPOSITIONS,
    "finance": Path("data/questions/finance/propositions.jsonl"),
}
# Relues par une personne, puis utilisées une seule fois. L'agent ne les voit jamais
CACHEES = {"finance": Path("data/questions/cachees/finance.jsonl")}


@dataclass(frozen=True)
class Corpus:
    """Groupe de documents avec ses questions.

    Attributes:
        nom: Nom utilisé dans les commandes.
        langue: Langue des documents et des questions, pour BM25.
        lire_documents: Lit les documents, à partir du dossier du projet.
        questions: Fichier des questions de travail.
        essais: Dossier des fiches.
        carte: Page des résultats.
        repere: Vrai si un découpage écrit à la main existe.
        objectif: Vrai si un objectif chiffré doit être écrit avant les essais.
        avis_demande: Vrai si chaque question doit avoir été acceptée.
    """

    nom: str
    langue: str
    lire_documents: Callable[[Path], list[Document]]
    questions: Path
    essais: Path
    carte: Path
    repere: bool = False
    objectif: bool = False
    avis_demande: bool = False

    def verifier_questions(self, racine: Path) -> None:
        """Refuse des questions que personne n'a encore acceptées.

        Raises:
            ValueError: Si une question n'a pas d'avis.
        """
        if not self.avis_demande:
            return
        lignes = (racine / self.questions).read_text(encoding="utf-8").splitlines()
        attente = [f["id"] for f in map(json.loads, lignes) if "avis" not in f]
        if attente:
            raise ValueError(f"Questions à valider d'abord : {', '.join(attente)}")


def _lire_rcp(racine: Path) -> list[Document]:
    """Lit les RCP préparés pour rag-medicaments."""
    return lire_rcp(racine / FICHIER_DOCUMENTS)


def lire_extraits(racine: Path, groupe: str = "pdf") -> list[Document]:
    """Relit les PDF de travail déjà extraits.

    Args:
        racine: Dossier du projet.
        groupe: Nom d'une liste de SOURCES.
    """
    return [
        lire_document(racine / DOSSIER_EXTRAITS / f"{source.identifiant}.json")
        for source in lire_sources(racine / SOURCES[groupe], "travail")
    ]


RCP = Corpus(
    nom="rcp",
    langue="french",
    lire_documents=_lire_rcp,
    questions=FICHIER_QUESTIONS,
    essais=DOSSIER_ESSAIS,
    carte=Path("cartes/carte.html"),
    repere=True,
    objectif=True,
)
PDF = Corpus(
    nom="pdf",
    langue="english",
    lire_documents=lire_extraits,
    questions=FICHIER_PROPOSITIONS,
    essais=DOSSIER_ESSAIS / "pdf",
    carte=Path("cartes/carte-pdf.html"),
    avis_demande=True,
)
FINANCE = Corpus(
    nom="finance",
    langue="french",
    lire_documents=partial(lire_extraits, groupe="finance"),
    questions=PROPOSITIONS["finance"],
    essais=DOSSIER_ESSAIS / "finance",
    carte=Path("cartes/carte-finance.html"),
    objectif=True,
    avis_demande=True,
)
CORPUS = {corpus.nom: corpus for corpus in (RCP, PDF, FINANCE)}
