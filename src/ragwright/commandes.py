"""Commandes du terminal : uv run ragwright <commande>."""

import argparse
import json
import sys
import webbrowser
from collections import Counter
from dataclasses import replace
from datetime import datetime
from pathlib import Path
from typing import Any

import numpy as np

from ragwright.agent.boucle import (
    creer_boucle,
    nommer_fil,
    ouvrir_memoire,
    suivre_boucle,
)
from ragwright.agent.consignes import comparer_consignes, demander_consigne
from ragwright.agent.jugement import MINIMUM_JUSTES, creer_page, lire_jugements
from ragwright.agent.llm import creer_llm, lire_cles
from ragwright.agent.modele import Journal, Reglages
from ragwright.agent.preuves import PreuveProposee, chercher_tout
from ragwright.agent.suivi import est_actif, suivre
from ragwright.carte.creer import (
    creer_carte,
    garder_comparables,
    preparer_donnees,
)
from ragwright.commandes_projet import ajouter_commandes
from ragwright.decoupage.modele import Contexte, Strategie, ecrire_passage
from ragwright.decoupage.repere import lire_repere
from ragwright.decoupage.tableaux import Tableaux
from ragwright.documents.fichiers import (
    enregistrer_document,
    lire_sources,
    verifier_pdf,
)
from ragwright.documents.lecteur_docling import lire_avec_docling
from ragwright.documents.modele import SorteBloc
from ragwright.documents.pdf import lire_pdf
from ragwright.documents.pertes import chercher_pertes
from ragwright.essais.atelier import (
    DOSSIER_CACHE,
    FICHIER_REPERE,
    Atelier,
    garder_a_jour,
    lancer_essai,
    ouvrir_atelier,
    refaire_essais,
)
from ragwright.essais.corpus import (
    CACHEES,
    CORPUS,
    DOSSIER_EXTRAITS,
    DOSSIER_PDF,
    PROPOSITIONS,
    RCP,
    SOURCES,
    Corpus,
    lire_extraits,
)
from ragwright.essais.fichiers import (
    enregistrer_objectif,
    lire_fiches,
    lire_questions,
)
from ragwright.essais.finale import (
    LANCEMENTS,
    Bilan,
    cacher,
    comparer_concurrents,
)
from ragwright.essais.modele import REPERE, Configuration, Fiche, Objectif
from ragwright.essais.oublis import (
    DOSSIER,
    FICHIER_JUGEMENT,
    GROUPES_MESURES,
    OUBLIEES,
    est_retrouvee,
    garder_recherches,
    lire_recherches,
    noter,
    retirer_indices,
    tirer_nouvelles,
)
from ragwright.essais.parent import Ligne, decrire_verdict
from ragwright.essais.parent import comparer as comparer_parent
from ragwright.essais.parent import essayer as essayer_parent
from ragwright.essais.plan import lister_grille, lister_plan
from ragwright.essais.projets import charger_projets
from ragwright.essais.recherche import (
    BASES,
    OBJECTIF,
    REFERENCE,
    Methode,
    Resultat,
    calculer_part,
    choisir,
    est_retenue,
    lister_methodes,
)
from ragwright.essais.regles import Parcours, suivre_regles
from ragwright.essais.titres import comparer_niveaux, prendre_miennes
from ragwright.extraction.controle import creer_controle
from ragwright.interface.commande import ajouter_commande as ajouter_interface
from ragwright.mesure.embeddings import (
    MODELE,
    creer_tokeniseur,
    creer_vectoriseur,
)
from ragwright.mesure.mesurer import Etat
from ragwright.mesure.methodes import Recherche, Reranker
from ragwright.mesure.recalculer import retrouver_reponse
from ragwright.mesure.tirages import comparer_deux
from ragwright.mesure.verifier import RATEES_CONNUES, SCORE_CONNU, verifier_mesure
from ragwright.questions.candidats import chercher_candidats
from ragwright.questions.fichiers import charger_questions
from ragwright.questions.modele import Preuve, Zone
from ragwright.questions.validation import creer_validation, ecrire_validation
from ragwright.reponses.commande import ajouter_commandes as ajouter_reponses

DOSSIER_LUS = Path("data/documents/lus")
FICHIER_QUESTIONS_V1 = Path("data/questions/sources/questions.jsonl")


def _ouvrir(arguments: argparse.Namespace) -> Atelier:
    """Ouvre l'atelier dans le dossier courant, avec harrier."""
    print("Lecture des documents...")
    corpus = CORPUS[arguments.corpus]
    return ouvrir_atelier(Path.cwd(), creer_tokeniseur(), creer_vectoriseur(), corpus)


def afficher_fiche(fiche: Fiche) -> None:
    """Affiche l'essentiel d'un essai dans le terminal."""
    print(f"\nEssai {fiche.numero} – {fiche.configuration.nom}")
    print(f"  Changement : {fiche.changement}")
    print(f"  Passages : {fiche.passages}")
    for controle in fiche.controles:
        part = 100 * controle.defauts / controle.total if controle.total else 0
        signe = "ARRÊT" if controle.bloquant and controle.defauts else "ok"
        etat = signe if controle.bloquant else "info"
        print(f"  [{etat:5}] {controle.nom:20} {controle.defauts:6} ({part:.1f} %)")
    if fiche.resultats is None:
        print(f"  Essai arrêté : {fiche.arret}")
        return
    resultats = fiche.resultats
    n = resultats.questions
    print(f"  Plafond du découpage : {resultats.plafond} sur {n}")
    for budget, trouvees in resultats.trouvees.items():
        print(f"  Trouvées à {budget:4} tokens : {trouvees} sur {n}")
    etats = ", ".join(f"{etat} {nombre}" for etat, nombre in resultats.etats.items())
    print(f"  États : {etats}")


