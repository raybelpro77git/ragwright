"""Prépare ce qui sert à tous les essais et lance un essai complet."""

import hashlib
import subprocess
import time
from collections import Counter
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from datetime import datetime
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

from ragwright.controles.controler import controler
from ragwright.decoupage.decouper import decouper_document, habiller
from ragwright.decoupage.jetons import Jetons
from ragwright.decoupage.modele import Passage, Strategie, ecrire_passage
from ragwright.decoupage.repere import lire_repere
from ragwright.decoupage.tableaux import Reecriture, Tableaux, deplacer_question
from ragwright.documents.modele import Document
from ragwright.documents.niveaux import corriger_niveaux
from ragwright.essais.corpus import DOSSIER_PDF, Corpus
from ragwright.essais.fichiers import enregistrer_essai, lire_fiches, lire_objectif
from ragwright.essais.modele import (
    Configuration,
    Fiche,
    FicheControle,
    FicheQuestion,
    Niveaux,
    PassageNote,
    Resultats,
    Versions,
)
from ragwright.mesure.catalogue import liberer_carte
from ragwright.mesure.embeddings import (
    MODELE,
    Vectoriseur,
    creer_vectoriseur,
    vectoriser_avec_cache,
)
from ragwright.mesure.lecture import Lecteur
from ragwright.mesure.mesurer import (
    BUDGET_PRINCIPAL,
    BUDGETS,
    VERSION_MESURE,
    PassageIndexe,
    ResultatQuestion,
    mesurer_question,
    nettoyer_preuves,
)
from ragwright.mesure.methodes import Recherche, Reranker
from ragwright.mesure.modeles import (
    HARRIER,
    ModeleEmbeddings,
    lire_modeles,
    trouver_modele,
    verifier_taille,
)
from ragwright.mesure.mots import classer_par_mots, fusionner
from ragwright.mesure.recherche import classer_passages
from ragwright.mesure.rerankers import (
    MODELES,
    PASSAGES_RELUS,
    Relecteur,
    creer_relecteur,
    reclasser,
)
from ragwright.questions.fichiers import charger_questions
from ragwright.questions.modele import Question

FICHIER_REPERE = Path("data/documents/repere_passages.jsonl")
DOSSIER_CACHE = Path("data/cache")

PAQUETS = (
    "torch",
    "sentence-transformers",
    "transformers",
    "qdrant-client",
    "numpy",
    "bm25s",
    "PyStemmer",
)

Classement = list[tuple[int, float]]
# Appelé à chaque étape d'un essai : son nom, ce qui est fait et le total, ou 0 s'il
# n'est pas connu. Il peut lever une erreur pour arrêter l'essai avant l'écriture
Suivi = Callable[[str, int, int], None]


def ne_pas_suivre(etape: str, fait: int, total: int) -> None:
    """Ne fait rien : dans le terminal, l'avancement n'est pas affiché."""


@dataclass(frozen=True)
class Vue:
    """Documents et questions tels qu'un essai les voit.

    Attributes:
        documents: Documents, rangés par identifiant.
        questions: Questions, avec leurs preuves dans ces documents.
        jetons: Tokens de chaque document.
    """

    documents: dict[str, Document]
    questions: list[Question]
    jetons: dict[str, Jetons]


