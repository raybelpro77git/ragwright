"""Forme d'une configuration et d'une fiche d'essai, vérifiée par Pydantic."""

from datetime import datetime
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from ragwright.decoupage.modele import Contexte, Strategie
from ragwright.decoupage.tableaux import Tableaux
from ragwright.mesure.mesurer import Etat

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


class Modele(BaseModel):
    """Base commune : aucune valeur inconnue, aucune modification après coup."""

    model_config = ConfigDict(extra="forbid", frozen=True)


class Configuration(Modele):
    """Réglages d'un découpage.

    Attributes:
        strategie: Façon de choisir où couper.
        taille: Nombre maximal de tokens par passage, ou None pour le repère.
        contexte: Ce qui est écrit devant chaque passage.
        tableaux: Façon d'écrire les tableaux. Les fiches de la V0 ne la notaient
            pas : ils étaient laissés tels quels.
    """

    strategie: Strategie
    taille: Literal[128, 256, 512, 1024] | None
    contexte: Contexte
    tableaux: Tableaux = Tableaux.TEL_QUEL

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

    @property
    def nom(self) -> str:
        """Nom à afficher : "Récursif · 256 · nom et titres"."""
        if self.strategie is Strategie.REPERE:
            return NOMS_STRATEGIES[self.strategie]
        contexte = "nom et titres" if self.contexte is Contexte.NOM_ET_TITRES else "nom"
        nom = f"{NOMS_STRATEGIES[self.strategie]} · {self.taille} · {contexte}"
        return nom + NOMS_TABLEAUX[self.tableaux]


REPERE = Configuration(
    strategie=Strategie.REPERE, taille=None, contexte=Contexte.NOM_ET_TITRES
)


class Versions(Modele):
    """Tout ce qu'il faut pour refaire l'essai.

    « code_modifie » vaut vrai si du code n'était pas encore dans un commit.
    « mesure » est la version de la règle qui dit si une question est trouvée ; les
    premières fiches ne la notaient pas.
    """

    commit: str
    code_modifie: bool
    documents: str
    questions: str
    modele: str
    mesure: int = 1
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
    """

    place: int
    score: float
    tokens: int
    document: str
    zones: list[tuple[int, int]]
    contextes: list[tuple[int, int]]
    entetes: list[tuple[int, int]] = []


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
    """Objectif de la V1, écrit avant de voir les autres résultats.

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