def commande_extraire(arguments: argparse.Namespace) -> None:
    """Lit les PDF de travail et enregistre leur texte.

    Notre lecteur est réglé pour les notices. Les rapports financiers sont lus par
    Docling, qui comprend des mises en page plus variées.
    """
    for source in lire_sources(SOURCES[arguments.groupe], "travail"):
        sortie = DOSSIER_EXTRAITS / f"{source.identifiant}.json"
        chemin = DOSSIER_PDF / f"{source.identifiant}.pdf"
        verifier_pdf(chemin, source)
        print(f"Lecture de {source.nom}...", flush=True)
        if arguments.groupe == "pdf":
            document, manques = lire_pdf(chemin, source.identifiant, source.nom)
        else:
            document = lire_avec_docling(chemin, source.identifiant, source.nom)
            manques = []
        enregistrer_document(document, sortie)
        sortes = Counter(bloc.sorte for bloc in document.blocs)
        print(
            f"  {document.blocs[-1].page_fin} pages, {sortes[SorteBloc.TITRE]} titres, "
            f"{sortes[SorteBloc.TABLEAU]} tableaux"
        )
        for titre in manques:
            print(f"  Titre du sommaire non retrouvé : {titre}")


def commande_lire(arguments: argparse.Namespace) -> None:
    """Lit un PDF quelconque et montre ce qui a été compris."""
    chemin = arguments.pdf
    if not chemin.exists():
        raise FileNotFoundError(f"PDF introuvable : {chemin}")
    nom = arguments.nom or chemin.stem
    print(f"Lecture de {chemin.name} avec Docling...", flush=True)
    document = lire_avec_docling(chemin, chemin.stem, nom)
    enregistrer_document(document, DOSSIER_LUS / f"{chemin.stem}.json")

    sortes = Counter(bloc.sorte for bloc in document.blocs)
    print(f"  {sortes[SorteBloc.TITRE]} titres, {sortes[SorteBloc.TABLEAU]} tableaux")
    pertes = chercher_pertes(chemin, document)
    print(f"  Mots introuvables : {sum(len(perte.mots) for perte in pertes)}")
    for perte in sorted(pertes, key=lambda p: -len(p.mots))[:5]:
        exemple = ", ".join(perte.mots[:5])
        print(
            f"    page {perte.page} : {len(perte.mots)} sur {perte.total} ({exemple})"
        )

    sortie = Path.cwd() / f"cartes/lecture-{chemin.stem}.html"
    creer_controle([document], chemin.parent, sortie)
    print(f"Page écrite : {sortie}")
    webbrowser.open(sortie.as_uri())


def commande_valider_questions(arguments: argparse.Namespace) -> None:
    """Crée la page où une personne valide les prochaines questions."""
    print("Préparation des images...")
    documents = {
        document.identifiant: document
        for document in lire_extraits(Path.cwd(), arguments.groupe)
    }
    fichiers = CACHEES if arguments.cachees else PROPOSITIONS
    if arguments.groupe not in fichiers:
        raise ValueError(f"Pas de questions cachées à valider pour {arguments.groupe}")
    sortie = Path.cwd() / "cartes/validation-questions.html"
    nombre = creer_validation(
        fichiers[arguments.groupe], documents, DOSSIER_PDF, sortie
    )
    if not nombre:
        print("Toutes les questions sont validées.")
        return
    print(f"{nombre} questions à valider : {sortie}")
    webbrowser.open(sortie.as_uri())


def commande_controler_extraction(arguments: argparse.Namespace) -> None:
    """Crée la page qui compare des pages de PDF avec leur texte."""
    documents = lire_extraits(Path.cwd(), arguments.groupe)
    sortie = Path.cwd() / f"cartes/controle-{arguments.groupe}.html"
    creer_controle(documents, DOSSIER_PDF, sortie)
    print(f"Page écrite : {sortie}")
    webbrowser.open(sortie.as_uri())


def commande_verifier(arguments: argparse.Namespace) -> None:
    """Refait le score connu du premier projet."""
    atelier = _ouvrir(arguments)
    passages = lire_repere(atelier.racine / FICHIER_REPERE, atelier.documents)
    textes = [
        ecrire_passage(atelier.documents[nom], passage).texte
        for nom, liste in passages.items()
        for passage in liste
    ]
    score, ratees = verifier_mesure(
        textes,
        atelier.racine / FICHIER_REPERE,
        atelier.racine / FICHIER_QUESTIONS_V1,
        atelier.vectoriseur,
        atelier.racine / DOSSIER_CACHE,
    )
    print(f"\nScore retrouvé : {score} sur 40 (attendu : {SCORE_CONNU})")
    print(f"Questions ratées : {', '.join(ratees)}")
    if (score, tuple(ratees)) != (SCORE_CONNU, RATEES_CONNUES):
        sys.exit("La mesure ne retrouve pas le résultat connu : ne lance aucun essai")
    print("La mesure est vérifiée.")


def commande_essai(arguments: argparse.Namespace) -> None:
    """Lance un seul essai."""
    configuration = (
        REPERE
        if arguments.strategie == Strategie.REPERE
        else Configuration(
            strategie=arguments.strategie,
            taille=arguments.taille,
            contexte=arguments.contexte,
            tableaux=arguments.tableaux,
            recherche=arguments.recherche,
            racines=arguments.racines,
            reranker=arguments.reranker,
            combine=arguments.combine,
            embeddings=arguments.embeddings,
        )
    )
    afficher_fiche(
        lancer_essai(
            _ouvrir(arguments), configuration, arguments.raison, arguments.precedent
        )
    )