@dataclass(frozen=True)
class Atelier:
    """Ce qui ne change pas d'un essai à l'autre.

    Attributes:
        racine: Dossier du projet.
        corpus: Groupe de documents utilisé.
        documents: Documents découpés, rangés par identifiant.
        questions: Questions posées.
        empreinte_questions: Empreinte du fichier des questions.
        tokeniseur: Donne le début de chaque token d'un texte.
        vectoriseur: Transforme des textes en vecteurs.
        vues: Vues déjà préparées, rangées par façon d'écrire les tableaux et par
            origine des niveaux de titres.
        recherches: Recherches déjà faites, rangées par réglage.
        charger_embeddings: Charge un autre modèle d'embeddings que harrier.
        autres: Dernier de ces modèles, gardé chargé. Un seul à la fois : la carte
            graphique est petite.
        charger: Charge un reranker, avec sa consigne.
        relecteurs: Rerankers déjà chargés, avec leur consigne.
        suivre: Prévenu à chaque étape d'un essai.
    """

    racine: Path
    corpus: Corpus
    documents: dict[str, Document]
    questions: list[Question]
    empreinte_questions: str
    tokeniseur: Callable[[str], list[int]]
    vectoriseur: Vectoriseur
    vues: dict[tuple[bool, Niveaux], Vue] = field(default_factory=dict)
    recherches: dict[Configuration, tuple] = field(default_factory=dict)
    charger_embeddings: Callable[[ModeleEmbeddings], Vectoriseur] = creer_vectoriseur
    autres: dict[str, Vectoriseur] = field(default_factory=dict)
    charger: Callable[[Reranker, str], Relecteur] = creer_relecteur
    relecteurs: dict[tuple[Reranker, str], Relecteur] = field(default_factory=dict)
    suivre: Suivi = ne_pas_suivre

    @property
    def essais(self) -> Path:
        """Dossier des fiches de ce corpus."""
        return self.racine / self.corpus.essais

    def preparer_vectoriseur(self, modele: ModeleEmbeddings) -> Vectoriseur:
        """Donne un modèle d'embeddings, et libère le précédent s'il a changé."""
        if modele.nom == MODELE:
            return self.vectoriseur
        if modele.nom not in self.autres:
            self.autres.clear()
            liberer_carte()
            self.autres[modele.nom] = self.charger_embeddings(modele)
        return self.autres[modele.nom]

    def preparer_relecteur(self, reranker: Reranker, consigne: str) -> Relecteur:
        """Donne un reranker, chargé une seule fois par consigne."""
        cle = (reranker, consigne)
        if cle not in self.relecteurs:
            self.relecteurs[cle] = self.charger(reranker, consigne)
        return self.relecteurs[cle]

    def preparer_vue(
        self, tableaux: Tableaux, niveaux: Niveaux = Niveaux.LECTURE
    ) -> Vue:
        """Donne les documents et les questions à utiliser pour un essai.

        Le texte ne change que si les lignes des tableaux sont réécrites.
        """
        reecrit = tableaux == Tableaux.LIGNES
        cle = (reecrit, niveaux)
        if cle not in self.vues:
            documents, questions = self.documents, self.questions
            if niveaux is Niveaux.TAILLE:
                documents = {
                    nom: corriger_niveaux(self.racine / DOSSIER_PDF / f"{nom}.pdf", d)
                    for nom, d in documents.items()
                }
            if reecrit:
                reecritures = {nom: Reecriture(d) for nom, d in documents.items()}
                questions = [
                    deplacer_question(q, reecritures, documents) for q in questions
                ]
                documents = {nom: r.document for nom, r in reecritures.items()}
            jetons = {
                nom: Jetons(d.texte, self.tokeniseur) for nom, d in documents.items()
            }
            self.vues[cle] = Vue(documents, questions, jetons)
        return self.vues[cle]


def _calculer_empreinte(textes: list[str]) -> str:
    """Résume des textes en 16 caractères, pour savoir s'ils ont changé."""
    return hashlib.sha256("\n".join(textes).encode()).hexdigest()[:16]


def ouvrir_atelier(
    racine: Path,
    tokeniseur: Callable[[str], list[int]],
    vectoriseur: Vectoriseur,
    corpus: Corpus,
) -> Atelier:
    """Lit les documents et les questions de travail.

    Un corpus ne connaît que ses questions de travail : les questions cachées ne
    peuvent pas être utilisées par erreur.

    Args:
        racine: Dossier du projet.
        tokeniseur: Donne le début de chaque token d'un texte.
        vectoriseur: Transforme des textes en vecteurs.
        corpus: Groupe de documents à utiliser.

    Raises:
        ValueError: Si des questions n'ont pas encore été acceptées.
    """
    corpus.verifier_questions(racine)
    documents = {d.identifiant: d for d in corpus.lire_documents(racine)}
    chemin = racine / corpus.questions
    return Atelier(
        racine=racine,
        corpus=corpus,
        documents=documents,
        questions=[
            nettoyer_preuves(question, documents)
            for question in charger_questions(chemin, documents)
        ],
        # read_text remplace les fins de ligne de Windows : même empreinte partout
        empreinte_questions=_calculer_empreinte([chemin.read_text(encoding="utf-8")]),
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


def _lire_versions(
    atelier: Atelier,
    reranker: Reranker = Reranker.AUCUN,
    embeddings: ModeleEmbeddings = HARRIER,
) -> Versions:
    """Note le code, les données, les modèles et les bibliothèques utilisés."""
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
        modele=f"{embeddings.nom}@{embeddings.version}",
        mesure=VERSION_MESURE,
        reranker="@".join(MODELES.get(reranker, ())),
        paquets=paquets,
    )


