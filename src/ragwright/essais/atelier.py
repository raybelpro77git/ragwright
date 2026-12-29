"""Prépare ce qui sert à tous les essais et lance un essai complet."""

import hashlib
import subprocess
import time
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

from ragwright.controles.controler import controler
from ragwright.decoupage.decouper import decouper_document
from ragwright.decoupage.jetons import Jetons
from ragwright.decoupage.modele import Passage, Strategie, ecrire_passage
from ragwright.decoupage.repere import lire_repere
from ragwright.documents.modele import Document
from ragwright.documents.rcp import lire_rcp
from ragwright.essais.fichiers import enregistrer_essai, lire_fiches, lire_objectif
from ragwright.essais.modele import (
    Configuration,
    Fiche,
    FicheControle,
    FicheQuestion,
    PassageNote,
    Resultats,
    Versions,
)
from ragwright.mesure.embeddings import (
    CONSIGNE_QUESTION,
    MODELE,
    VERSION_MODELE,
    Vectoriseur,
    vectoriser_avec_cache,
)
from ragwright.mesure.mesurer import (
    BUDGETS,
    VERSION_MESURE,
    PassageIndexe,
    ResultatQuestion,
    mesurer_question,
    nettoyer_preuves,
)
from ragwright.mesure.recherche import classer_passages
from ragwright.questions.fichiers import charger_questions
from ragwright.questions.modele import Question

FICHIER_DOCUMENTS = Path("data/documents/rcp_sections.jsonl")
FICHIER_REPERE = Path("data/documents/repere_passages.jsonl")
FICHIER_QUESTIONS = Path("data/questions/travail.jsonl")
DOSSIER_CACHE = Path("data/cache")
DOSSIER_ESSAIS = Path("essais")

PAQUETS = ("torch", "sentence-transformers", "transformers", "qdrant-client", "numpy")


@dataclass(frozen=True)
class Atelier:
    """Ce qui ne change pas d'un essai à l'autre.

    Attributes:
        racine: Dossier du projet.
        documents: Documents découpés, rangés par identifiant.
        questions: Questions posées.
        empreinte_questions: Empreinte du fichier des questions.
        jetons: Tokens de chaque document.
        tokeniseur: Donne le début de chaque token d'un texte.
        vectoriseur: Transforme des textes en vecteurs.
    """

    racine: Path
    documents: dict[str, Document]
    questions: list[Question]
    empreinte_questions: str
    jetons: dict[str, Jetons]
    tokeniseur: Callable[[str], list[int]]
    vectoriseur: Vectoriseur


def _calculer_empreinte(textes: list[str]) -> str:
    """Résume des textes en 16 caractères, pour savoir s'ils ont changé."""
    return hashlib.sha256("\n".join(textes).encode()).hexdigest()[:16]


def ouvrir_atelier(
    racine: Path,
    tokeniseur: Callable[[str], list[int]],
    vectoriseur: Vectoriseur,
) -> Atelier:
    """Lit les documents et les questions de travail.

    Le chemin des questions n'est pas réglable : les questions cachées ne peuvent
    pas être utilisées par erreur.

    Args:
        racine: Dossier du projet.
        tokeniseur: Donne le début de chaque token d'un texte.
        vectoriseur: Transforme des textes en vecteurs.
    """
    documents = {d.identifiant: d for d in lire_rcp(racine / FICHIER_DOCUMENTS)}
    chemin = racine / FICHIER_QUESTIONS
    return Atelier(
        racine=racine,
        documents=documents,
        questions=[
            nettoyer_preuves(question, documents)
            for question in charger_questions(chemin, documents)
        ],
        # read_text remplace les fins de ligne de Windows : même empreinte partout
        empreinte_questions=_calculer_empreinte([chemin.read_text(encoding="utf-8")]),
        jetons={nom: Jetons(d.texte, tokeniseur) for nom, d in documents.items()},
        tokeniseur=tokeniseur,
        vectoriseur=vectoriseur,
    )


