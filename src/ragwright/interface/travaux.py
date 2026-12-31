"""Lance un essai ou l'ajout d'un modèle depuis l'interface, et suit son avancement.

Un seul travail tourne à la fois : la carte graphique n'a pas la place pour deux. Un
essai est fait par la même fonction que dans le terminal, donc avec le même résultat.
"""

import threading
import time
import traceback
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Literal

import numpy as np
from pydantic import Field, ValidationError

from ragwright.decoupage.modele import Contexte
from ragwright.decoupage.tableaux import Tableaux
from ragwright.essais.atelier import (
    Atelier,
    garder_a_jour,
    lancer_essai,
    ouvrir_atelier,
)
from ragwright.essais.corpus import Corpus
from ragwright.essais.fichiers import lire_fiches, lire_questions
from ragwright.essais.modele import Configuration, Fiche, Modele, Niveaux
from ragwright.mesure.catalogue import (
    Carte,
    Depot,
    Examen,
    Suivi,
    essayer,
    juger,
    lire_carte,
    lire_depot,
    nettoyer_nom,
    telecharger,
)
from ragwright.mesure.embeddings import (
    Vectoriseur,
    creer_tokeniseur,
    creer_vectoriseur,
)
from ragwright.mesure.mesurer import Etat
from ragwright.mesure.methodes import Recherche, Reranker
from ragwright.mesure.modeles import (
    ModeleEmbeddings,
    ajouter_modele,
    lire_modeles,
    trouver_modele,
    verifier_taille,
)
from ragwright.mesure.rerankers import Relecteur, creer_relecteur
from ragwright.mesure.tirages import comparer_deux


class Reglages(Modele):
    """Réglages qu'une personne peut choisir. Le repère n'en fait pas partie."""

    strategie: Literal["fixe", "recursif", "titres"]
    taille: Literal[128, 256, 512, 1024]
    contexte: Contexte
    tableaux: Tableaux
    recherche: Recherche
    racines: bool
    reranker: Reranker
    combine: bool
    niveaux: Niveaux
    lecture: Literal[0, 512, 768, 1000]
    premiers: Literal[0, 1]
    embeddings: str


class Demande(Modele):
    """Essai demandé depuis la page.

    Attributes:
        depart: Essai dont on part, et auquel le résultat sera comparé.
        reglages: Tous les réglages, même ceux qui ne changent pas.
        raison: Pourquoi cet essai.
    """

    depart: int
    reglages: Reglages
    raison: str = Field(min_length=3, max_length=1000)


class DemandeModele(Modele):
    """Modèle à ajouter, dans la version que la page a montrée."""

    nom: str
    version: str


class Bilan(Modele):
    """Nouvel essai comparé à son point de départ, question par question.

    « nette » vaut faux si l'écart peut venir du hasard du choix des questions.
    """

    trouvees: int
    avant: int
    gagnees: list[str]
    perdues: list[str]
    nette: bool


class Travail(Modele):
    """Avancement d'un travail, tel que la page le montre.

    Attributes:
        sorte: Essai, ou ajout d'un modèle.
        groupe: Groupe de documents d'un essai, ou vide.
        depart: Essai de départ, ou None.
        modele: Modèle à ajouter, ou vide.
        etat: Où en est le travail.
        etape: Étape en cours, ou dernière étape commencée.
        fait: Ce qui est fini dans cette étape.
        total: Total de cette étape, ou 0 s'il n'est pas connu.
        secondes: Temps écoulé.
        essai: Numéro de la fiche écrite, ou None.
        bilan: Comparaison avec le départ, à la fin.
        message: Ce qui a mal tourné, ou vide.
    """

    sorte: Literal["essai", "modele"]
    groupe: str = ""
    depart: int | None = None
    modele: str = ""
    etat: Literal["en_cours", "fini", "arrete", "erreur"] = "en_cours"
    etape: str = "preparation"
    fait: int = 0
    total: int = 0
    secondes: float = 0
    essai: int | None = None
    bilan: Bilan | None = None
    message: str = ""


class TravailArrete(Exception):
    """La personne a demandé d'arrêter le travail."""


@dataclass(frozen=True)
class Outils:
    """Modèles, site et carte graphique. Les tests les remplacent par des faux."""

    creer_tokeniseur: Callable[[], Callable[[str], list[int]]] = creer_tokeniseur
    creer_vectoriseur: Callable[..., Vectoriseur] = creer_vectoriseur
    creer_relecteur: Callable[[Reranker, str], Relecteur] = creer_relecteur
    lire_depot: Callable[[str], Depot] = lire_depot
    lire_carte: Callable[[], Carte | None] = lire_carte
    telecharger: Callable[[Depot, Suivi], None] = telecharger
    essayer: Callable[..., ModeleEmbeddings] = essayer


