"""Tire au sort les réponses qu'une personne note, pour vérifier ensuite le juge.

Une réponse « je ne trouve pas » n'est pas tirée : le code sait déjà ce qu'elle vaut.
Les deux modèles se trompent rarement. Le tirage garde donc d'abord les réponses que le
code trouve suspectes, et y mêle des réponses abîmées exprès, avec une erreur réaliste.
"""

import json
import random
import re
from dataclasses import dataclass
from importlib.resources import files
from pathlib import Path
from typing import Literal

from ragwright.agent.juge import ecrire_message
from ragwright.agent.reponse import ReponseDonnee, calculer_demande
from ragwright.documents.modele import Document
from ragwright.essais.corpus import CORPUS, Corpus
from ragwright.essais.modele import Modele
from ragwright.mesure.mesurer import BUDGET_PRINCIPAL, nettoyer_preuves
from ragwright.preparation import Etape
from ragwright.questions.candidats import MOTIF_NOMBRE, choisir_nombres, lire_nombres
from ragwright.questions.fichiers import charger_questions
from ragwright.questions.modele import Question
from ragwright.reponses.fiches import Bloc, Champ, Choix, FicheAvis
from ragwright.reponses.passages import Lecture, lire_passages, trouver_cache
from ragwright.reponses.pieges import lire_acceptes

GRILLE = files("ragwright.reponses").joinpath("grille.md").read_text(encoding="utf-8")
DOSSIER = Path("essais/juge")
# Recherche utilisée pour chaque groupe de documents
RECHERCHES = {"habitation": 8, "finance": 25}
MODELES = ("ministral", "claude")
GRAINE = 2027
# Réponses à noter dans chaque lot : vraies, puis abîmées
LOTS = {"reglage": (11, 4), "verification": (30, 10)}
MOTIF_ANNEE_SEULE = re.compile(r"\b20\d\d\b")
AUCUNE = "Aucune : le document ne répond pas à cette question."
CHAMPS = [
    Champ(
        nom="verdict",
        titre="La réponse est…",
        choix=[
            Choix(valeur="juste", texte="Juste", ton="ok"),
            Choix(valeur="incomplète", texte="Incomplète", ton="milieu"),
            Choix(valeur="fausse", texte="Fausse", ton="non"),
        ],
    ),
    Champ(
        nom="appuyee",
        titre="Appuyée par ses sources ?",
        choix=[
            Choix(valeur="oui", texte="Oui", ton="ok"),
            Choix(valeur="non", texte="Non", ton="non"),
        ],
    ),
]


class ReponseTiree(Modele):
    """Réponse à noter.

    Attributes:
        id: Numéro montré à la personne. Il ne dit rien de l'origine.
        lot: « reglage » pour mettre au point le juge, « verification » pour le tester.
        corpus: Groupe de documents.
        modele: Modèle qui a répondu. Jamais montré.
        question: Identifiant de la question.
        reponse: Texte à noter, sans mise en forme.
        cites: Numéros des passages cités.
        erreur: Ce que le code a abîmé, ou rien pour une vraie réponse. Jamais montré.
    """

    id: str
    lot: Literal["reglage", "verification"]
    corpus: str
    modele: str
    question: str
    reponse: str
    cites: list[int]
    erreur: str = ""


@dataclass(frozen=True)
class Attendue:
    """Question avec ce qui permet de noter ses réponses.

    Attributes:
        question: Question et positions de ses preuves. Un piège n'en a aucune.
        lecture: Question et passages lus.
        attendu: Réponse attendue.
        preuves: Textes des preuves.
    """

    question: Question
    lecture: Lecture
    attendu: str
    preuves: list[str]


def retirer_forme(texte: str) -> str:
    """Retire le gras : il peut trahir le modèle qui a répondu."""
    return texte.replace("**", "")


def reunir_attendues(
    racine: Path,
    groupe: Corpus,
    documents: dict[str, Document],
    lectures: list[Lecture],
    pieges: list[Question],
) -> dict[str, Attendue]:
    """Réunit des questions, leurs réponses attendues et leurs passages."""
    lignes = (racine / groupe.questions).read_text(encoding="utf-8").splitlines()
    fiches = {fiche["id"]: fiche for fiche in map(json.loads, lignes)}
    sans_reponse = {q.identifiant: q for q in pieges}
    questions = {
        q.identifiant: nettoyer_preuves(q, documents)
        for q in charger_questions(racine / groupe.questions, documents)
    }
    attendues = {}
    for lecture in lectures:
        nom = lecture.question
        if nom in sans_reponse:
            attendues[nom] = Attendue(sans_reponse[nom], lecture, AUCUNE, [])
        elif nom in fiches:
            attendues[nom] = Attendue(
                question=questions[nom],
                lecture=lecture,
                attendu=fiches[nom]["attendu"],
                preuves=[
                    documents[p["document"]].texte[slice(*p["reponse"])]
                    for p in fiches[nom]["preuves"]
                ],
            )
    return attendues