def commande_refaire(arguments: argparse.Namespace) -> None:
    """Refait les essais dont les questions ou les documents ont changé."""
    nombre = 0
    for fiche in refaire_essais(_ouvrir(arguments)):
        afficher_fiche(fiche)
        nombre += 1
    print(f"\n{nombre} essais refaits")


def commande_regles(arguments: argparse.Namespace) -> None:
    """Laisse les règles écrites choisir et lancer leurs essais."""
    for etape in suivre_regles(_ouvrir(arguments)):
        if isinstance(etape, Parcours):
            print(f"\nArrêt : {etape.arret}")
            print(f"Choix des règles : essai {etape.essai_choisi}")
            print(f"  {etape.configuration.nom}")
            continue
        causes = ", ".join(
            f"{cause} {nombre}" for cause, nombre in etape.causes.items()
        )
        print(f"\nÉchecs de l'essai {etape.base} : {causes}")
        print(f"  Cause traitée : {etape.cause}")
        print(f"  Changement : {etape.changement}")
        print(
            f"  Essai {etape.essai} : {etape.trouvees} questions trouvées", flush=True
        )


def _afficher_analyse(tour: dict[str, Any]) -> None:
    """Affiche les explications de l'agent et sa proposition."""
    analyse = tour["analyse"]
    print(f"\nÉchecs de l'essai {tour['essai_lu']}, expliqués par l'agent :")
    for explication in analyse["explications"]:
        print(f"  {explication['question']} [{explication['origine']}]")
        print(f"    {explication['explication']}")
    for lecture in analyse["lectures_suspectes"]:
        print(f"  Lecture à vérifier : {lecture}")
    proposition = analyse["proposition"]
    if proposition is None:
        print(f"\nPas de nouvel essai : {analyse['raison_arret']}")
        return
    reglages = Reglages.model_validate(proposition["reglages"]).convertir()
    print(f"\nProposition : {reglages.nom}")
    print(f"  Problème : {proposition['probleme']}")
    print(f"  Raison : {proposition['raison']}")
    print(f"  Effet attendu : {proposition['sens']}. {proposition['effet_attendu']}")


def commande_agent(arguments: argparse.Namespace) -> None:
    """Laisse l'agent choisir ses essais, avec ou sans accord."""
    lire_cles(Path.cwd() / ".env")
    nom = f"{arguments.mode}-{arguments.lancement}"
    llm = creer_llm(arguments.api)
    print(f"Suivi Langfuse : {'actif' if est_actif() else 'pas de clés, inactif'}")
    atelier = _ouvrir(arguments)
    with ouvrir_memoire(atelier.racine) as memoire, suivre(nom, llm) as llm_suivi:
        boucle = creer_boucle(atelier, llm_suivi, nom, arguments.mode, memoire)
        etapes = suivre_boucle(boucle, nommer_fil(atelier.corpus.nom, nom))
        reponse = None
        while True:
            try:
                etape, changement = etapes.send(reponse)
            except StopIteration:
                break
            reponse = None
            if etape == "analyser":
                _afficher_analyse(changement.get("attente") or changement["tours"][0])
            elif etape == "question":
                reponse = input("\nEntrée pour accepter, ou écris ta remarque : ")
            elif etape == "lancer":
                tour = changement["tours"][0]
                print(f"\nEssai {tour['essai']} : {tour['trouvees']} trouvées")
            elif etape in ("conclure", "fini"):
                if bilan := changement["tours"][-1:]:
                    _afficher_analyse(bilan[0])
                _afficher_fin(Journal.model_validate(changement["journal"]))


def commande_juger(_: argparse.Namespace) -> None:
    """Crée la page où une personne juge des explications tirées au sort."""
    print("Lecture des documents...")
    # Aucun essai n'est lancé : harrier n'est pas utile ici
    atelier = ouvrir_atelier(Path.cwd(), creer_tokeniseur(), None, CORPUS["finance"])
    noms = [f"auto-{numero}" for numero in LANCEMENTS]
    jugements = lire_jugements(atelier.essais, noms)
    avis = [jugement.avis for jugement in jugements]
    if None not in avis:
        justes = avis.count("juste")
        utile = "utile" if justes >= MINIMUM_JUSTES else "pas utile"
        print(f"{justes} explications justes sur {len(avis)} : l'agent est {utile}")
        return
    sortie = Path.cwd() / "cartes/jugement-agent.html"
    creer_page(atelier, jugements, sortie)
    print(f"{len(jugements)} explications à juger : {sortie}")
    webbrowser.open(sortie.as_uri())


def commande_consignes(arguments: argparse.Namespace) -> None:
    """Compare trois consignes pour Qwen, avec le même réglage."""
    lire_cles(Path.cwd() / ".env")
    llm = creer_llm(arguments.api)
    print("Lecture des documents...")
    atelier = ouvrir_atelier(
        Path.cwd(), creer_tokeniseur(), creer_vectoriseur(), CORPUS["finance"]
    )
    with suivre("consignes", llm) as llm_suivi:
        consignes = demander_consigne(atelier, llm_suivi)
    agent = consignes.agent
    print(f"\nCe que l'agent a vu : {agent.analyse}")
    print(f"\nSa consigne : {agent.traduction}")
    print(f"\nSa raison : {agent.raison}\n", flush=True)
    for resultat in comparer_consignes(atelier, consignes):
        nombres = resultat.trouvees
        print(
            f"Essai {resultat.essai}, consigne {resultat.nom} : "
            f"{nombres[500]} / {nombres[1000]} / {nombres[2000]} trouvées à "
            f"500 / 1000 / 2000 tokens ; Qwen met {resultat.premiers} bons passages "
            "en premier",
            flush=True,
        )
        if resultat.part is not None:
            print(
                f"  Gagnées : {', '.join(resultat.gagnees) or 'aucune'} ; perdues : "
                f"{', '.join(resultat.perdues) or 'aucune'} ; première dans "
                f"{resultat.part:.1%} des tirages"
            )