def garder_a_jour(atelier: Atelier, fiches: list[Fiche]) -> list[Fiche]:
    """Garde les essais finis avec les données et la mesure d'aujourd'hui.

    Un essai fait avec d'autres questions, d'autres documents, un autre modèle ou
    une ancienne règle de mesure est à refaire.
    """
    actuelles = _lire_versions(atelier)
    modeles = {m.nom: f"{m.nom}@{m.version}" for m in lire_modeles(atelier.racine)}
    return [
        fiche
        for fiche in fiches
        if fiche.resultats
        and fiche.versions.modele == modeles.get(fiche.configuration.embeddings)
        and all(
            getattr(fiche.versions, nom) == getattr(actuelles, nom)
            for nom in ("documents", "questions", "mesure")
        )
    ]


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


def decouper_tout(
    atelier: Atelier, vue: Vue, configuration: Configuration
) -> dict[str, list[Passage]]:
    """Découpe tous les documents avec une configuration.

    Raises:
        ValueError: Si le repère est demandé pour un corpus qui n'en a pas.
    """
    if configuration.strategie is Strategie.REPERE:
        if not atelier.corpus.repere:
            raise ValueError(f"Le corpus {atelier.corpus.nom} n'a pas de repère")
        return lire_repere(atelier.racine / FICHIER_REPERE, vue.documents)
    return {
        nom: decouper_document(
            document,
            vue.jetons[nom],
            configuration.strategie,
            configuration.taille,
            configuration.contexte,
            configuration.tableaux,
        )
        for nom, document in vue.documents.items()
    }


def indexer(
    atelier: Atelier, vue: Vue, decoupage: dict[str, list[Passage]]
) -> list[PassageIndexe]:
    """Écrit chaque passage comme le modèle le lira, et compte ses tokens."""
    indexes = []
    for nom, passages in decoupage.items():
        for passage in passages:
            ecrit = ecrire_passage(vue.documents[nom], passage)
            indexes.append(
                PassageIndexe(passage, ecrit, atelier.tokeniseur(ecrit.texte))
            )
    return indexes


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
    classement: Classement,
    rangs: dict[str, dict[int, int]],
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
            entetes=[(z.debut, z.fin) for z in indexe.passage.entetes],
            rangs={nom: r[numero] for nom, r in rangs.items() if numero in r},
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


def chercher(
    atelier: Atelier,
    configuration: Configuration,
    textes: list[str],
    questions: list[str],
    durees: dict[str, float],
) -> tuple[list[Classement], list[dict[str, dict[int, int]]]]:
    """Classe les passages pour chaque question, étape par étape.

    Args:
        atelier: Modèles et langue des documents.
        configuration: Façon de chercher.
        textes: Texte de chaque passage.
        questions: Questions posées.
        durees: Durées de l'essai, complétées par cette fonction.

    Returns:
        Le classement final de chaque question, et la place de chaque passage à
        chaque étape. Ces places sont vides avec harrier seul.
    """
    etapes: dict[str, list[Classement]] = {}
    if configuration.recherche is not Recherche.MOTS:
        atelier.suivre("vecteurs", 0, 0)
        debut = time.perf_counter()
        cache = atelier.racine / DOSSIER_CACHE
        modele = trouver_modele(atelier.racine, configuration.embeddings)
        vectoriser = atelier.preparer_vectoriseur(modele)
        vecteurs = [
            vectoriser_avec_cache(liste, consigne, vectoriser, cache, modele.version)
            for liste, consigne in (
                (textes, modele.consigne_passage),
                (questions, modele.consigne_question),
            )
        ]
        durees["embeddings"] = time.perf_counter() - debut
        atelier.suivre("recherche", 0, 0)
        debut = time.perf_counter()
        sens = "harrier" if configuration.embeddings == MODELE else "sens"
        etapes[sens] = classer_passages(*vecteurs)
        durees["recherche"] = time.perf_counter() - debut
    if configuration.recherche is not Recherche.SENS:
        atelier.suivre("recherche", 0, 0)
        debut = time.perf_counter()
        etapes["bm25"] = classer_par_mots(
            textes, questions, atelier.corpus.langue, configuration.racines
        )
        durees["bm25"] = time.perf_counter() - debut
    if configuration.recherche is Recherche.FUSION:
        etapes["fusion"] = [
            fusionner(par_sens, par_mots)
            for par_sens, par_mots in zip(etapes[sens], etapes["bm25"], strict=True)
        ]

    finals = list(etapes.values())[-1]
    if configuration.recherche is Recherche.MOTS:
        # Les passages sans aucun mot commun viennent à la fin, avec une note de 0
        finals = [
            c + [(i, 0.0) for i in range(len(textes)) if i not in dict(c)]
            for c in finals
        ]
    if configuration.reranker is not Reranker.AUCUN:
        atelier.suivre("relecture", 0, len(questions))
        relire = atelier.preparer_relecteur(
            configuration.reranker, configuration.consigne
        )
        avant = finals
        debut = time.perf_counter()
        finals = []
        for fait, (question, classement) in enumerate(
            zip(questions, avant, strict=True), start=1
        ):
            finals.append(reclasser(question, classement, textes, relire))
            atelier.suivre("relecture", fait, len(questions))
        durees["reranker"] = time.perf_counter() - debut
        etapes["reranker"] = [c[:PASSAGES_RELUS] for c in finals]
        if configuration.combine:
            finals = [
                fusionner(recherche[:PASSAGES_RELUS], relus)
                + recherche[PASSAGES_RELUS:]
                for recherche, relus in zip(avant, etapes["reranker"], strict=True)
            ]
            etapes["combinaison"] = finals
    if configuration.recherche_de_base:
        return finals, [{} for _ in questions]
    rangs = [
        {
            nom: {numero: i for i, (numero, _) in enumerate(liste[q], start=1)}
            for nom, liste in etapes.items()
        }
        for q in range(len(questions))
    ]
    return finals, rangs


