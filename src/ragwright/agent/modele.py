"""Forme des réponses de l'agent, vérifiée par Pydantic."""

from datetime import datetime
from typing import Literal

from pydantic import Field

from ragwright.decoupage.modele import Contexte
from ragwright.decoupage.tableaux import Tableaux
from ragwright.essais.modele import Configuration, Modele
from ragwright.mesure.methodes import Recherche, Reranker


class Reglages(Modele):
    """Liste fermée de ce que l'agent peut choisir. Tout le reste est refusé."""

    strategie: Literal["fixe", "recursif", "titres"]
    taille: Literal[128, 256, 512, 1024]
    contexte: Contexte
    tableaux: Tableaux
    recherche: Recherche
    racines: bool
    reranker: Reranker
    combine: bool

    def convertir(self) -> Configuration:
        """Donne la configuration d'un essai.

        Raises:
            ValueError: Si deux réglages ne vont pas ensemble.
        """
        return Configuration(**self.model_dump())


class Explication(Modele):
    """Cause d'un échec, avec les mots de l'agent.

    Attributes:
        question: Identifiant de la question ratée.
        origine: Partie du RAG qui a échoué.
        explication: Ce qui s'est passé, en une ou deux phrases.
    """

    question: str
    origine: Literal["lecture", "découpage", "recherche", "reranker", "question"]
    explication: str = Field(min_length=1)


class Proposition(Modele):
    """Essai que l'agent veut lancer.

    Attributes:
        probleme: Problème supposé.
        reglages: Tous les réglages de l'essai, même ceux qui ne changent pas.
        raison: Pourquoi ces réglages peuvent aider.
        effet_attendu: Ce qui devrait changer, et ce qui pourrait se perdre.
        sens: Évolution attendue du nombre de questions trouvées.
        trouvees_attendues: Nombre attendu, si l'agent veut en donner un.
    """

    probleme: str = Field(min_length=1)
    reglages: Reglages
    raison: str = Field(min_length=1)
    effet_attendu: str = Field(min_length=1)
    sens: Literal["hausse", "stable", "baisse"]
    trouvees_attendues: int | None = None


class Analyse(Modele):
    """Réponse complète du LLM.

    Attributes:
        explications: Une explication pour chaque question ratée de l'essai montré.
        lectures_suspectes: Tableaux ou pages qui semblent mal lus. L'agent les
            signale, sans pouvoir les corriger.
        proposition: Essai suivant, ou None pour s'arrêter.
        raison_arret: Pourquoi s'arrêter, ou None si un essai est proposé.
    """

    explications: list[Explication]
    lectures_suspectes: list[str] = []
    proposition: Proposition | None = None
    raison_arret: str | None = None


class Appel(Modele):
    """Un appel du LLM, avec ce qu'il a coûté.

    « cout_api » est le prix que cet appel aurait eu avec l'API. Avec un abonnement,
    rien n'est payé en plus.
    """

    modele: str
    tokens_lus: int
    tokens_ecrits: int
    secondes: float
    cout_api: float | None = None


class Tour(Modele):
    """Un passage dans la boucle.

    Attributes:
        essai_lu: Essai dont l'agent a expliqué les échecs.
        analyse: Réponse du LLM.
        appels: Appels du LLM, y compris les réponses refusées par le code.
        remarque: Ce qu'une personne a répondu, en mode guidé. Vide si elle accepte.
        essai: Essai lancé ensuite, ou None.
        trouvees: Questions trouvées par cet essai, à 1 000 tokens lus.
    """

    essai_lu: int
    analyse: Analyse
    appels: list[Appel]
    remarque: str = ""
    essai: int | None = None
    trouvees: int | None = None


class Journal(Modele):
    """Tout ce qu'un lancement de l'agent a fait.

    Attributes:
        nom: Nom du lancement, par exemple « auto-1 ».
        mode: « guide » ou « auto ».
        date: Date de fin.
        depart: Essai de la recette fixe. Il ne compte pas dans les essais.
        tours: Passages dans la boucle, dans l'ordre.
        arret: Pourquoi l'agent s'est arrêté.
        essai_choisi: Meilleur essai, recette comprise. Le code le choisit.
        configuration: Réglages de cet essai.
        consigne: Empreinte de la consigne donnée au LLM.
    """

    nom: str
    mode: Literal["guide", "auto"]
    date: datetime
    depart: int
    tours: list[Tour]
    arret: str
    essai_choisi: int
    configuration: Configuration
    consigne: str