def commande_oublis(arguments: argparse.Namespace) -> None:
    """Cherche les autres preuves de nos questions, et compte celles retrouvées."""
    lire_cles(Path.cwd() / ".env")
    llm = creer_llm(arguments.api)
    corpus = CORPUS[arguments.groupe]
    nom = arguments.groupe
    if arguments.cachees:
        if nom not in CACHEES:
            raise ValueError(f"Pas de questions cachées pour {nom}")
        corpus = replace(corpus, questions=CACHEES[nom])
        nom += "-cachees"
    print("Lecture des documents...")
    atelier = ouvrir_atelier(
        Path.cwd(), creer_tokeniseur(), creer_vectoriseur(), corpus
    )
    lignes = (Path.cwd() / corpus.questions).read_text(encoding="utf-8").splitlines()
    attendus = {f["id"]: retirer_indices(f["attendu"]) for f in map(json.loads, lignes)}
    chemin = Path.cwd() / DOSSIER / f"{nom}.jsonl"
    recherches = lire_recherches(chemin)
    faites = {recherche.question for recherche in recherches}
    reste = [q for q in atelier.questions if q.identifiant not in faites]
    if reste:
        print(f"Recherche des passages pour {len(reste)} questions...", flush=True)
        demandes = [(q, attendus[q.identifiant]) for q in reste]
        candidats = chercher_candidats(atelier, demandes)
        travail = [(*d, c) for d, c in zip(demandes, candidats, strict=True)]
        nouvelles = chercher_tout(llm, travail, atelier.documents)
        for recherche in garder_recherches(chemin, nouvelles):
            recherches.append(recherche)
            print(
                f"{len(recherches):3} sur {len(atelier.questions)} : "
                f"{recherche.question}, {len(recherche.proposees)} proposées",
                flush=True,
            )
    bilan = noter(atelier.questions, recherches)
    cout = sum(a.cout_api or 0 for r in recherches for a in r.appels)
    print(
        f"\nAutres endroits connus : {bilan.connues}"
        f"\nPrésents dans les passages lus : {bilan.lisibles}"
        f"\nRetrouvés : {bilan.retrouvees} ({bilan.retrouvees / bilan.connues:.0%})"
        f"\nQuestions où il en manque : {', '.join(bilan.ratees) or 'aucune'}"
        f"\nEndroits nouveaux, à vérifier : {bilan.nouvelles}"
        f"\nPrix avec l'API : {cout:.2f} $"
    )
    questions = {question.identifiant: question for question in atelier.questions}
    par_question = {recherche.question: recherche for recherche in recherches}
    for nom_question, debuts in OUBLIEES.get(nom, {}).items():
        for debut in debuts:
            trouvee = est_retrouvee(
                questions[nom_question], debut, par_question[nom_question]
            )
            etat = "retrouvée" if trouvee else "ratée"
            print(f"Preuve oubliée au départ, {nom_question} : {etat}")


def commande_juger_oublis(_: argparse.Namespace) -> None:
    """Crée la page où une personne juge des endroits nouveaux, tirés au sort."""
    documents = {}
    groupes = {}
    fiches = {}
    for nom, corpus in GROUPES_MESURES.items():
        lus = {d.identifiant: d for d in lire_extraits(Path.cwd(), corpus)}
        chemin = CACHEES[corpus] if nom.endswith("cachees") else PROPOSITIONS[corpus]
        lignes = chemin.read_text(encoding="utf-8").splitlines()
        fiches |= {fiche["id"]: fiche for fiche in map(json.loads, lignes)}
        recherches = lire_recherches(DOSSIER / f"{nom}.jsonl")
        groupes[nom] = (charger_questions(chemin, lus), recherches)
        documents |= lus
    tirage = tirer_nouvelles(groupes, DOSSIER / FICHIER_JUGEMENT)
    avis = [fiche.get("avis") for fiche in tirage]
    if None not in avis:
        print(f"{len(avis) - avis.count('refusée')} endroits justes sur {len(avis)}")
        return
    questions = {q.identifiant: q for liste, _ in groupes.values() for q in liste}
    choisies = []
    for fiche in tirage:
        proposee = PreuveProposee.model_validate(fiche["preuve"])
        preuve = Preuve(
            proposee.document,
            Zone(*proposee.reponse),
            tuple(Zone(*zone) for zone in proposee.contextes),
        )
        question = replace(
            questions[fiche["question"]], identifiant=fiche["id"], preuves=(preuve,)
        )
        details = fiches[fiche["question"]] | {"raison": proposee.pourquoi}
        choisies.append((question, details))
    sortie = Path.cwd() / "cartes/jugement-oublis.html"
    print("Préparation des images...")
    ecrire_validation(choisies, documents, DOSSIER_PDF, sortie)
    print(f"{len(choisies)} endroits à juger : {sortie}")
    webbrowser.open(sortie.as_uri())


def _afficher_fin(journal: Journal) -> None:
    """Affiche le choix final de l'agent et ce que le LLM a lu et écrit."""
    print(f"\nArrêt : {journal.arret}")
    for tour in journal.tours:
        if tour.essai:
            print(f"  Essai {tour.essai} : {tour.trouvees} trouvées")
    print(f"Choix de l'agent : essai {journal.essai_choisi}")
    print(f"  {journal.configuration.nom}")
    appels = [appel for tour in journal.tours for appel in tour.appels]
    print(
        f"{len(appels)} appels du LLM : {sum(a.tokens_lus for a in appels)} tokens "
        f"lus, {sum(a.tokens_ecrits for a in appels)} écrits"
    )


