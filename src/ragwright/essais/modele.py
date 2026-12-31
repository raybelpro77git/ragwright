"""Forme d'une configuration et d'une fiche d'essai, vérifiée par Pydantic."""

from datetime import datetime
from enum import StrEnum
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from ragwright.decoupage.modele import Contexte, Strategie
from ragwright.decoupage.tableaux import Tableaux
from ragwright.mesure.embeddings import MODELE
from ragwright.mesure.mesurer import Etat
from ragwright.mesure.methodes import Recherche, Reranker

NOMS_STRATEGIES = {
    Strategie.FIXE: "Taille fixe",
    Strategie.RECURSIF: "Récursif",
    Strategie.TITRES: "Par titres",
    Strategie.REPERE: "Repère",
}


NOMS_TABLEAUX = {
    Tableaux.TEL_QUEL: "",
    Tableaux.ENTETES: " · en-têtes répétés",
    Tableaux.LIGNES: " · lignes réécrites",
}


NOMS_RECHERCHES = {
    Recherche.SENS: "harrier",
    Recherche.MOTS: "BM25",
    Recherche.FUSION: "harrier + BM25",
}


NOMS_RERANKERS = {
    Reranker.AUCUN: "",
    Reranker.BGE: " → BGE",
    Reranker.QWEN: " → Qwen",
}


class Modele(BaseModel):
    """Base commune : aucune valeur inconnue, aucune modification après coup."""

    model_config = ConfigDict(extra="forbid", frozen=True)


class Niveaux(StrEnum):
    """D'où viennent les niveaux des titres."""

    LECTURE = "lecture"  # sommaire du PDF, numéros ou Docling
    TAILLE = "taille"  # taille des lettres dans le PDF


class Configuration(Modele):
    """Réglages d'un découpage et de la recherche.

    Attributes:
        strategie: Façon de choisir où couper.
        taille: Nombre maximal de tokens par passage, ou None pour le repère.
        contexte: Ce qui est écrit devant chaque passage.
        tableaux: Façon d'écrire les tableaux. Les fiches de la V0 ne la notaient
            pas : ils étaient laissés tels quels.
        recherche: Ce qui classe les passages. Avant la V1.5, toujours harrier.
        racines: Vrai si BM25 réduit les mots à leur racine.
        reranker: Modèle qui relit les 50 premiers passages.
        combine: Vrai si l'ordre final fusionne la recherche et le reranker. Faux si
            le reranker décide seul.
        consigne: Consigne donnée à Qwen, en entier. Vide pour celle d'origine.
        niveaux: D'où viennent les niveaux des titres. Avant la V2.2, toujours de la
            lecture.
        lecture: Nombre de tokens lus autour de chaque passage trouvé, ou 0 pour lire
            seulement le passage.
        premiers: Nombre de passages agrandis, en partant du premier. 0 pour tous.
        embeddings: Modèle qui cherche par le sens. Avant la V4.2, toujours harrier.
    """

    strategie: Strategie
    taille: Literal[128, 256, 512, 1024] | None
    contexte: Contexte
    tableaux: Tableaux = Tableaux.TEL_QUEL
    recherche: Recherche = Recherche.SENS
    racines: bool = False
    reranker: Reranker = Reranker.AUCUN
    combine: bool = False
    consigne: str = ""
    niveaux: Niveaux = Niveaux.LECTURE
    lecture: Literal[0, 512, 768, 1000] = 0
    premiers: Literal[0, 1] = 0
    embeddings: str = MODELE

    @model_validator(mode="after")
    def _verifier_repere(self) -> Self:
        """Le repère a déjà sa taille et ses titres : ils ne se règlent pas."""
        if self.strategie is Strategie.REPERE:
            if (
                self.taille is not None
                or self.contexte is not Contexte.NOM_ET_TITRES
                or self.tableaux is not Tableaux.TEL_QUEL
            ):
                raise ValueError("Le repère n'a pas de taille et répète ses titres")
        elif self.taille is None:
            raise ValueError("Il faut une taille : 128, 256, 512 ou 1024")
        return self

    @model_validator(mode="after")
    def _verifier_recherche(self) -> Self:
        """Refuse un réglage qui n'aurait aucun effet."""
        if self.racines and self.recherche is Recherche.SENS:
            raise ValueError("Les racines ne servent qu'avec BM25")
        if self.combine and self.reranker is Reranker.AUCUN:
            raise ValueError("Il faut un reranker pour combiner")
        if self.lecture and self.strategie is Strategie.REPERE:
            raise ValueError("Le repère a déjà ses propres passages")
        if self.premiers and not self.lecture:
            raise ValueError("Il faut une taille de lecture pour agrandir le premier")
        if self.consigne and self.reranker is not Reranker.QWEN:
            raise ValueError("Seul Qwen lit une consigne")
        if self.embeddings != MODELE and self.recherche is Recherche.MOTS:
            raise ValueError("BM25 seul n'utilise pas de modèle d'embeddings")
        return self

    @property
    def nom_embeddings(self) -> str:
        """Nom court du modèle : "harrier" ou "Qwen3-Embedding-0.6B"."""
        return "harrier" if self.embeddings == MODELE else self.embeddings.split("/")[1]

    @property
    def nom_methode(self) -> str:
        """Nom de la recherche, sans la relecture : "harrier + BM25"."""
        nom = NOMS_RECHERCHES[self.recherche]
        return nom.replace("harrier", self.nom_embeddings)

    @property
    def nom_recherche(self) -> str:
        """Nom de la recherche : "harrier + BM25 (racines) → Qwen"."""
        racines = " (racines)" if self.racines else ""
        fin = " combinés" if self.combine else ""
        nom = self.nom_methode + racines
        autre = " (autre consigne)" if self.consigne else ""
        return nom + NOMS_RERANKERS[self.reranker] + autre + fin

    @property
    def recherche_de_base(self) -> bool:
        """Dit si la recherche est harrier seul, comme avant la V1.5."""
        return (
            self.recherche is Recherche.SENS
            and self.reranker is Reranker.AUCUN
            and self.embeddings == MODELE
        )

    @property
    def nom(self) -> str:
        """Nom à afficher : "Récursif · 256 · nom et titres"."""
        fin = "" if self.recherche_de_base else f" · {self.nom_recherche}"
        if self.lecture:
            du = " du premier" if self.premiers else ""
            fin += f" · lire autour{du} jusqu'à {self.lecture}"
        if self.strategie is Strategie.REPERE:
            return NOMS_STRATEGIES[self.strategie] + fin
        contexte = "nom et titres" if self.contexte is Contexte.NOM_ET_TITRES else "nom"
        nom = f"{NOMS_STRATEGIES[self.strategie]} · {self.taille} · {contexte}"
        niveaux = " · niveaux par taille" if self.niveaux is Niveaux.TAILLE else ""
        return nom + NOMS_TABLEAUX[self.tableaux] + niveaux + fin


