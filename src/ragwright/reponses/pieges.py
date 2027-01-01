"""Prépare les questions sans réponse d'un corpus, en reprenant après un arrêt."""

from collections.abc import Callable
from pathlib import Path

from ragwright.agent.llm import Llm, traiter_ensemble
from ragwright.agent.pieges import (
    Piege,
    convertir,
    ecrire_piege,
    est_sans_reponse,
    tirer_sujets,
)
from ragwright.agent.questions import Relecture, relire_question
from ragwright.documents.modele import Document
from ragwright.essais.atelier import Atelier
from ragwright.essais.corpus import Corpus
from ragwright.preparation import Etape
from ragwright.questions.candidats import chercher_candidats
from ragwright.questions.modele import Question
from ragwright.reponses.fiches import Bloc, Champ, Choix, FicheAvis, lire_avis

# Une personne en garde 10 : quelques-unes seront refusées
NOMBRE = 13
VOULUES = 10
# Au-delà, le document ne permet pas assez de questions
SUJETS_MAXIMUM = 60
# Texte montré à la personne autour de l'endroit, de chaque côté
CARACTERES_AUTOUR = 2_500
CHAMPS = [
    Champ(
        nom="avis",
        titre="Cette question sans réponse est-elle bonne ?",
        choix=[
            Choix(valeur="acceptée", texte="Accepter", ton="ok"),
            Choix(valeur="refusée", texte="Refuser", ton="non"),
        ],
    )
]


def trouver_dossier(racine: Path, corpus: Corpus) -> Path:
    """Donne le dossier des questions sans réponse, à côté des autres questions."""
    return racine / corpus.questions.parent / "sans-reponse"


def proposer_pieges(
    atelier: Atelier, llm: Llm, nombre: int, dire: Callable[[str], None]
) -> list[Piege]:
    """Écrit des questions sans réponse, et retire celles qui en ont une.

    Args:
        atelier: Documents et modèles de recherche.
        llm: Modèle qui écrit et qui relit.
        nombre: Nombre de questions voulues.
        dire: Montre l'avancement.

    Returns:
        Les questions gardées, dans l'ordre du tirage.
    """
    dossier = trouver_dossier(atelier.racine, atelier.corpus)
    ecrits = Etape(dossier / "ecrites.jsonl", Piege)
    relus = Etape(dossier / "relectures.jsonl", Relecture)
    sujets = tirer_sujets(atelier.documents, atelier.corpus.nom)[:SUJETS_MAXIMUM]

    def garder() -> list[Piege]:
        bonnes = {r.question for r in relus.faits if est_sans_reponse(r)}
        gardes = [p for p in ecrits.faits if p.sujet.id in bonnes]
        return sorted(gardes, key=lambda p: p.sujet.id)[:nombre]

    while True:
        # Une question écrite avant un arrêt est relue d'abord
        faites = {r.question for r in relus.faits}
        attente = [p for p in ecrits.faits if p.question and p.sujet.id not in faites]
        if not attente:
            manque = nombre - len(garder())
            essayes = {p.sujet.id for p in ecrits.faits}
            suivants = [s for s in sujets if s.id not in essayes][: max(0, manque)]
            if not suivants:
                return garder()
            for piege in traiter_ensemble(
                lambda s: ecrire_piege(llm, atelier.documents[s.endroit.document], s),
                suivants,
            ):
                ecrits.ajouter(piege)
                if not piege.question:
                    dire(f"  {piege.sujet.id} : aucune question possible")
            continue
        candidats = chercher_candidats(
            # Ce que dit le document sur ce sujet aide à trouver les bons passages
            atelier,
            [(convertir(p), p.manque) for p in attente],
        )
        for relecture in traiter_ensemble(
            lambda t: relire_question(llm, convertir(t[0]), t[1], atelier.documents),
            list(zip(attente, candidats, strict=True)),
        ):
            relus.ajouter(relecture)
            verdict = (
                "sans réponse, gardée"
                if est_sans_reponse(relecture)
                else "le document répond, retirée"
            )
            dire(f"  {relecture.question} : {verdict}")


def lire_gardes(racine: Path, corpus: Corpus) -> list[Piege]:
    """Relit les questions que l'agent relecteur n'a pas su résoudre."""
    dossier = trouver_dossier(racine, corpus)
    relus = Etape(dossier / "relectures.jsonl", Relecture).faits
    bonnes = {r.question for r in relus if est_sans_reponse(r)}
    ecrits = Etape(dossier / "ecrites.jsonl", Piege).faits
    gardes = [p for p in ecrits if p.sujet.id in bonnes]
    return sorted(gardes, key=lambda p: p.sujet.id)[:NOMBRE]


def preparer_fiche(piege: Piege, document: Document) -> FicheAvis:
    """Montre la question, et l'endroit du document dont elle s'approche."""
    endroit = piege.sujet.endroit
    debut, fin = endroit.zone
    avant = max(0, debut - CARACTERES_AUTOUR)
    return FicheAvis(
        id=piege.sujet.id,
        gauche=[
            Bloc(titre="Question", texte=piege.question, important=True),
            Bloc(titre="Ce qui manque, selon l'agent", texte=piege.manque),
            Bloc(
                titre="À vérifier",
                texte="Une vraie personne pourrait-elle poser cette question ?\n"
                "Es-tu d'accord que le document n'y répond pas ?",
                ton="milieu",
            ),
        ],
        droite=[
            Bloc(
                titre=f"{document.nom} : l'endroit le plus proche, surligné",
                texte=document.texte[avant : fin + CARACTERES_AUTOUR],
                marque=document.texte[debut:fin],
            )
        ],
        pdf=document.identifiant,
        page=endroit.page or 1,
    )


def lire_acceptes(racine: Path, corpus: Corpus) -> list[Question]:
    """Donne les questions sans réponse acceptées par une personne, 10 au maximum."""
    avis = lire_avis(trouver_dossier(racine, corpus) / "avis.jsonl")
    return [
        convertir(piege)
        for piege in lire_gardes(racine, corpus)
        if piege.sujet.id in avis and avis[piege.sujet.id].valeurs["avis"] == "acceptée"
    ][:VOULUES]