def commande_finale(arguments: argparse.Namespace) -> None:
    """Compare les concurrents sur les questions cachées."""
    corpus = CORPUS[arguments.corpus]
    print("Lecture des documents...")
    atelier = ouvrir_atelier(
        Path.cwd(), creer_tokeniseur(), creer_vectoriseur(), cacher(corpus)
    )
    for resultat in comparer_concurrents(atelier, corpus):
        if isinstance(resultat, Bilan):
            _afficher_bilan(resultat)
        else:
            print(f"Essai {resultat.numero} mesuré", flush=True)


def _afficher_bilan(bilan: Bilan) -> None:
    """Affiche les scores, les duels de l'agent et la décision."""
    print(f"\n{'Concurrent':16} {'500':>4} {'1000':>5} {'2000':>5}   Réglage")
    for score in bilan.scores:
        nombres = score.trouvees
        print(
            f"{score.concurrent:16} {nombres[500]:4} {nombres[1000]:5} "
            f"{nombres[2000]:5}   {score.configuration.nom}"
        )
    print()
    montres = set()
    for duel in bilan.duels:
        # Deux lancements avec le même réglage donnent les mêmes duels
        contenu = (duel.contre, *duel.gagnees, "", *duel.perdues)
        if contenu in montres:
            continue
        montres.add(contenu)
        print(
            f"{duel.agent} contre {duel.contre} : {len(duel.gagnees)} gagnées, "
            f"{len(duel.perdues)} perdues, premier dans {duel.part:.1%} des tirages"
        )
    print(f"\n{bilan.verdict}")


def commande_parent(arguments: argparse.Namespace) -> None:
    """Essaie de lire aussi ce qui entoure les passages trouvés."""

    def ouvrir(corpus: Corpus) -> Atelier:
        print(f"\nLecture des documents : {corpus.nom}", flush=True)
        return ouvrir_atelier(
            Path.cwd(), creer_tokeniseur(), creer_vectoriseur(), corpus
        )

    def afficher(ligne: Ligne) -> None:
        lu = f"lire {ligne.lecture}" if ligne.lecture else "réglage actuel"
        lu += " (1er)" if ligne.premiers else ""
        nombres = " / ".join(f"{n:2}" for n in ligne.trouvees.values())
        print(
            f"  {ligne.corpus:10} essai {ligne.essai:2} : chercher {ligne.recherche}, "
            f"{lu:14} : {nombres} sur {ligne.questions}",
            flush=True,
        )

    print("Questions trouvées à 500 / 1000 / 2000 tokens")
    if arguments.final:
        verdict = comparer_parent(ouvrir, CORPUS.__getitem__, cacher, Path.cwd())
        for ligne in verdict.lignes:
            afficher(ligne)
        print(
            f"\nGagnées : {len(verdict.gagnees)} ; perdues : {len(verdict.perdues)}"
            f"\nNouveau réglage premier dans {verdict.part:.1%} des tirages"
            f"\n{decrire_verdict(verdict)}"
        )
        return
    corpus = [CORPUS[nom] for nom in arguments.corpus]
    for resultat in essayer_parent(ouvrir, corpus, Path.cwd(), arguments.premier):
        if isinstance(resultat, Ligne):
            afficher(resultat)
        else:
            taille = resultat.recherche or "comme l'agent"
            reste = ", premier passage seulement" if resultat.premiers else ""
            print(
                f"\nChoix : chercher {taille}, lire {resultat.lecture}{reste} "
                f"({resultat.trouvees} questions trouvées)"
            )


def commande_niveaux(arguments: argparse.Namespace) -> None:
    """Compare les niveaux de titres de la lecture et ceux de la taille."""
    corpus = CORPUS[arguments.corpus]
    print("Lecture des documents...")
    atelier = ouvrir_atelier(
        Path.cwd(),
        creer_tokeniseur(),
        creer_vectoriseur(),
        prendre_miennes(corpus) if arguments.miennes else corpus,
    )
    for resultat in comparer_niveaux(atelier, corpus.essais):
        if isinstance(resultat, Fiche):
            nombres = resultat.resultats
            print(
                f"\nEssai {resultat.numero} : {resultat.configuration.nom}"
                f"\n  Plafond du découpage : {nombres.plafond}"
                f"\n  Trouvées à 500 / 1000 / 2000 tokens : "
                f"{' / '.join(str(n) for n in nombres.trouvees.values())} "
                f"sur {nombres.questions}",
                flush=True,
            )
            continue
        print(
            f"\nGagnées : {', '.join(resultat.gagnees) or 'aucune'}"
            f"\nPerdues : {', '.join(resultat.perdues) or 'aucune'}"
            f"\nTitres perdus récupérés : {len(resultat.recuperees)} "
            f"sur {len(resultat.titres_perdus)}"
            f"\nNiveaux par taille premiers dans {resultat.part:.1%} des tirages"
        )


def commande_recalculer(arguments: argparse.Namespace) -> None:
    """Refait les résultats d'une autre façon et montre les désaccords."""
    atelier = _ouvrir(arguments)
    dossier = atelier.essais
    total = 0
    desaccords = []
    for fiche in garder_comparables(lire_fiches(dossier)):
        vue = atelier.preparer_vue(
            fiche.configuration.tableaux, fiche.configuration.niveaux
        )
        questions = {question.identifiant: question for question in vue.questions}
        for ligne in lire_questions(dossier, fiche.numero):
            total += 1
            trouvee = retrouver_reponse(
                questions[ligne.question],
                ligne,
                vue.documents,
                atelier.tokeniseur,
            )
            if trouvee != (ligne.etat is Etat.TROUVEE):
                desaccords.append(f"essai {fiche.numero}, {ligne.question}")
    print(f"\n{total - len(desaccords)} résultats identiques sur {total}")
    for desaccord in desaccords:
        print(f"  À regarder : {desaccord}")