def _lire_commit(racine: Path) -> tuple[str, bool]:
    """Donne le commit Git en cours, et dit si le code a été modifié depuis."""

    def git(*arguments: str) -> str:
        return subprocess.run(
            ["git", *arguments], cwd=racine, capture_output=True, text=True, check=True
        ).stdout.strip()

    try:
        suivi = git("status", "--porcelain", "--", "src", "pyproject.toml", "uv.lock")
        return git("rev-parse", "HEAD"), bool(suivi)
    except (OSError, subprocess.CalledProcessError):
        return "inconnu", True


def _lire_versions(atelier: Atelier) -> Versions:
    """Note le code, les données, le modèle et les bibliothèques utilisés."""
    commit, code_modifie = _lire_commit(atelier.racine)
    paquets = {}
    for nom in PAQUETS:
        try:
            paquets[nom] = version(nom)
        except PackageNotFoundError:
            paquets[nom] = "absent"
    return Versions(
        commit=commit,
        code_modifie=code_modifie,
        documents=_calculer_empreinte(
            [d.empreinte for _, d in sorted(atelier.documents.items())]
        ),
        questions=atelier.empreinte_questions,
        modele=f"{MODELE}@{VERSION_MODELE}",
        mesure=VERSION_MESURE,
        paquets=paquets,
    )


def decrire_changement(avant: Configuration | None, apres: Configuration) -> str:
    """Écrit ce qui a changé entre deux configurations.

    Returns:
        "taille : 256 → 512", ou "pas d'essai précédent".
    """
    if avant is None:
        return "pas d'essai précédent"
    changements = [
        f"{nom} : {getattr(avant, nom)} → {getattr(apres, nom)}"
        for nom in Configuration.model_fields
        if getattr(avant, nom) != getattr(apres, nom)
    ]
    return ", ".join(changements) or "aucun : même configuration"


def _decouper_tout(
    atelier: Atelier, configuration: Configuration
) -> dict[str, list[Passage]]:
    """Découpe tous les documents avec une configuration."""
    if configuration.strategie is Strategie.REPERE:
        return lire_repere(atelier.racine / FICHIER_REPERE, atelier.documents)
    return {
        nom: decouper_document(
            document,
            atelier.jetons[nom],
            configuration.strategie,
            configuration.taille,
            configuration.contexte,
        )
        for nom, document in atelier.documents.items()
    }


def _resumer(resultats: list[ResultatQuestion]) -> Resultats:
    """Compte les questions trouvées et les états."""

    def compter(tokens: list[int | None]) -> dict[int, int]:
        return {
            budget: sum(t is not None and t <= budget for t in tokens)
            for budget in BUDGETS
        }

    return Resultats(
        questions=len(resultats),
        plafond=sum(r.place is not None for r in resultats),
        trouvees=compter([r.tokens for r in resultats]),
        trouvees_sans_titres=compter([r.tokens_sans_titres for r in resultats]),
        etats=dict(Counter(r.etat for r in resultats)),
    )


def _noter_question(
    resultat: ResultatQuestion,
    indexes: list[PassageIndexe],
    classement: list[tuple[int, float]],
) -> FicheQuestion:
    """Remplace les numéros de passages par leurs positions dans les documents."""

    def noter(numero: int, place: int) -> PassageNote:
        indexe = indexes[numero]
        return PassageNote(
            place=place,
            score=round(classement[place - 1][1], 4),
            tokens=len(indexe.debuts),
            document=indexe.passage.document,
            zones=[(z.debut, z.fin) for z in indexe.passage.zones],
            contextes=[(z.debut, z.fin) for z in indexe.passage.contextes],
        )

    return FicheQuestion(
        question=resultat.question,
        etat=resultat.etat,
        place=resultat.place,
        tokens=resultat.tokens,
        tokens_sans_titres=resultat.tokens_sans_titres,
        lus=[noter(numero, i) for i, numero in enumerate(resultat.lus, start=1)],
        meilleur=noter(resultat.meilleur, resultat.place_meilleur),
    )