def preparer_configuration(depart: Fiche, reglages: Reglages) -> Configuration:
    """Donne la configuration demandée.

    La consigne de Qwen n'est pas dans la page : elle est reprise de l'essai de départ,
    tant que Qwen est utilisé.

    Raises:
        ValueError: Si deux réglages ne vont pas ensemble.
    """
    qwen = reglages.reranker is Reranker.QWEN
    consigne = depart.configuration.consigne if qwen else ""
    try:
        return Configuration(**reglages.model_dump(), consigne=consigne)
    except ValidationError as erreur:
        # Le message de Pydantic commence par « Value error, » et finit par un lien
        details = [str(d["ctx"]["error"]) for d in erreur.errors() if "ctx" in d]
        raise ValueError(" ; ".join(details) or "Réglages impossibles") from erreur


def comparer(dossier: Path, avant: int, apres: Fiche) -> Bilan:
    """Compare deux essais sur les mêmes questions."""

    def lire(numero: int) -> dict[str, bool]:
        return {
            ligne.question: ligne.etat is Etat.TROUVEE
            for ligne in lire_questions(dossier, numero)
        }

    ancien, nouveau = lire(avant), lire(apres.numero)
    ecart = comparer_deux(
        np.array(list(ancien.values())), np.array([nouveau[nom] for nom in ancien])
    )
    return Bilan(
        trouvees=sum(nouveau.values()),
        avant=sum(ancien.values()),
        gagnees=[nom for nom in ancien if nouveau[nom] and not ancien[nom]],
        perdues=[nom for nom in ancien if ancien[nom] and not nouveau[nom]],
        nette=ecart.nette,
    )


