"""Commandes du terminal : uv run ragwright <commande>."""

import argparse
import sys
import webbrowser
from collections import Counter
from datetime import datetime
from pathlib import Path

import numpy as np

from ragwright.carte.creer import (
    FICHIER_CARTE,
    creer_carte,
    garder_comparables,
    preparer_donnees,
)
from ragwright.decoupage.modele import Contexte, Strategie, ecrire_passage
from ragwright.decoupage.repere import lire_repere
from ragwright.documents.fichiers import (
    enregistrer_document,
    lire_document,
    lire_sources,
    verifier_pdf,
)
from ragwright.documents.modele import Document, SorteBloc
from ragwright.documents.pdf import lire_pdf
from ragwright.essais.atelier import (
    DOSSIER_CACHE,
    DOSSIER_ESSAIS,
    FICHIER_REPERE,
    Atelier,
    lancer_essai,
    ouvrir_atelier,
)
from ragwright.essais.fichiers import (
    enregistrer_objectif,
    lire_fiches,
    lire_questions,
)
from ragwright.essais.modele import REPERE, Configuration, Fiche, Objectif
from ragwright.extraction.controle import creer_controle
from ragwright.mesure.embeddings import creer_tokeniseur, creer_vectoriseur
from ragwright.mesure.mesurer import VERSION_MESURE, Etat
from ragwright.mesure.recalculer import retrouver_reponse
from ragwright.mesure.tirages import comparer_deux
from ragwright.mesure.verifier import RATEES_CONNUES, SCORE_CONNU, verifier_mesure
from ragwright.questions.validation import creer_validation

FICHIER_SOURCES = Path("data/sources_pdf.json")
DOSSIER_PDF = Path("data/documents/pdf")
DOSSIER_EXTRAITS = Path("data/documents/extraits")
FICHIER_PROPOSITIONS = Path("data/questions/pdf/propositions.jsonl")
FICHIER_QUESTIONS_V1 = Path("data/questions/sources/questions.jsonl")


def _ouvrir() -> Atelier:
    """Ouvre l'atelier dans le dossier courant, avec harrier."""
    print("Lecture des documents...")
    return ouvrir_atelier(Path.cwd(), creer_tokeniseur(), creer_vectoriseur())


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


def commande_extraire(_: argparse.Namespace) -> None:
    """Lit les PDF de travail et enregistre leur texte."""
    for source in lire_sources(FICHIER_SOURCES, "travail"):
        sortie = DOSSIER_EXTRAITS / f"{source.identifiant}.json"
        chemin = DOSSIER_PDF / f"{source.identifiant}.pdf"
        verifier_pdf(chemin, source)
        print(f"Lecture de {source.nom}...", flush=True)
        document, manques = lire_pdf(chemin, source.identifiant, source.nom)
        enregistrer_document(document, sortie)
        sortes = Counter(bloc.sorte for bloc in document.blocs)
        print(
            f"  {document.blocs[-1].page_fin} pages, {sortes[SorteBloc.TITRE]} titres, "
            f"{sortes[SorteBloc.TABLEAU]} tableaux"
        )
        for titre in manques:
            print(f"  Titre du sommaire non retrouvé : {titre}")


def _lire_extraits() -> list[Document]:
    """Relit les documents de travail déjà extraits des PDF."""
    return [
        lire_document(DOSSIER_EXTRAITS / f"{source.identifiant}.json")
        for source in lire_sources(FICHIER_SOURCES, "travail")
    ]


def commande_valider_questions(_: argparse.Namespace) -> None:
    """Crée la page où une personne valide les prochaines questions."""
    print("Préparation des images...")
    documents = {document.identifiant: document for document in _lire_extraits()}
    sortie = Path.cwd() / "cartes/validation-questions.html"
    nombre = creer_validation(FICHIER_PROPOSITIONS, documents, DOSSIER_PDF, sortie)
    if not nombre:
        print("Toutes les questions sont validées.")
        return
    print(f"{nombre} questions à valider : {sortie}")
    webbrowser.open(sortie.as_uri())


def commande_controler_extraction(_: argparse.Namespace) -> None:
    """Crée la page qui compare des pages de PDF avec leur texte."""
    documents = _lire_extraits()
    sortie = Path.cwd() / "cartes/controle-extraction.html"
    creer_controle(documents, DOSSIER_PDF, sortie)
    print(f"Page écrite : {sortie}")
    webbrowser.open(sortie.as_uri())


def commande_verifier(_: argparse.Namespace) -> None:
    """Refait le score connu du premier projet."""
    atelier = _ouvrir()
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
        )
    )
    afficher_fiche(
        lancer_essai(_ouvrir(), configuration, arguments.raison, arguments.precedent)
    )


def commande_recalculer(_: argparse.Namespace) -> None:
    """Refait les résultats d'une autre façon et montre les désaccords."""
    atelier = _ouvrir()
    dossier = atelier.racine / DOSSIER_ESSAIS
    questions = {question.identifiant: question for question in atelier.questions}
    total = 0
    desaccords = []
    for fiche in garder_comparables(lire_fiches(dossier)):
        for ligne in lire_questions(dossier, fiche.numero):
            total += 1
            trouvee = retrouver_reponse(
                questions[ligne.question],
                ligne,
                atelier.documents,
                atelier.tokeniseur,
            )
            if trouvee != (ligne.etat is Etat.TROUVEE):
                desaccords.append(f"essai {fiche.numero}, {ligne.question}")
    print(f"\n{total - len(desaccords)} résultats identiques sur {total}")
    for desaccord in desaccords:
        print(f"  À regarder : {desaccord}")


