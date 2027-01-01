"""Prépare l'écran Résultats à partir des fiches enregistrées.

Les questions trouvées ne sont pas recalculées : elles viennent des fiches. Seules les
mesures de place sont calculées ici, à partir des places enregistrées. Des questions
cachées, seuls les totaux sortent d'ici, jamais leur texte ni leur identifiant. Sinon
elles pourraient influencer un prochain réglage.
"""

import json
from datetime import datetime
from pathlib import Path

from ragwright.agent.modele import Journal
from ragwright.carte.creer import garder_comparables
from ragwright.decoupage.modele import Contexte
from ragwright.essais.corpus import CORPUS, SOURCES, Corpus
from ragwright.essais.fichiers import lire_fiches, lire_objectif, lire_questions
from ragwright.essais.finale import AGENT, FICHIER_COMPARAISON, FICHIER_CORRIGE, Bilan
from ragwright.essais.modele import (
    NOMS_RERANKERS,
    NOMS_STRATEGIES,
    Configuration,
    Fiche,
    Modele,
    Niveaux,
)
from ragwright.interface.journaux import lire_journaux, lister_essais, renumeroter
from ragwright.mesure.mesurer import BUDGET_PRINCIPAL, Etat
from ragwright.mesure.methodes import Recherche, Reranker
from ragwright.mesure.mots import K_FUSION
from ragwright.mesure.places import calculer_mrr, compter_premiers
from ragwright.mesure.rerankers import PASSAGES_RELUS
from ragwright.mesure.tirages import SEUIL

TITRES = {
    "rcp": "Notices de médicaments",
    "pdf": "PDF techniques",
    "finance": "Rapports financiers",
}
NOMS_TABLEAUX = {
    "tel_quel": "laissés tels quels",
    "entetes_repetes": "en-têtes répétés",
    "lignes_reecrites": "lignes réécrites",
}


class Groupe(Modele):
    """Un groupe de documents, dans la liste en haut de la page."""

    nom: str
    titre: str
    essais: int


class Reglage(Modele):
    """Une étape du RAG et son réglage, avec des mots simples."""

    etape: str
    valeur: str


class Changement(Modele):
    """Ce qui rend un essai différent des précédents de la même liste.

    Attributes:
        essai: Numéro de la fiche.
        base: Essai le plus proche parmi les précédents, ou None pour le premier.
        details: Ce qui diffère de cet essai, ou le réglage complet du premier.
    """

    essai: int
    base: int | None
    details: list[str]


class Schema(Modele):
    """Ce qui change dans le schéma du RAG d'un essai à l'autre.

    Attributes:
        passages: Nombre de passages après le découpage.
        recherche: « sens », « mots » (BM25) ou « fusion » (les deux).
        embeddings: Nom court du modèle qui cherche par le sens.
        reranker: Nom du modèle qui relit, ou vide.
        relus: Nombre de passages relus au maximum.
        combine: Vrai si la recherche compte encore après la relecture.
        lecture: Tokens lus autour d'un passage trouvé, ou 0 pour le passage seul.
        premiers: Nombre de passages agrandis, ou 0 pour tous.
        constante: Nombre ajouté à chaque rang quand deux classements sont réunis.
    """

    passages: int
    recherche: Recherche
    embeddings: str
    reranker: str
    relus: int
    combine: bool
    lecture: int
    premiers: int
    constante: int


class Essai(Modele):
    """Une ligne du tableau des essais.

    Attributes:
        numero: Numéro de la fiche.
        date: Date et heure du lancement.
        raison: Pourquoi cet essai a été lancé.
        reglages: Tous les réglages, étape par étape.
        trouvees: Questions trouvées pour chaque limite de tokens.
        etats: Nombre de questions dans chaque état, à 1 000 tokens.
        mrr: Note de la place de la preuve, entre 0 et 1. Voir mesure/places.py.
        premiers: Questions dont la preuve est dans les 1, 3 ou 5 premiers passages.
        schema_rag: Étapes du RAG pour cet essai.
        configuration: Réglages bruts, pour en faire un nouvel essai.
        durees: Secondes passées à chaque étape.
    """

    numero: int
    date: datetime
    raison: str
    reglages: list[Reglage]
    trouvees: dict[int, int]
    etats: dict[Etat, int]
    mrr: float
    premiers: dict[int, int]
    schema_rag: Schema
    configuration: Configuration
    durees: dict[str, float]


class Lancement(Modele):
    """Ce que l'agent a fait pendant un lancement.

    « changements » compare seulement les essais de ce lancement entre eux.
    """

    nom: str
    mode: str
    date: datetime
    changements: list[Changement]
    choisi: int
    atteint: bool
    arret: str
    conclusion: str


class Score(Modele):
    """Total d'un concurrent sur les questions cachées."""

    concurrent: str
    trouvees: dict[int, int]