@dataclass
class Lanceur:
    """Fait un travail à la fois, à côté de la page.

    Les modèles restent chargés entre deux essais : seul le premier attend.
    """

    racine: Path
    outils: Outils = field(default_factory=Outils)

    def __post_init__(self) -> None:
        """Prépare un lanceur sans travail."""
        self._verrou = threading.Lock()
        self._travail: Travail | None = None
        self._debut = 0.0
        self._arreter = threading.Event()
        self._ateliers: dict[str, tuple[int, Atelier]] = {}
        self._modeles: tuple | None = None

    def lire(self) -> Travail | None:
        """Donne l'avancement du dernier travail, ou None s'il n'y en a pas eu."""
        with self._verrou:
            travail = self._travail
            if travail and travail.etat == "en_cours":
                secondes = round(time.monotonic() - self._debut, 1)
                return travail.model_copy(update={"secondes": secondes})
            return travail

    def lancer(self, corpus: Corpus, demande: Demande) -> Travail:
        """Commence un essai, sans attendre sa fin.

        Raises:
            KeyError: Si l'essai de départ n'existe pas.
            ValueError: Si un essai tourne déjà, ou si les réglages sont impossibles.
        """
        fiches = {f.numero: f for f in lire_fiches(self.racine / corpus.essais)}
        configuration = preparer_configuration(fiches[demande.depart], demande.reglages)
        modele = trouver_modele(self.racine, configuration.embeddings)
        verifier_taille(modele, configuration.taille)
        travail = Travail(sorte="essai", groupe=corpus.nom, depart=demande.depart)
        return self._commencer(
            travail, lambda: self._faire_essai(corpus, demande, configuration)
        )

    def examiner(self, nom: str) -> Examen:
        """Lit la fiche d'un modèle et dit si on peut l'ajouter.

        Raises:
            ValueError: Si le nom est faux ou si le site ne répond pas.
        """
        depot = self.outils.lire_depot(nettoyer_nom(nom))
        return self._juger(depot)

    def _juger(self, depot: Depot) -> Examen:
        """Juge un dépôt, avec les modèles déjà ajoutés."""
        examen = juger(depot, self.outils.lire_carte())
        if depot.nom in {modele.nom for modele in lire_modeles(self.racine)}:
            refus = [*examen.refus, "Il est déjà dans ta liste."]
            return examen.model_copy(update={"refus": refus})
        return examen

    def ajouter(self, demande: DemandeModele) -> Travail:
        """Commence à télécharger un modèle, sans attendre la fin.

        Le modèle est examiné une seconde fois ici : la page ne décide de rien.

        Raises:
            ValueError: Si le modèle est refusé ou a changé, ou si un travail tourne.
        """
        depot = self.outils.lire_depot(nettoyer_nom(demande.nom))
        examen = self._juger(depot)
        if examen.refus:
            raise ValueError(" ".join(examen.refus))
        if depot.version != demande.version:
            raise ValueError("Ce modèle vient de changer : vérifie-le encore une fois")
        travail = Travail(sorte="modele", modele=depot.nom)
        return self._commencer(travail, lambda: self._faire_ajout(depot, examen.modele))

    def _commencer(self, travail: Travail, faire: Callable[[], None]) -> Travail:
        """Fait un travail dans un fil à part : la page continue de répondre."""
        with self._verrou:
            if self._travail and self._travail.etat == "en_cours":
                raise ValueError("Un travail est déjà en cours : attends sa fin")
            self._travail = travail
            self._debut = time.monotonic()
            self._arreter.clear()
        threading.Thread(target=self._travailler, args=(faire,), daemon=True).start()
        return travail

    def arreter(self) -> None:
        """Demande l'arrêt. Un essai s'arrête à la fin de la question en cours."""
        self._arreter.set()

    def _noter(self, **changements: object) -> None:
        """Change l'avancement montré par la page."""
        with self._verrou:
            secondes = round(time.monotonic() - self._debut, 1)
            self._travail = self._travail.model_copy(
                update={**changements, "secondes": secondes}
            )

    def _suivre(self, etape: str, fait: int, total: int) -> None:
        """Note une étape, ou arrête le travail si la personne l'a demandé."""
        if self._arreter.is_set():
            raise TravailArrete
        self._noter(etape=etape, fait=fait, total=total)

    def _ouvrir(self, corpus: Corpus) -> Atelier:
        """Ouvre les documents, avec des modèles partagés par tous les groupes."""
        if self._modeles is None:
            self._modeles = (
                self.outils.creer_tokeniseur(),
                self.outils.creer_vectoriseur(),
            )
        modifie = (self.racine / corpus.questions).stat().st_mtime_ns
        connu = self._ateliers.get(corpus.nom)
        if connu and connu[0] == modifie:
            return connu[1]
        relecteurs, autres = {}, {}
        if self._ateliers:
            premier = next(iter(self._ateliers.values()))[1]
            relecteurs, autres = premier.relecteurs, premier.autres
        atelier = replace(
            ouvrir_atelier(self.racine, *self._modeles, corpus),
            charger=self.outils.creer_relecteur,
            charger_embeddings=self.outils.creer_vectoriseur,
            autres=autres,
            relecteurs=relecteurs,
            suivre=self._suivre,
        )
        self._ateliers[corpus.nom] = (modifie, atelier)
        return atelier

    def _travailler(self, faire: Callable[[], None]) -> None:
        """Fait le travail. Toute erreur est montrée dans la page."""
        try:
            self._suivre("preparation", 0, 0)
            faire()
        except TravailArrete:
            self._noter(etat="arrete")
        except Exception as erreur:
            # Le détail reste dans le terminal, pour pouvoir chercher la cause
            if not isinstance(erreur, ValueError):
                traceback.print_exc()
            self._noter(etat="erreur", message=str(erreur) or type(erreur).__name__)

    def _faire_essai(
        self, corpus: Corpus, demande: Demande, configuration: Configuration
    ) -> None:
        """Fait un essai et le compare à son départ."""
        atelier = self._ouvrir(corpus)
        a_jour = garder_a_jour(atelier, lire_fiches(atelier.essais))
        if demande.depart not in {fiche.numero for fiche in a_jour}:
            raise ValueError(
                "Les documents ou les questions ont changé depuis l'essai de départ : "
                "choisis-en un autre"
            )
        for fiche in a_jour:
            if fiche.configuration == configuration:
                raise ValueError(f"C'est déjà l'essai {fiche.numero}")
        fiche = lancer_essai(
            atelier, configuration, demande.raison.strip(), demande.depart
        )
        if fiche.resultats is None:
            self._noter(
                etat="erreur",
                essai=fiche.numero,
                message=f"Un contrôle a arrêté l'essai : {fiche.arret}",
            )
            return
        bilan = comparer(atelier.essais, demande.depart, fiche)
        self._noter(etat="fini", essai=fiche.numero, bilan=bilan)

    def _faire_ajout(self, depot: Depot, modele: ModeleEmbeddings) -> None:
        """Télécharge un modèle, vérifie qu'il marche, puis l'ajoute à la liste."""
        self.outils.telecharger(depot, self._suivre)
        self._suivre("verification", 0, 0)
        verifie = self.outils.essayer(modele, self.outils.creer_vectoriseur)
        self._suivre("verification", 0, 0)
        ajouter_modele(self.racine, verifie)
        self._noter(etat="fini")