def lister_grille() -> list[Configuration]:
    """Donne les 18 configurations de la V0 dans l'ordre du plan, puis le repère."""
    strategies = (Strategie.FIXE, Strategie.RECURSIF, Strategie.TITRES)
    return [
        *(
            Configuration(strategie=strategie, taille=taille, contexte=contexte)
            for taille in (256, 128, 512)
            for contexte in Contexte
            for strategie in strategies
        ),
        REPERE,
    ]


def _trouver_precedent(configuration: Configuration, fiches: list[Fiche]) -> int | None:
    """Trouve un essai qui n'a qu'un seul réglage différent.

    On préfère la même stratégie sans les titres, puis la même stratégie avec une
    autre taille, puis la taille fixe.
    """
    voisins = []
    for fiche in fiches:
        autre = fiche.configuration
        differences = [
            nom
            for nom in ("contexte", "taille", "strategie")
            if getattr(autre, nom) != getattr(configuration, nom)
        ]
        if len(differences) == 1:
            ordre = ("contexte", "taille", "strategie").index(differences[0])
            voisins.append((ordre, fiche.numero))
    return min(voisins)[1] if voisins else None


def commande_grille(arguments: argparse.Namespace) -> None:
    """Lance toutes les configurations qui n'ont pas encore de résultat."""
    atelier = _ouvrir()
    dossier = atelier.racine / DOSSIER_ESSAIS
    for configuration in lister_grille():
        # Un essai fait avec une ancienne règle de mesure est à refaire
        fiches = [
            fiche
            for fiche in garder_comparables(lire_fiches(dossier))
            if fiche.versions.mesure == VERSION_MESURE
        ]
        if configuration in {fiche.configuration for fiche in fiches}:
            continue
        precedent = _trouver_precedent(configuration, fiches)
        fiche = lancer_essai(atelier, configuration, arguments.raison, precedent)
        afficher_fiche(fiche)


def commande_comparer(arguments: argparse.Namespace) -> None:
    """Compare deux essais, question par question."""
    dossier = Path.cwd() / DOSSIER_ESSAIS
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
    """Écrit l'objectif de la V1, une seule fois."""
    dossier = Path.cwd() / DOSSIER_ESSAIS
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


def commande_carte(_: argparse.Namespace) -> None:
    """Crée la carte des résultats et l'ouvre dans le navigateur."""
    atelier = _ouvrir()
    donnees = preparer_donnees(
        atelier.racine / DOSSIER_ESSAIS, atelier.documents, atelier.questions
    )
    sortie = atelier.racine / FICHIER_CARTE
    creer_carte(donnees, sortie)
    print(f"Carte écrite : {sortie}")
    webbrowser.open(sortie.as_uri())


def creer_analyseur() -> argparse.ArgumentParser:
    """Décrit les commandes et leurs options."""
    analyseur = argparse.ArgumentParser(prog="ragwright")
    commandes = analyseur.add_subparsers(required=True, metavar="commande")

    extraire = commandes.add_parser("extraire", help="lire les PDF de travail")
    extraire.set_defaults(fonction=commande_extraire)

    controler = commandes.add_parser(
        "controler-extraction", help="comparer 20 pages avec leur texte"
    )
    controler.set_defaults(fonction=commande_controler_extraction)

    valider = commandes.add_parser(
        "valider-questions", help="valider les prochaines questions sur les PDF"
    )
    valider.set_defaults(fonction=commande_valider_questions)

    verifier = commandes.add_parser("verifier", help="refaire le score connu : 36/40")
    verifier.set_defaults(fonction=commande_verifier)

    recalculer = commandes.add_parser(
        "recalculer", help="refaire les résultats d'une autre façon"
    )
    recalculer.set_defaults(fonction=commande_recalculer)

    essai = commandes.add_parser("essai", help="lancer un essai")
    essai.add_argument("strategie", type=Strategie, choices=list(Strategie))
    essai.add_argument("--taille", type=int, choices=(128, 256, 512), default=256)
    essai.add_argument(
        "--contexte", type=Contexte, choices=list(Contexte), default=Contexte.NOM
    )
    essai.add_argument("--precedent", type=int, help="numéro de l'essai à comparer")
    essai.add_argument("--raison", required=True, help="pourquoi cet essai")
    essai.set_defaults(fonction=commande_essai)

    grille = commandes.add_parser("grille", help="lancer les configurations restantes")
    grille.add_argument("--raison", default="Grille de la V0", help="pourquoi")
    grille.set_defaults(fonction=commande_grille)

    comparer = commandes.add_parser("comparer", help="comparer deux essais")
    comparer.add_argument("avant", type=int, help="numéro du premier essai")
    comparer.add_argument("apres", type=int, help="numéro du second essai")
    comparer.set_defaults(fonction=commande_comparer)

    objectif = commandes.add_parser("objectif", help="écrire l'objectif de la V1")
    objectif.add_argument("--trouvees", type=int, required=True)
    objectif.add_argument("--essais", type=int, required=True)
    objectif.add_argument("--raison", required=True)
    objectif.set_defaults(fonction=commande_objectif)

    carte = commandes.add_parser("carte", help="créer et ouvrir la carte")
    carte.set_defaults(fonction=commande_carte)
    return analyseur


def main() -> None:
    """Lit la commande et la lance."""
    # Sans cela, un accent peut arrêter le programme dans un vieux terminal
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    arguments = creer_analyseur().parse_args()
    try:
        arguments.fonction(arguments)
    except (ValueError, FileExistsError, FileNotFoundError) as erreur:
        sys.exit(f"Erreur : {erreur}")