def _trouver_precedent(configuration: Configuration, fiches: list[Fiche]) -> int | None:
    """Trouve un essai qui n'a qu'un seul réglage différent.

    On préfère les mêmes réglages avec d'autres tableaux, puis avec un autre
    contexte, puis avec une autre taille, puis avec une autre stratégie.
    """
    ordre_reglages = (
        "tableaux",
        "contexte",
        "taille",
        "strategie",
        "recherche",
        "racines",
        "reranker",
        "combine",
    )
    voisins = []
    for fiche in fiches:
        autre = fiche.configuration
        differences = [
            nom
            for nom in ordre_reglages
            if getattr(autre, nom) != getattr(configuration, nom)
        ]
        if len(differences) == 1:
            ordre = ordre_reglages.index(differences[0])
            voisins.append((ordre, fiche.numero))
    return min(voisins)[1] if voisins else None


def _trouver_suivante(atelier: Atelier) -> tuple[Configuration, list[Fiche]] | None:
    """Trouve la prochaine configuration du plan qui n'a pas de résultat."""
    fiches = garder_a_jour(atelier, lire_fiches(atelier.essais))
    plan = lister_grille() if atelier.corpus.repere else lister_plan(fiches)
    faites = {fiche.configuration for fiche in fiches}
    restantes = [configuration for configuration in plan if configuration not in faites]
    return (restantes[0], fiches) if restantes else None


def commande_grille(arguments: argparse.Namespace) -> None:
    """Lance toutes les configurations du plan qui n'ont pas encore de résultat."""
    atelier = _ouvrir(arguments)
    while suivante := _trouver_suivante(atelier):
        configuration, fiches = suivante
        precedent = _trouver_precedent(configuration, fiches)
        fiche = lancer_essai(atelier, configuration, arguments.raison, precedent)
        afficher_fiche(fiche)
        if fiche.arret:
            raise ValueError(f"L'essai {fiche.numero} a raté un contrôle bloquant")


def _lire_resultats(ateliers: dict[str, Atelier]) -> dict[Methode, Resultat]:
    """Lit les essais de recherche déjà faits sur les deux groupes de documents."""
    fiches = {
        nom: {
            fiche.configuration: fiche
            for fiche in garder_a_jour(atelier, lire_fiches(atelier.essais))
        }
        for nom, atelier in ateliers.items()
    }
    resultats: dict[Methode, Resultat] = {}
    # La fin du plan n'est connue qu'après le début : on relit deux fois
    for _ in range(2):
        for methode in lister_methodes(resultats):
            essais = {nom: fiches[nom].get(methode.appliquer(nom)) for nom in ateliers}
            if None in essais.values():
                continue
            trouvees = {
                nom: np.array(
                    [
                        ligne.etat is Etat.TROUVEE
                        for ligne in lire_questions(ateliers[nom].essais, fiche.numero)
                    ],
                    dtype=np.int64,
                )
                for nom, fiche in essais.items()
            }
            resultats[methode] = Resultat(
                trouvees, sum(f.resultats.trouvees[500] for f in essais.values())
            )
    return resultats


def _afficher_recherches(resultats: dict[Methode, Resultat]) -> None:
    """Affiche le bilan des essais de recherche et la décision."""
    print(f"\n{'Recherche':34} {'notices':>8} {'PDF':>4} {'total':>6} {'tirages':>8}")
    for methode, resultat in resultats.items():
        notices, pdf = (int(resultat.trouvees[nom].sum()) for nom in ("rcp", "pdf"))
        fin = ""
        if methode != REFERENCE:
            part = calculer_part(resultats[REFERENCE], resultat)
            verdict = "retenue" if est_retenue(methode, resultats) else "écartée"
            fin = f"{part:8.1%}  {verdict}"
        print(f"{methode.nom:34} {notices:8} {pdf:4} {resultat.total:6} {fin}")
    choix = choisir(resultats)
    total = resultats[choix].total
    atteint = "atteint" if total >= OBJECTIF else "pas atteint"
    print(f"\nRecherche gardée : {choix.nom}, {total} questions trouvées")
    print(f"Objectif de {OBJECTIF} : {atteint}")


def commande_recherche(_: argparse.Namespace) -> None:
    """Lance les essais de recherche qui manquent, puis applique la règle."""
    print("Lecture des documents...")
    modeles = (creer_tokeniseur(), creer_vectoriseur())
    ateliers = {nom: ouvrir_atelier(Path.cwd(), *modeles, CORPUS[nom]) for nom in BASES}
    while True:
        resultats = _lire_resultats(ateliers)
        restantes = [m for m in lister_methodes(resultats) if m not in resultats]
        if not restantes:
            break
        for nom, atelier in ateliers.items():
            fiches = garder_a_jour(atelier, lire_fiches(atelier.essais))
            numeros = {fiche.configuration: fiche.numero for fiche in fiches}
            configuration = restantes[0].appliquer(nom)
            if configuration in numeros:
                continue
            reference = numeros.get(REFERENCE.appliquer(nom))
            raison = "Plan de recherche : voir docs/plan-recherche.md"
            fiche = lancer_essai(atelier, configuration, raison, reference)
            afficher_fiche(fiche)
            if fiche.arret:
                raise ValueError(f"L'essai {fiche.numero} a raté un contrôle bloquant")
    _afficher_recherches(resultats)