class Duel(Modele):
    """L'agent contre un autre concurrent, sans dire quelles questions."""

    contre: str
    gagnees: int
    perdues: int
    part: float


class Finale(Modele):
    """Comparaison sur les questions cachées."""

    corrigee: bool
    scores: list[Score]
    duels: list[Duel]
    seuil: float
    verdict: str


class Resultats(Modele):
    """Tout l'écran Résultats d'un groupe de documents.

    « ecartes » compte les essais arrêtés, refaits ou mesurés autrement : on n'a pas
    le droit de les comparer aux autres.
    """

    nom: str
    titre: str
    questions: int
    objectif: int | None
    raison_objectif: str
    essais: list[Essai]
    changements: list[Changement]
    ecartes: int
    lancements: list[Lancement]
    finales: list[Finale]


def nommer(racine: Path, corpus: Corpus) -> str:
    """Donne le titre à afficher."""
    if corpus.nom in TITRES:
        return TITRES[corpus.nom]
    sources = json.loads((racine / SOURCES[corpus.nom]).read_text(encoding="utf-8"))
    return sources[0]["nom"] if len(sources) == 1 else corpus.nom


def lister_groupes(racine: Path) -> list[Groupe]:
    """Donne les projets, puis les groupes fournis qui ont au moins un essai.

    Un projet sans essai vient après les autres projets : il reste à préparer.
    """
    groupes = [
        Groupe(
            nom=corpus.nom,
            titre=nommer(racine, corpus),
            essais=len(lire_fiches(racine / corpus.essais)),
        )
        for corpus in CORPUS.values()
    ]
    return sorted(
        (g for g in groupes if g.essais or g.nom not in TITRES),
        key=lambda g: (g.nom in TITRES, not g.essais),
    )


def decrire_reglages(configuration: Configuration) -> list[Reglage]:
    """Écrit les réglages d'un essai, dans l'ordre des étapes du RAG."""
    c = configuration
    decoupage = NOMS_STRATEGIES[c.strategie].lower()
    if c.taille:
        decoupage += f", {c.taille} tokens au maximum"
    recherche = c.nom_methode
    if c.racines:
        recherche += " (mots réduits à leur racine)"
    relecture = "aucune"
    if c.reranker is not Reranker.AUCUN:
        relecture = NOMS_RERANKERS[c.reranker].removeprefix(" → ")
        relecture += ", combiné avec la recherche" if c.combine else ", décide seul"
        if c.consigne:
            relecture += ", avec une autre consigne"
    lecture = "le passage trouvé"
    if c.lecture:
        qui = "le premier passage agrandi" if c.premiers else "chaque passage agrandi"
        lecture = f"{qui} jusqu'à {c.lecture} tokens"
    titres = c.contexte is Contexte.NOM_ET_TITRES
    niveaux = "taille des lettres" if c.niveaux is Niveaux.TAILLE else "lecture du PDF"
    valeurs = {
        "Découpage": decoupage,
        "Devant chaque passage": "nom et titres" if titres else "nom du document",
        "Tableaux": NOMS_TABLEAUX[c.tableaux],
        "Niveaux des titres": niveaux,
        "Recherche": recherche,
        "Relecture": relecture,
        "Texte lu": lecture,
    }
    return [Reglage(etape=nom, valeur=valeur) for nom, valeur in valeurs.items()]


def comparer_reglages(avant: Configuration, apres: Configuration) -> list[str]:
    """Donne les étapes qui ont changé, avec leur nouveau réglage."""
    paires = zip(decrire_reglages(avant), decrire_reglages(apres), strict=True)
    changements = [f"{b.etape} : {b.valeur}" for a, b in paires if a != b]
    if avant.consigne and apres.consigne and avant.consigne != apres.consigne:
        changements.append("Relecture : encore une autre consigne pour Qwen")
    return changements


def _compter_ecarts(avant: Configuration, apres: Configuration) -> int:
    """Compte les réglages différents entre deux configurations."""
    return sum(
        getattr(avant, nom) != getattr(apres, nom) for nom in Configuration.model_fields
    )


def _decrire_changements(fiches: list[Fiche]) -> list[Changement]:
    """Compare chaque essai au plus proche des précédents, le dernier si égalité.

    « precedent » dans une fiche est seulement l'essai lancé juste avant. Il peut
    différer sur beaucoup de réglages, même si l'agent n'en a changé qu'un.
    """
    changements = []
    for rang, fiche in enumerate(fiches):
        configuration = fiche.configuration
        base = min(
            reversed(fiches[:rang]),
            key=lambda autre: _compter_ecarts(autre.configuration, configuration),
            default=None,
        )
        details = (
            comparer_reglages(base.configuration, configuration)
            if base
            else [configuration.nom]
        )
        numero = base.numero if base else None
        changements.append(Changement(essai=fiche.numero, base=numero, details=details))
    return changements