def lancer_essai(
    atelier: Atelier, configuration: Configuration, raison: str, precedent: int | None
) -> Fiche:
    """Découpe, contrôle, cherche, mesure, puis écrit la fiche.

    Un contrôle bloquant raté arrête l'essai avant la recherche. La fiche est
    écrite quand même.

    Args:
        atelier: Documents, questions et modèle.
        configuration: Réglages à essayer.
        raison: Pourquoi on lance cet essai.
        precedent: Numéro de l'essai auquel le comparer, ou None.

    Returns:
        La fiche, déjà enregistrée.

    Raises:
        ValueError: Si l'essai précédent n'existe pas, ou si l'objectif n'est pas
            écrit alors qu'un premier résultat est déjà connu.
    """
    dossier = atelier.racine / DOSSIER_ESSAIS
    fiches = {fiche.numero: fiche for fiche in lire_fiches(dossier)}
    if precedent is not None and precedent not in fiches:
        raise ValueError(f"L'essai {precedent} n'existe pas")
    autres = {f.configuration for f in fiches.values() if f.resultats}
    if autres - {configuration} and lire_objectif(dossier) is None:
        raise ValueError(
            "Écris d'abord l'objectif : ragwright objectif. "
            "Il doit être fixé avant de voir d'autres résultats"
        )

    date = datetime.now().astimezone()
    debut = time.perf_counter()
    decoupage = _decouper_tout(atelier, configuration)
    controles = controler(
        atelier.documents,
        decoupage,
        atelier.jetons,
        lambda texte: len(atelier.tokeniseur(texte)),
        configuration.taille,
    )
    durees = {"decoupage_et_controles": time.perf_counter() - debut}
    rates = [controle.nom for controle in controles if controle.rate]

    resultats = None
    questions: list[FicheQuestion] = []
    if not rates:
        indexes = []
        for nom, passages in decoupage.items():
            for passage in passages:
                ecrit = ecrire_passage(atelier.documents[nom], passage)
                indexes.append(
                    PassageIndexe(passage, ecrit, atelier.tokeniseur(ecrit.texte))
                )

        debut = time.perf_counter()
        cache = atelier.racine / DOSSIER_CACHE
        vecteurs_passages = vectoriser_avec_cache(
            [i.ecrit.texte for i in indexes], None, atelier.vectoriseur, cache
        )
        vecteurs_questions = vectoriser_avec_cache(
            [q.texte for q in atelier.questions],
            CONSIGNE_QUESTION,
            atelier.vectoriseur,
            cache,
        )
        durees["embeddings"] = time.perf_counter() - debut

        debut = time.perf_counter()
        classements = classer_passages(vecteurs_passages, vecteurs_questions)
        mesures = [
            mesurer_question(question, indexes, classement)
            for question, classement in zip(atelier.questions, classements, strict=True)
        ]
        durees["recherche_et_mesure"] = time.perf_counter() - debut
        resultats = _resumer(mesures)
        questions = [
            _noter_question(mesure, indexes, classement)
            for mesure, classement in zip(mesures, classements, strict=True)
        ]

    avant = fiches[precedent].configuration if precedent is not None else None
    fiche = Fiche(
        numero=max(fiches, default=0) + 1,
        date=date,
        precedent=precedent,
        changement=decrire_changement(avant, configuration),
        raison=raison,
        configuration=configuration,
        versions=_lire_versions(atelier),
        passages=sum(map(len, decoupage.values())),
        controles=[
            FicheControle(
                nom=c.nom, defauts=c.defauts, total=c.total, bloquant=c.bloquant
            )
            for c in controles
        ],
        arret=", ".join(rates) or None,
        resultats=resultats,
        durees={nom: round(duree, 2) for nom, duree in durees.items()},
    )
    enregistrer_essai(fiche, questions, dossier)
    return fiche