def commande_comparer(arguments: argparse.Namespace) -> None:
    """Compare deux essais, question par question."""
    dossier = Path.cwd() / CORPUS[arguments.corpus].essais
    noms = {fiche.numero: fiche.configuration.nom for fiche in lire_fiches(dossier)}
    reussites = []
    for numero in (arguments.avant, arguments.apres):
        if numero not in noms:
            raise ValueError(f"L'essai {numero} n'existe pas")
        lignes = lire_questions(dossier, numero)
        if not lignes:
            raise ValueError(f"L'essai {numero} s'est arrêté avant la mesure")
        reussites.append({r.question: r.etat is Etat.TROUVEE for r in lignes})
    avant, apres = reussites
    if avant.keys() != apres.keys():
        raise ValueError("Ces deux essais n'ont pas les mêmes questions")

    resultat = comparer_deux(
        np.array(list(avant.values())), np.array([apres[nom] for nom in avant])
    )
    print(f"Essai {arguments.avant} : {noms[arguments.avant]}")
    print(f"Essai {arguments.apres} : {noms[arguments.apres]}")
    print(f"  Questions gagnées : {resultat.gagnees}")
    print(f"  Questions perdues : {resultat.perdues}")
    print(f"  Écart : {resultat.gagnees - resultat.perdues:+d}")
    print(f"  Intervalle à 95 % : de {resultat.bas:+.0f} à {resultat.haut:+.0f}")
    print("  Écart net" if resultat.nette else "  Peut venir du hasard")


def commande_objectif(arguments: argparse.Namespace) -> None:
    """Écrit l'objectif d'un corpus, une seule fois."""
    dossier = Path.cwd() / CORPUS[arguments.corpus].essais
    objectif = Objectif(
        trouvees=arguments.trouvees,
        essais=arguments.essais,
        raison=arguments.raison,
        date=datetime.now().astimezone(),
        essais_connus=[fiche.numero for fiche in lire_fiches(dossier)],
    )
    enregistrer_objectif(objectif, dossier)
    print(
        f"Objectif écrit : {objectif.trouvees} questions trouvées, "
        f"en {objectif.essais} essais au maximum"
    )


def commande_carte(arguments: argparse.Namespace) -> None:
    """Crée la carte des résultats et l'ouvre dans le navigateur."""
    atelier = _ouvrir(arguments)
    donnees = preparer_donnees(atelier)
    sortie = atelier.racine / atelier.corpus.carte
    creer_carte(donnees, sortie)
    print(f"Carte écrite : {sortie}")
    webbrowser.open(sortie.as_uri())


def _ajouter_corpus(commande: argparse.ArgumentParser) -> None:
    """Ajoute l'option qui choisit les documents."""
    commande.add_argument(
        "--corpus", choices=list(CORPUS), default=RCP.nom, help="documents utilisés"
    )


def _ajouter_groupe(commande: argparse.ArgumentParser) -> None:
    """Ajoute l'option qui choisit les PDF à lire."""
    commande.add_argument(
        "--groupe", choices=list(SOURCES), default="pdf", help="PDF à lire"
    )