def _decrire_schema(fiche: Fiche) -> Schema:
    """Donne les étapes du RAG d'un essai, avec les constantes du code."""
    c = fiche.configuration
    return Schema(
        passages=fiche.passages,
        recherche=c.recherche,
        embeddings=c.nom_embeddings,
        reranker=NOMS_RERANKERS[c.reranker].removeprefix(" → "),
        relus=PASSAGES_RELUS,
        combine=c.combine,
        lecture=c.lecture,
        premiers=c.premiers,
        constante=K_FUSION,
    )


def _preparer_essai(fiche: Fiche, journaux: list[Journal], dossier: Path) -> Essai:
    """Prépare un essai, avec sa raison dans la numérotation des fiches."""
    raison = fiche.raison
    for journal in journaux:
        if raison.startswith(f"Agent {journal.nom},"):
            raison = renumeroter(raison, lister_essais(journal))
    places = [ligne.place for ligne in lire_questions(dossier, fiche.numero)]
    return Essai(
        numero=fiche.numero,
        date=fiche.date,
        raison=raison,
        reglages=decrire_reglages(fiche.configuration),
        trouvees=fiche.resultats.trouvees,
        etats=fiche.resultats.etats,
        mrr=calculer_mrr(places),
        premiers=compter_premiers(places),
        schema_rag=_decrire_schema(fiche),
        configuration=fiche.configuration,
        durees=fiche.durees,
    )


def _preparer_lancement(
    journal: Journal, fiches: list[Fiche], objectif: int | None
) -> Lancement:
    """Résume un lancement de l'agent."""
    essais = lister_essais(journal)
    par_numero = {fiche.numero: fiche for fiche in fiches}
    siennes = [par_numero[numero] for numero in essais if numero in par_numero]
    choisie = par_numero.get(journal.essai_choisi)
    trouvees = choisie.resultats.trouvees[BUDGET_PRINCIPAL] if choisie else 0
    conclusion = journal.tours[-1].analyse.raison_arret if journal.tours else ""
    return Lancement(
        nom=journal.nom,
        mode=journal.mode,
        date=journal.date,
        changements=_decrire_changements(siennes),
        choisi=journal.essai_choisi,
        atteint=objectif is not None and trouvees >= objectif,
        arret=journal.arret,
        conclusion=renumeroter(conclusion or "", essais),
    )


def _nommer_concurrents(noms: list[str]) -> str:
    """Réunit les lancements de l'agent qui ont choisi le même réglage."""
    if not noms[0].startswith(f"{AGENT} "):
        return ", ".join(noms)
    return AGENT if len(noms) == 1 else f"{AGENT} ({len(noms)} lancements)"


def _lire_finales(dossier: Path) -> list[Finale]:
    """Lit les comparaisons finales, sans rien dire des questions cachées.

    Deux lancements de l'agent qui ont choisi le même réglage font une seule ligne.
    """
    finales = []
    for nom in (FICHIER_COMPARAISON, FICHIER_CORRIGE):
        chemin = dossier / "cachees" / nom
        if not chemin.exists():
            continue
        bilan = Bilan.model_validate_json(chemin.read_text(encoding="utf-8"))
        reunis: dict[int, list[str]] = {}
        for score in bilan.scores:
            reunis.setdefault(score.essai, []).append(score.concurrent)
        noms = {essai: _nommer_concurrents(tous) for essai, tous in reunis.items()}
        scores = {score.essai: score for score in bilan.scores}
        agent = bilan.duels[0].agent if bilan.duels else ""
        finales.append(
            Finale(
                corrigee=nom == FICHIER_CORRIGE,
                scores=[
                    Score(concurrent=noms[essai], trouvees=score.trouvees)
                    for essai, score in scores.items()
                ],
                duels=[
                    Duel(
                        contre=duel.contre,
                        gagnees=len(duel.gagnees),
                        perdues=len(duel.perdues),
                        part=duel.part,
                    )
                    for duel in bilan.duels
                    if duel.agent == agent
                ],
                seuil=SEUIL,
                verdict=bilan.verdict,
            )
        )
    return finales


def preparer_resultats(racine: Path, corpus: Corpus) -> Resultats:
    """Rassemble tout ce que l'écran Résultats affiche."""
    dossier = racine / corpus.essais
    fiches = lire_fiches(dossier)
    gardees = garder_comparables(fiches)
    journaux = lire_journaux(dossier)
    objectif = lire_objectif(dossier)
    but = objectif.trouvees if objectif else None
    return Resultats(
        nom=corpus.nom,
        titre=nommer(racine, corpus),
        questions=gardees[-1].resultats.questions if gardees else 0,
        objectif=but,
        raison_objectif=objectif.raison if objectif else "",
        essais=[_preparer_essai(fiche, journaux, dossier) for fiche in gardees],
        changements=_decrire_changements(gardees),
        ecartes=len(fiches) - len(gardees),
        lancements=[_preparer_lancement(j, gardees, but) for j in journaux],
        finales=_lire_finales(dossier),
    )