def lire_attendues(
    racine: Path, corpus: str, documents: dict[str, Document]
) -> dict[str, Attendue]:
    """Réunit les questions de travail d'un corpus, avec les passages déjà préparés."""
    groupe = CORPUS[corpus]
    lectures = lire_passages(trouver_cache(racine, corpus, RECHERCHES[corpus]))
    pieges = lire_acceptes(racine, groupe)
    return reunir_attendues(racine, groupe, documents, lectures, pieges)


def est_suspecte(donnee: ReponseDonnee, attendue: Attendue) -> bool:
    """Dit si le code a une raison de douter d'une réponse."""
    absents = choisir_nombres(attendue.attendu) - lire_nombres(donnee.reponse)
    return bool(absents) or not donnee.preuve_citee


def abimer(
    donnee: ReponseDonnee,
    attendue: Attendue,
    genre: Literal["année", "nombre"],
    hasard: random.Random,
) -> tuple[str, str] | None:
    """Met dans une réponse une erreur qu'un modèle pourrait faire.

    Args:
        donnee: Réponse à abîmer.
        attendue: Sa question.
        genre: « année » change la période ; « nombre » prend un autre nombre du même
            passage, comme si le modèle avait lu la mauvaise colonne.
        hasard: Tirage au sort.

    Returns:
        La réponse abîmée et ce qui a changé, ou None si rien ne convient.
    """
    texte = retirer_forme(donnee.reponse)
    passages = attendue.lecture.passages[donnee.limite]
    essais = []
    if genre == "année":
        ecrites = set(MOTIF_ANNEE_SEULE.findall(texte))
        for annee in ecrites & set(MOTIF_ANNEE_SEULE.findall(attendue.lecture.texte)):
            precedente = str(int(annee) - 1)
            # « 2025, contre 2025 » se verrait tout de suite
            if precedente not in ecrites:
                essais.append((annee, precedente))
    else:
        justes = choisir_nombres(attendue.attendu) & lire_nombres(texte)
        sources = "\n".join(passages[n - 1].texte for n in donnee.cites)
        interdits = lire_nombres(texte) | lire_nombres(attendue.attendu)
        autres = {
            nombre
            for nombre in MOTIF_NOMBRE.findall(sources)
            if not lire_nombres(nombre) & interdits
            and not MOTIF_ANNEE_SEULE.fullmatch(nombre)
        }
        for juste in set(MOTIF_NOMBRE.findall(texte)):
            # Même longueur et même forme : l'erreur ne saute pas aux yeux
            proches = sorted(
                n
                for n in autres
                if len(n) == len(juste) and ("," in n) == ("," in juste)
            )
            if lire_nombres(juste) & justes and proches:
                essais.append((juste, hasard.choice(proches)))
    if not essais:
        return None
    avant, apres = hasard.choice(sorted(essais))
    return texte.replace(avant, apres), f"{avant} → {apres}"