REPERE = Configuration(
    strategie=Strategie.REPERE, taille=None, contexte=Contexte.NOM_ET_TITRES
)


class Versions(Modele):
    """Tout ce qu'il faut pour refaire l'essai.

    « code_modifie » vaut vrai si du code n'était pas encore dans un commit.
    « mesure » est la version de la règle qui dit si une question est trouvée ; les
    premières fiches ne la notaient pas. « reranker » est vide s'il n'y en a pas.
    """

    commit: str
    code_modifie: bool
    documents: str
    questions: str
    modele: str
    mesure: int = 1
    reranker: str = ""
    paquets: dict[str, str]


class FicheControle(Modele):
    """Résultat d'un contrôle."""

    nom: str
    defauts: int
    total: int
    bloquant: bool


class Resultats(Modele):
    """Chiffres de l'essai.

    Attributes:
        questions: Nombre de questions posées.
        plafond: Questions dont la preuve entière est dans un passage.
        trouvees: Questions trouvées pour chaque limite de tokens.
        trouvees_sans_titres: Pareil, sans demander les titres nécessaires.
        etats: Nombre de questions dans chaque état, à 1 000 tokens.
    """

    questions: int
    plafond: int
    trouvees: dict[int, int]
    trouvees_sans_titres: dict[int, int]
    etats: dict[Etat, int]


class Fiche(Modele):
    """Fiche d'un essai. Elle ne contient jamais le texte des documents.

    Attributes:
        numero: Numéro de l'essai, à partir de 1.
        date: Date et heure du lancement.
        precedent: Essai auquel celui-ci est comparé, ou None.
        changement: Réglages changés depuis le précédent, écrits par le code.
        raison: Pourquoi cet essai a été lancé.
        arret: Contrôles bloquants ratés, ou None si l'essai est allé au bout.
        resultats: Chiffres, ou None si l'essai s'est arrêté.
    """

    numero: int = Field(ge=1)
    date: datetime
    precedent: int | None
    changement: str
    raison: str = Field(min_length=1)
    configuration: Configuration
    versions: Versions
    passages: int
    controles: list[FicheControle]
    arret: str | None
    resultats: Resultats | None
    durees: dict[str, float]


class PassageNote(Modele):
    """Passage noté par ses positions, avec sa place et ses tokens.

    Si les lignes des tableaux sont réécrites, les positions sont celles du document
    réécrit.

    « rangs » donne la place du passage à chaque étape de la recherche, par exemple
    {"harrier": 12, "bm25": 3, "fusion": 5, "reranker": 1}. Un autre modèle que harrier
    est noté « sens ». Une étape manque si elle n'a pas vu le passage. Il est vide pour
    les essais avec harrier seul.
    """

    place: int
    score: float
    tokens: int
    document: str
    zones: list[tuple[int, int]]
    contextes: list[tuple[int, int]]
    entetes: list[tuple[int, int]] = []
    rangs: dict[str, int] = {}


class FicheQuestion(Modele):
    """Résultat d'une question : une ligne de questions.jsonl."""

    question: str
    etat: Etat
    place: int | None
    tokens: int | None
    tokens_sans_titres: int | None
    lus: list[PassageNote]
    meilleur: PassageNote


class Objectif(Modele):
    """Objectif d'un corpus, écrit avant de voir les autres résultats.

    Attributes:
        trouvees: Questions à trouver, à 1 000 tokens lus.
        essais: Nombre maximal d'essais de l'agent.
        raison: Pourquoi cet objectif.
        date: Date où il a été écrit.
        essais_connus: Essais dont le résultat était déjà connu.
    """

    trouvees: int = Field(ge=1)
    essais: int = Field(ge=1)
    raison: str = Field(min_length=1)
    date: datetime
    essais_connus: list[int]