def preparer_lectures(
    atelier: Atelier,
    vue: Vue,
    configuration: Configuration,
    indexes: list[PassageIndexe],
    classements: list[Classement],
    rangs: list[dict[str, dict[int, int]]],
) -> list[tuple[list[PassageIndexe], Classement, dict[str, dict[int, int]]]]:
    """Donne ce qui est lu pour chaque question, dans l'ordre.

    Returns:
        Pour chaque question : les textes, leur classement et leurs rangs.
    """
    if not configuration.lecture:
        return [(indexes, c, r) for c, r in zip(classements, rangs, strict=True)]
    lecteur = Lecteur(
        vue.documents,
        vue.jetons,
        indexes,
        lambda nom, zone: habiller(
            vue.documents[nom], zone, configuration.contexte, configuration.tableaux
        ),
        atelier.tokeniseur,
        configuration.lecture,
        configuration.premiers,
    )
    resultats = []
    for classement, places in zip(classements, rangs, strict=True):
        lectures = lecteur.lire(classement)
        resultats.append(
            (
                [lecture for lecture, _ in lectures],
                [(k, classement[rang][1]) for k, (_, rang) in enumerate(lectures)],
                {
                    etape: {
                        k: numeros[classement[rang][0]]
                        for k, (_, rang) in enumerate(lectures)
                        if classement[rang][0] in numeros
                    }
                    for etape, numeros in places.items()
                },
            )
        )
    return resultats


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
        ValueError: Si l'essai précédent ou le modèle n'existe pas, si le modèle ne
            peut pas lire des passages de cette taille, ou si l'objectif n'est pas
            écrit alors qu'un premier résultat est déjà connu.
    """
    dossier = atelier.essais
    modele = trouver_modele(atelier.racine, configuration.embeddings)
    verifier_taille(modele, configuration.taille)
    fiches = {fiche.numero: fiche for fiche in lire_fiches(dossier)}
    if precedent is not None and precedent not in fiches:
        raise ValueError(f"L'essai {precedent} n'existe pas")
    autres = {f.configuration for f in fiches.values() if f.resultats}
    sans_objectif = atelier.corpus.objectif and lire_objectif(dossier) is None
    if autres - {configuration} and sans_objectif:
        raise ValueError(
            "Écris d'abord l'objectif : ragwright objectif. "
            "Il doit être fixé avant de voir d'autres résultats"
        )

    date = datetime.now().astimezone()
    atelier.suivre("decoupage", 0, 0)
    debut = time.perf_counter()
    vue = atelier.preparer_vue(configuration.tableaux, configuration.niveaux)
    decoupage = decouper_tout(atelier, vue, configuration)
    controles = controler(
        vue.documents,
        decoupage,
        vue.jetons,
        lambda texte: len(atelier.tokeniseur(texte)),
        configuration.taille,
    )
    durees = {"decoupage_et_controles": time.perf_counter() - debut}
    rates = [controle.nom for controle in controles if controle.rate]

    resultats = None
    questions: list[FicheQuestion] = []
    if not rates:
        indexes = indexer(atelier, vue, decoupage)

        # La taille de lecture ne change pas la recherche : elle n'est pas refaite
        cle = configuration.model_copy(update={"lecture": 0, "premiers": 0})
        if cle not in atelier.recherches:
            atelier.recherches[cle] = chercher(
                atelier,
                configuration,
                [i.ecrit.texte for i in indexes],
                [q.texte for q in vue.questions],
                durees,
            )
        atelier.suivre("mesure", 0, 0)
        debut = time.perf_counter()
        lus = preparer_lectures(
            atelier, vue, configuration, indexes, *atelier.recherches[cle]
        )
        mesures = [
            mesurer_question(question, passages, classement)
            for question, (passages, classement, _) in zip(
                vue.questions, lus, strict=True
            )
        ]
        durees["mesure"] = time.perf_counter() - debut
        resultats = _resumer(mesures)
        questions = [
            _noter_question(mesure, passages, classement, places)
            for mesure, (passages, classement, places) in zip(mesures, lus, strict=True)
        ]

    avant = fiches[precedent].configuration if precedent is not None else None
    fiche = Fiche(
        numero=max(fiches, default=0) + 1,
        date=date,
        precedent=precedent,
        changement=decrire_changement(avant, configuration),
        raison=raison,
        configuration=configuration,
        versions=_lire_versions(atelier, configuration.reranker, modele),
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


def noter_fiche(fiche: Fiche) -> tuple[int, int]:
    """Donne le score à 1 000 tokens, puis à 500 pour départager deux essais."""
    trouvees = fiche.resultats.trouvees
    return trouvees[BUDGET_PRINCIPAL], trouvees[500]


def obtenir_essai(
    atelier: Atelier, configuration: Configuration, raison: str, precedent: int | None
) -> Fiche:
    """Reprend un essai déjà fait avec les mêmes données, ou le lance.

    Args:
        atelier: Documents, questions et modèles.
        configuration: Réglages voulus.
        raison: Pourquoi on lance cet essai, s'il n'existe pas encore.
        precedent: Numéro de l'essai auquel le comparer, ou None.

    Raises:
        ValueError: Si un contrôle bloquant arrête l'essai.
    """
    for fiche in garder_a_jour(atelier, lire_fiches(atelier.essais)):
        if fiche.configuration == configuration:
            return fiche
    fiche = lancer_essai(atelier, configuration, raison, precedent)
    if fiche.resultats is None:
        raise ValueError(f"L'essai {fiche.numero} a raté un contrôle : {fiche.arret}")
    return fiche


def refaire_essais(atelier: Atelier) -> Iterator[Fiche]:
    """Refait les essais dont les données ont changé, avec les mêmes réglages.

    Une preuve corrigée rend les anciens résultats impossibles à comparer. Chaque
    configuration est refaite une fois, dans l'ordre des essais. Les anciennes fiches
    sont gardées.

    Args:
        atelier: Documents, questions et modèle d'aujourd'hui.

    Yields:
        Chaque nouvelle fiche, déjà enregistrée.
    """
    fiches = [fiche for fiche in lire_fiches(atelier.essais) if fiche.resultats]
    configurations = {fiche.numero: fiche.configuration for fiche in fiches}
    # La dernière fiche d'une configuration remplace les précédentes
    derniers = {fiche.configuration: fiche for fiche in fiches}
    numeros = {
        fiche.configuration: fiche.numero for fiche in garder_a_jour(atelier, fiches)
    }
    for ancienne in sorted(derniers.values(), key=lambda fiche: fiche.numero):
        if ancienne.configuration in numeros:
            continue
        # L'essai précédent a aussi un nouveau numéro
        precedent = numeros.get(configurations.get(ancienne.precedent))
        raison = f"Refait après une correction (essai {ancienne.numero}). "
        nouvelle = lancer_essai(
            atelier, ancienne.configuration, raison + ancienne.raison, precedent
        )
        numeros[nouvelle.configuration] = nouvelle.numero
        yield nouvelle