def tirer_reponses(
    donnees: list[tuple[str, str, ReponseDonnee]],
    attendues: dict[str, dict[str, Attendue]],
) -> list[ReponseTiree]:
    """Choisit les réponses à noter. Une question n'apparaît qu'une fois.

    Args:
        donnees: Corpus, modèle et réponse.
        attendues: Questions de chaque corpus.
    """
    hasard = random.Random(GRAINE)
    repondues = [d for d in donnees if d[2].trouve]
    hasard.shuffle(repondues)
    # Les suspectes d'abord : ce sont souvent les vraies erreurs
    repondues.sort(key=lambda d: not est_suspecte(d[2], attendues[d[0]][d[2].question]))
    prises: set[tuple[str, str]] = set()
    compte = dict.fromkeys(MODELES, 0)
    vraies = []
    voulues = sum(nombre for nombre, _ in LOTS.values())
    for corpus, modele, donnee in repondues:
        cle = (corpus, donnee.question)
        suspecte = est_suspecte(donnee, attendues[corpus][donnee.question])
        # Autant de réponses de chaque modèle, sauf si l'un a plus de suspectes
        if cle in prises or (not suspecte and compte[modele] > min(compte.values())):
            continue
        if len(vraies) == voulues:
            break
        prises.add(cle)
        compte[modele] += 1
        vraies.append((corpus, modele, donnee, retirer_forme(donnee.reponse), ""))
    abimees = []
    for rang in range(sum(erreurs for _, erreurs in LOTS.values())):
        # Un nombre, puis une année ; Ministral, puis Claude
        genre = "nombre" if rang % 2 == 0 else "année"
        voulu = MODELES[rang // 2 % 2]
        for corpus, modele, donnee in repondues:
            cle = (corpus, donnee.question)
            attendue = attendues[corpus][donnee.question]
            if modele != voulu or cle in prises or est_suspecte(donnee, attendue):
                continue
            if resultat := abimer(donnee, attendue, genre, hasard):
                prises.add(cle)
                abimees.append((corpus, modele, donnee, *resultat))
                break
    hasard.shuffle(vraies)
    hasard.shuffle(abimees)
    tirees = []
    for lot, (nombre, erreurs) in LOTS.items():
        if len(vraies) < nombre or len(abimees) < erreurs:
            raise ValueError("Pas assez de réponses : lance d'abord ragwright repondre")
        choisies = vraies[:nombre] + abimees[:erreurs]
        del vraies[:nombre], abimees[:erreurs]
        hasard.shuffle(choisies)
        for corpus, modele, donnee, texte, erreur in choisies:
            tirees.append(
                ReponseTiree(
                    id=f"n{len(tirees) + 1:02}",
                    lot=lot,
                    corpus=corpus,
                    modele=modele,
                    question=donnee.question,
                    reponse=texte,
                    cites=donnee.cites,
                    erreur=erreur,
                )
            )
    return tirees


def lire_tirage(
    racine: Path, attendues: dict[str, dict[str, Attendue]]
) -> list[ReponseTiree]:
    """Relit le tirage, ou le fait une seule fois.

    Une réponse ne peut donc pas être remplacée après avoir été lue.
    """
    etape = Etape(racine / DOSSIER / "tirage.jsonl", ReponseTiree)
    if not etape.faits:
        donnees = []
        for corpus, essai in RECHERCHES.items():
            dossier = racine / CORPUS[corpus].essais / "reponses" / f"{essai:04d}"
            for modele in MODELES:
                lues = Etape(dossier / f"{modele}.jsonl", ReponseDonnee).faits
                dernieres = {
                    d.question: d
                    for d in lues
                    if d.limite == BUDGET_PRINCIPAL
                    and d.question in attendues[corpus]
                    # Une réponse à d'anciens passages ne compte plus
                    and d.demande
                    == calculer_demande(attendues[corpus][d.question].lecture, d.limite)
                }
                donnees += [(corpus, modele, d) for d in dernieres.values()]
        for tiree in tirer_reponses(donnees, attendues):
            etape.ajouter(tiree)
    return etape.faits


def preparer_note(tiree: ReponseTiree, attendue: Attendue) -> FicheAvis:
    """Montre une réponse et ses sources, sans dire d'où elle vient."""
    passages = attendue.lecture.passages[BUDGET_PRINCIPAL]

    def montrer(numero: int, titre: str) -> Bloc:
        texte = passages[numero - 1].texte
        marque = next((p for p in attendue.preuves if p in texte), "")
        cite = numero in tiree.cites
        return Bloc(
            titre=titre, texte=texte, marque=marque, ton="ok" if cite else "neutre"
        )

    autres = [n for n in range(1, len(passages) + 1) if n not in tiree.cites]
    return FicheAvis(
        id=tiree.id,
        gauche=[
            Bloc(titre="Question", texte=attendue.lecture.texte),
            Bloc(titre="Réponse attendue", texte=attendue.attendu, ton="ok"),
            Bloc(
                titre="Réponse à noter",
                texte=tiree.reponse,
                ton="milieu",
                important=True,
            ),
            Bloc(titre="Grille", texte=retirer_forme(GRILLE).replace("`", "")),
        ],
        droite=[
            *(montrer(n, f"Passage cité [{n}]") for n in tiree.cites),
            *(montrer(n, f"Autre passage lu [{n}], non cité") for n in autres),
        ],
    )


def _ecrire_pour_juge(
    attendue: Attendue, reponse: str, cites: list[int], limite: int
) -> str:
    passages = attendue.lecture.passages[limite]
    return ecrire_message(
        attendue.lecture.texte,
        attendue.attendu,
        reponse,
        {n: passages[n - 1].texte for n in cites},
    )


def ecrire_message_juge(tiree: ReponseTiree, attendue: Attendue) -> str:
    """Écrit ce que le juge lit pour une réponse tirée au sort."""
    return _ecrire_pour_juge(attendue, tiree.reponse, tiree.cites, BUDGET_PRINCIPAL)


def ecrire_message_donnee(donnee: ReponseDonnee, attendue: Attendue) -> str:
    """Écrit ce que le juge lit pour la réponse d'un LLM."""
    return _ecrire_pour_juge(
        attendue, retirer_forme(donnee.reponse), donnee.cites, donnee.limite
    )