def creer_analyseur() -> argparse.ArgumentParser:
    """Décrit les commandes et leurs options."""
    analyseur = argparse.ArgumentParser(prog="ragwright")
    commandes = analyseur.add_subparsers(required=True, metavar="commande")

    extraire = commandes.add_parser("extraire", help="lire les PDF de travail")
    _ajouter_groupe(extraire)
    extraire.set_defaults(fonction=commande_extraire)

    controler = commandes.add_parser(
        "controler-extraction", help="comparer 20 pages avec leur texte"
    )
    _ajouter_groupe(controler)
    controler.set_defaults(fonction=commande_controler_extraction)

    lire = commandes.add_parser("lire", help="lire un PDF quelconque avec Docling")
    lire.add_argument("pdf", type=Path, help="fichier PDF")
    lire.add_argument("--nom", help="nom écrit devant chaque passage")
    lire.set_defaults(fonction=commande_lire)

    valider = commandes.add_parser(
        "valider-questions", help="valider les prochaines questions"
    )
    _ajouter_groupe(valider)
    valider.add_argument(
        "--cachees", action="store_true", help="valider les questions cachées"
    )
    valider.set_defaults(fonction=commande_valider_questions)

    verifier = commandes.add_parser("verifier", help="refaire le score connu : 36/40")
    verifier.set_defaults(fonction=commande_verifier, corpus=RCP.nom)

    recalculer = commandes.add_parser(
        "recalculer", help="refaire les résultats d'une autre façon"
    )
    _ajouter_corpus(recalculer)
    recalculer.set_defaults(fonction=commande_recalculer)

    essai = commandes.add_parser("essai", help="lancer un essai")
    essai.add_argument("strategie", type=Strategie, choices=list(Strategie))
    essai.add_argument("--taille", type=int, choices=(128, 256, 512, 1024), default=256)
    essai.add_argument(
        "--contexte", type=Contexte, choices=list(Contexte), default=Contexte.NOM
    )
    essai.add_argument(
        "--tableaux",
        type=Tableaux,
        choices=list(Tableaux),
        default=Tableaux.TEL_QUEL,
        help="façon d'écrire les tableaux",
    )
    essai.add_argument(
        "--recherche",
        type=Recherche,
        choices=list(Recherche),
        default=Recherche.SENS,
        help="ce qui classe les passages",
    )
    essai.add_argument(
        "--racines", action="store_true", help="réduire les mots pour BM25"
    )
    essai.add_argument(
        "--reranker",
        type=Reranker,
        choices=list(Reranker),
        default=Reranker.AUCUN,
        help="modèle qui relit les 50 premiers passages",
    )
    essai.add_argument(
        "--combine", action="store_true", help="fusionner recherche et reranker"
    )
    essai.add_argument(
        "--embeddings",
        default=MODELE,
        help="modèle qui cherche par le sens, ajouté depuis l'interface",
    )
    _ajouter_corpus(essai)
    essai.add_argument("--precedent", type=int, help="numéro de l'essai à comparer")
    essai.add_argument("--raison", required=True, help="pourquoi cet essai")
    essai.set_defaults(fonction=commande_essai)

    refaire = commandes.add_parser(
        "refaire", help="refaire les essais dont les questions ont changé"
    )
    _ajouter_corpus(refaire)
    refaire.set_defaults(fonction=commande_refaire)

    regles = commandes.add_parser(
        "regles", help="laisser les règles écrites choisir leurs essais"
    )
    _ajouter_corpus(regles)
    regles.set_defaults(fonction=commande_regles)

    agent = commandes.add_parser("agent", help="laisser l'agent choisir ses essais")
    _ajouter_corpus(agent)
    agent.add_argument(
        "--mode",
        choices=("guide", "auto"),
        default="guide",
        help="guide : demander un accord avant chaque essai",
    )
    agent.add_argument(
        "--lancement",
        type=int,
        default=1,
        help="numéro du lancement, repris s'il existe",
    )
    agent.add_argument(
        "--api", action="store_true", help="payer avec la clé d'API du fichier .env"
    )
    agent.set_defaults(fonction=commande_agent)

    finale = commandes.add_parser(
        "finale", help="comparer les concurrents sur les questions cachées"
    )
    finale.add_argument(
        "--corpus",
        choices=sorted(set(CACHEES) & set(CORPUS)),
        default="finance",
        help="documents utilisés",
    )
    finale.set_defaults(fonction=commande_finale)

    parent = commandes.add_parser(
        "parent", help="essayer de lire aussi ce qui entoure les passages trouvés"
    )
    parent.add_argument(
        "--corpus",
        nargs="+",
        choices=sorted(set(CACHEES) & set(CORPUS)),
        default=["finance"],
        help="documents utilisés pour choisir",
    )
    parent.add_argument(
        "--premier",
        action="store_true",
        help="agrandir seulement le premier passage",
    )
    parent.add_argument(
        "--final",
        action="store_true",
        help="comparer le réglage choisi sur les questions cachées",
    )
    parent.set_defaults(fonction=commande_parent)

    niveaux = commandes.add_parser(
        "niveaux", help="comparer deux façons de trouver les niveaux de titres"
    )
    niveaux.add_argument(
        "--corpus",
        choices=sorted(set(CACHEES) & set(CORPUS)),
        required=True,
        help="documents utilisés",
    )
    niveaux.add_argument(
        "--miennes", action="store_true", help="mesurer avec les questions de `ajouter`"
    )
    niveaux.set_defaults(fonction=commande_niveaux)

    consignes = commandes.add_parser(
        "consignes", help="comparer trois consignes pour le reranker Qwen"
    )
    consignes.add_argument(
        "--api", action="store_true", help="payer avec la clé d'API du fichier .env"
    )
    consignes.set_defaults(fonction=commande_consignes)

    ajouter_commandes(commandes)

    oublis = commandes.add_parser(
        "oublis", help="tester la recherche de preuves oubliées sur nos questions"
    )
    _ajouter_groupe(oublis)
    oublis.add_argument(
        "--cachees", action="store_true", help="utiliser les questions cachées"
    )
    oublis.add_argument(
        "--api", action="store_true", help="payer avec la clé d'API du fichier .env"
    )
    oublis.set_defaults(fonction=commande_oublis)

    juger_oublis = commandes.add_parser(
        "juger-oublis", help="juger 10 endroits nouveaux, tirés au sort"
    )
    juger_oublis.set_defaults(fonction=commande_juger_oublis)

    juger = commandes.add_parser(
        "juger", help="juger des explications de l'agent tirées au sort"
    )
    juger.set_defaults(fonction=commande_juger)

    grille = commandes.add_parser("grille", help="lancer les configurations restantes")
    _ajouter_corpus(grille)
    grille.add_argument("--raison", default="Essais du plan", help="pourquoi")
    grille.set_defaults(fonction=commande_grille)

    recherche = commandes.add_parser(
        "recherche", help="lancer les essais de recherche sur tous les documents"
    )
    recherche.set_defaults(fonction=commande_recherche)

    comparer = commandes.add_parser("comparer", help="comparer deux essais")
    comparer.add_argument("avant", type=int, help="numéro du premier essai")
    comparer.add_argument("apres", type=int, help="numéro du second essai")
    _ajouter_corpus(comparer)
    comparer.set_defaults(fonction=commande_comparer)

    objectif = commandes.add_parser("objectif", help="écrire l'objectif d'un corpus")
    _ajouter_corpus(objectif)
    objectif.add_argument("--trouvees", type=int, required=True)
    objectif.add_argument("--essais", type=int, required=True)
    objectif.add_argument("--raison", required=True)
    objectif.set_defaults(fonction=commande_objectif)

    carte = commandes.add_parser("carte", help="créer et ouvrir la carte")
    _ajouter_corpus(carte)
    carte.set_defaults(fonction=commande_carte)

    ajouter_reponses(commandes)
    ajouter_interface(commandes)
    return analyseur


def main() -> None:
    """Lit la commande et la lance."""
    # Sans cela, un accent peut arrêter le programme dans un vieux terminal
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    try:
        charger_projets(Path.cwd())
        arguments = creer_analyseur().parse_args()
        arguments.fonction(arguments)
    except (ValueError, FileExistsError, FileNotFoundError, ImportError) as erreur:
        sys.exit(f"Erreur : {erreur}")
