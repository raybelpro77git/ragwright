"""Prépare un projet, du PDF aux questions acceptées.

Le terminal et l'interface appellent ces mêmes fonctions. Chaque étape est enregistrée
dès qu'elle est finie : un travail arrêté reprend au même endroit.
"""

import hashlib
import json
import re
import shutil
import unicodedata
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from ragwright.agent.llm import Llm, traiter_ensemble
from ragwright.agent.preuves import Recherche, chercher_tout
from ragwright.agent.questions import (
    Brouillon,
    Relecture,
    ecrire_question,
    lister_doutes,
    relire_question,
    tirer_endroits,
)
from ragwright.decoupage.modele import lire_zone
from ragwright.documents.fichiers import (
    Source,
    enregistrer_document,
    lire_sources,
    verifier_pdf,
)
from ragwright.documents.modele import Document, SorteBloc
from ragwright.documents.pertes import chercher_pertes
from ragwright.essais.atelier import Atelier, Suivi, ne_pas_suivre
from ragwright.essais.corpus import (
    CORPUS,
    DOSSIER_EXTRAITS,
    DOSSIER_PDF,
    SOURCES,
    lire_extraits,
)
from ragwright.essais.modele import Modele
from ragwright.essais.projets import Projet, creer_projet
from ragwright.mesure.embeddings import Vectoriseur
from ragwright.questions.avis import (
    appliquer_avis,
    corriger,
    lire_avis,
    lire_corrections,
)
from ragwright.questions.candidats import chercher_candidats
from ragwright.questions.modele import Preuve, Question, Zone
from ragwright.questions.tirer import LOTS
from ragwright.questions.validation import dessiner, trouver_suites

A_VALIDER = "creation/a-valider.jsonl"
LECTURE = "creation/lecture.json"
FICHIERS = {"travail": "questions.jsonl", "cache": "cachees.jsonl"}


class DocumentLu(Modele):
    """Ce que la lecture d'un PDF a compris.

    Attributes:
        nom: Nom lisible du document.
        pages: Nombre de pages.
        titres: Nombre de titres.
        tableaux: Nombre de tableaux.
        perdus: Mots du PDF absents du texte lu.
        places: Endroits où une question est possible, par type.
    """

    nom: str
    pages: int
    titres: int
    tableaux: int
    perdus: int
    places: dict[str, int]


@dataclass(frozen=True)
class Proposition:
    """Bilan de l'écriture des questions."""

    pretes: int
    voulues: int
    douteuses: int
    appels: int
    cout: float


def choisir_nom(titre: str) -> str:
    """Donne un nom de dossier : « Assurance auto » devient « assurance-auto ».

    Raises:
        ValueError: Si le titre n'a aucune lettre ni aucun chiffre.
    """
    simple = unicodedata.normalize("NFKD", titre).encode("ascii", "ignore").decode()
    nom = "-".join(re.findall("[a-z0-9]+", simple.lower()))[:40].strip("-")
    if not nom:
        raise ValueError("Donne un nom avec au moins une lettre")
    return nom


def preparer_projet(
    racine: Path, projet: Projet, pdfs: list[tuple[Path, str, str]], url: str = ""
) -> None:
    """Copie les PDF et crée le projet, sans encore les lire.

    Args:
        racine: Dossier de ragwright.
        projet: Réglages du projet.
        pdfs: Pour chaque PDF : fichier, identifiant et nom lisible.
        url: Adresse où ils ont été téléchargés.

    Raises:
        FileNotFoundError: Si un PDF n'existe pas.
        ValueError: Si le nom est pris, ou si un autre PDF porte déjà ce nom.
    """
    dossier = racine / DOSSIER_PDF
    dossier.mkdir(parents=True, exist_ok=True)
    sources = []
    for pdf, identifiant, titre in pdfs:
        if not pdf.exists():
            raise FileNotFoundError(f"PDF introuvable : {pdf}")
        copie = dossier / f"{identifiant}.pdf"
        if not copie.exists():
            shutil.copyfile(pdf, copie)
        empreinte = hashlib.sha256(pdf.read_bytes()).hexdigest()
        sources.append(Source(identifiant, titre, url, empreinte, LOTS[0]))
        verifier_pdf(copie, sources[-1])
    creer_projet(racine, projet, sources)


def lire_documents(
    racine: Path,
    projet: Projet,
    lire_pdf: Callable[[Path, str, str], Document],
    suivre: Suivi = ne_pas_suivre,
) -> list[DocumentLu]:
    """Lit les PDF d'un projet et compte ce qui a été compris."""
    documents = {}
    for source in lire_sources(racine / SOURCES[projet.nom], LOTS[0]):
        suivre("lecture", 0, 0)
        chemin = racine / DOSSIER_PDF / f"{source.identifiant}.pdf"
        document = lire_pdf(chemin, source.identifiant, source.nom)
        suivre("controle", 0, 0)
        documents[source.identifiant] = document
        enregistrer_document(
            document, racine / DOSSIER_EXTRAITS / f"{source.identifiant}.json"
        )
    endroits = tirer_endroits(documents, projet)
    lus = []
    for nom, document in documents.items():
        sortes = Counter(bloc.sorte for bloc in document.blocs)
        pertes = chercher_pertes(racine / DOSSIER_PDF / f"{nom}.pdf", document)
        lus.append(
            DocumentLu(
                nom=document.nom,
                pages=max(b.page_fin or b.page or 1 for b in document.blocs),
                titres=sortes[SorteBloc.TITRE],
                tableaux=sortes[SorteBloc.TABLEAU],
                perdus=sum(len(perte.mots) for perte in pertes),
                places=dict(Counter(e.type for e in endroits if e.document == nom)),
            )
        )
    suivre("controle", 0, 0)
    chemin = racine / projet.dossier / LECTURE
    chemin.parent.mkdir(parents=True, exist_ok=True)
    texte = json.dumps([lu.model_dump() for lu in lus], ensure_ascii=False, indent=2)
    chemin.write_text(texte + "\n", encoding="utf-8", newline="\n")
    return lus


class Etape[T: Modele]:
    """Résultats d'une étape, écrits dès qu'ils arrivent pour pouvoir reprendre."""

    def __init__(self, chemin: Path, modele: type[T]) -> None:
        """Relit les résultats déjà enregistrés."""
        self.chemin = chemin
        lignes = (
            chemin.read_text(encoding="utf-8").splitlines() if chemin.exists() else []
        )
        self.faits = [modele.model_validate_json(ligne) for ligne in lignes]

    def ajouter(self, resultat: T) -> None:
        """Enregistre un résultat."""
        self.chemin.parent.mkdir(parents=True, exist_ok=True)
        with self.chemin.open("a", encoding="utf-8", newline="\n") as fichier:
            fichier.write(resultat.model_dump_json() + "\n")
        self.faits.append(resultat)


def convertir(brouillon: Brouillon) -> Question:
    """Donne la question d'un brouillon, avec sa seule première preuve."""
    endroit = brouillon.endroit
    return Question(
        identifiant=endroit.id,
        type=endroit.type,
        difficulte=endroit.formulation,
        texte=brouillon.question,
        preuves=(
            Preuve(
                endroit.document,
                Zone(*brouillon.reponse),
                tuple(Zone(*zone) for zone in brouillon.contextes),
            ),
        ),
    )


def choisir_manquants(
    projet: Projet, endroits: list, ecrits: list[Brouillon], refusees: set[str]
) -> list:
    """Donne les endroits suivants, pour avoir le bon nombre de questions partout."""
    essayes = {brouillon.endroit.id for brouillon in ecrits}
    bonnes = Counter(
        (b.endroit.lot, b.endroit.type)
        for b in ecrits
        if b.question and b.endroit.id not in refusees
    )
    suivants = []
    for lot in LOTS:
        for sorte, voulu in (("tableau", projet.tableaux), ("texte", projet.textes)):
            libres = [
                e
                for e in endroits
                if (e.lot, e.type) == (lot, sorte) and e.id not in essayes
            ]
            suivants += libres[: max(0, voulu - bonnes[lot, sorte])]
    return suivants


def ouvrir_sans_questions(
    racine: Path,
    projet: Projet,
    documents: dict[str, Document],
    tokeniseur: Callable[[str], list[int]],
    vectoriseur: Vectoriseur,
) -> Atelier:
    """Prépare la recherche avant que les questions du projet existent."""
    return Atelier(
        racine=racine,
        corpus=CORPUS[projet.nom],
        documents=documents,
        questions=[],
        empreinte_questions="",
        tokeniseur=tokeniseur,
        vectoriseur=vectoriseur,
    )


def _lire_refusees(dossier: Path) -> set[str]:
    """Donne les questions refusées par la personne, à remplacer."""
    avis = lire_avis(dossier / "avis.jsonl")
    corrections = lire_corrections(dossier / "corrections.jsonl")
    return {a.id for a in avis.values() if a.avis == "refusée"} | {
        c.id for c in corrections.values() if c.refusee
    }


def proposer_questions(
    racine: Path,
    projet: Projet,
    llm: Llm,
    outils: tuple[Callable[[str], list[int]], Vectoriseur],
    suivre: Suivi = ne_pas_suivre,
    dire: Callable[[str], None] = lambda _: None,
) -> Proposition:
    """Fait écrire les questions d'un projet, puis cherche leurs autres preuves.

    Args:
        racine: Dossier de ragwright.
        projet: Projet dont les PDF sont lus.
        llm: Modèle qui écrit et relit les questions.
        outils: Tokeniseur et modèle d'embeddings.
        suivre: Prévenu après chaque réponse. Il peut lever une erreur pour arrêter.
        dire: Reçoit une phrase pour chaque résultat.
    """
    documents = {d.identifiant: d for d in lire_extraits(racine, projet.nom)}
    dossier = racine / projet.dossier
    ecriture = Etape(dossier / "creation/1-questions.jsonl", Brouillon)
    recherche = Etape(dossier / "creation/2-preuves.jsonl", Recherche)
    relecture = Etape(dossier / "creation/3-relecture.jsonl", Relecture)
    refusees = _lire_refusees(dossier)

    def garder_bonnes() -> list[Brouillon]:
        return [
            b for b in ecriture.faits if b.question and b.endroit.id not in refusees
        ]

    endroits = tirer_endroits(documents, projet)
    voulues = len(LOTS) * (projet.tableaux + projet.textes)
    suivre("ecriture", len(garder_bonnes()), voulues)
    while manquants := choisir_manquants(projet, endroits, ecriture.faits, refusees):
        dire(f"\nÉcriture : {len(manquants)} endroits à lire")
        for brouillon in traiter_ensemble(
            lambda e: ecrire_question(llm, documents[e.document], e), manquants
        ):
            ecriture.ajouter(brouillon)
            texte = brouillon.question or f"(aucune) {brouillon.raison}"
            dire(f"  {brouillon.endroit.id} : {texte}")
            suivre("ecriture", len(garder_bonnes()), voulues)

    bonnes = garder_bonnes()
    attendus = {b.endroit.id: b.attendu for b in bonnes}
    questions = [convertir(brouillon) for brouillon in bonnes]
    fouillees = {r.question for r in recherche.faits}
    relues = {r.question for r in relecture.faits}
    reste = [q for q in questions if q.identifiant not in fouillees & relues]
    if reste:
        dire(f"\nRecherche des passages pour {len(reste)} questions...")
        suivre("passages", 0, 0)
        candidats = chercher_candidats(
            ouvrir_sans_questions(racine, projet, documents, *outils),
            [(q, attendus[q.identifiant]) for q in reste],
        )
        par_question = {q.identifiant: c for q, c in zip(reste, candidats, strict=True)}
        travail = [
            (q, attendus[q.identifiant], par_question[q.identifiant])
            for q in reste
            if q.identifiant not in fouillees
        ]
        dire("Recherche des autres preuves")
        total = len(questions)
        suivre("preuves", total - len(travail), total)
        for resultat in chercher_tout(llm, travail, documents):
            recherche.ajouter(resultat)
            dire(f"  {resultat.question} : {len(resultat.proposees)} de plus")
            fouillees.add(resultat.question)
            suivre("preuves", sum(q.identifiant in fouillees for q in questions), total)
        dire("Relecture sans la réponse")
        a_relire = [q for q in reste if q.identifiant not in relues]
        suivre("verification", total - len(a_relire), total)
        for resultat in traiter_ensemble(
            lambda q: relire_question(llm, q, par_question[q.identifiant], documents),
            a_relire,
        ):
            relecture.ajouter(resultat)
            dire(f"  {resultat.question} : {resultat.reponse[:80]}")
            relues.add(resultat.question)
            suivre(
                "verification", sum(q.identifiant in relues for q in questions), total
            )

    douteuses = assembler(dossier, bonnes, recherche.faits, relecture.faits, documents)
    appels = [
        a for e in (ecriture, recherche, relecture) for r in e.faits for a in r.appels
    ]
    return Proposition(
        pretes=len(bonnes),
        voulues=voulues,
        douteuses=douteuses,
        appels=len(appels),
        cout=sum(appel.cout_api or 0 for appel in appels),
    )


def assembler(
    dossier: Path,
    brouillons: list[Brouillon],
    recherches: list[Recherche],
    relectures: list[Relecture],
    documents: dict[str, Document],
) -> int:
    """Écrit les fiches à valider, avec toutes leurs preuves et leurs doutes.

    Returns:
        Le nombre de questions qui ont au moins un doute.
    """
    trouvees = {r.question: r for r in recherches}
    relues = {r.question: r for r in relectures}
    fiches = []
    for brouillon in sorted(brouillons, key=lambda b: b.endroit.id):
        endroit = brouillon.endroit
        recherche = trouvees[endroit.id]
        premiere = {
            "document": endroit.document,
            "reponse": brouillon.reponse,
            "contextes": brouillon.contextes,
            "pourquoi": brouillon.raison,
        }
        autres = [
            p.model_dump(mode="json")
            for p in recherche.proposees
            # La preuve de départ est parfois proposée de nouveau
            if p.document != endroit.document
            or p.reponse[1] <= brouillon.reponse[0]
            or brouillon.reponse[1] <= p.reponse[0]
        ]
        fiches.append(
            {
                "id": endroit.id,
                "lot": endroit.lot,
                "type": endroit.type,
                "difficulte": endroit.formulation,
                "question": brouillon.question,
                "attendu": brouillon.attendu,
                "preuves": [
                    preuve | {"empreinte": documents[preuve["document"]].empreinte}
                    for preuve in (premiere, *autres)
                ],
                "doutes": lister_doutes(
                    convertir(brouillon), recherche, relues[endroit.id]
                ),
            }
        )
    ecrire_lignes(dossier / A_VALIDER, fiches)
    return sum(bool(fiche["doutes"]) for fiche in fiches)


def ecrire_lignes(chemin: Path, fiches: list[dict]) -> None:
    """Écrit une fiche par ligne."""
    texte = "".join(json.dumps(fiche, ensure_ascii=False) + "\n" for fiche in fiches)
    chemin.write_text(texte, encoding="utf-8", newline="\n")


def lire_a_valider(chemin: Path) -> dict[str, dict]:
    """Donne les fiches à valider, rangées par identifiant."""
    lignes = chemin.read_text(encoding="utf-8").splitlines()
    return {fiche["id"]: fiche for fiche in map(json.loads, lignes)}


def detailler(racine: Path, fiche: dict, documents: dict[str, Document]) -> dict:
    """Prépare une question pour la page de validation, avec les pages du PDF."""
    preuves = []
    for preuve in fiche["preuves"]:
        document = documents[preuve["document"]]
        zones = tuple(Zone(*zone) for zone in preuve["contextes"])
        place = Preuve(document.identifiant, Zone(*preuve["reponse"]), zones)
        pdf = racine / DOSSIER_PDF / f"{document.identifiant}.pdf"
        preuves.append(
            {
                "document": document.nom,
                "reponse": lire_zone(document, place.reponse),
                "contextes": [lire_zone(document, zone) for zone in zones],
                "suites": trouver_suites(document.texte, place),
                "pourquoi": preuve["pourquoi"],
                "images": dessiner(pdf, document, place),
            }
        )
    return {
        "id": fiche["id"],
        "question": fiche["question"],
        "attendu": fiche["attendu"],
        "doutes": fiche["doutes"],
        "preuves": preuves,
    }


def enregistrer_acceptees(dossier: Path, fiches: dict[str, dict]) -> dict[str, int]:
    """Écrit les questions acceptées, séparées en questions de travail et cachées.

    Returns:
        Le nombre de questions prêtes dans chaque lot.
    """
    avis = {
        nom: a for nom, a in lire_avis(dossier / "avis.jsonl").items() if nom in fiches
    }
    corrections = lire_corrections(dossier / "corrections.jsonl")
    corrigees = {
        nom: corriger(fiches[nom], a, corrections.get(nom)) for nom, a in avis.items()
    }
    acceptees = {n: c for n, c in corrigees.items() if c[1].avis == "acceptée"}
    for lot, nom_fichier in FICHIERS.items():
        ecrire_lignes(
            dossier / nom_fichier,
            [
                {
                    cle: valeur
                    for cle, valeur in appliquer_avis(*acceptees[nom]).items()
                    if cle not in ("lot", "doutes")
                }
                for nom, fiche in fiches.items()
                if nom in acceptees and fiche["lot"] == lot
            ],
        )
    compte = Counter(fiches[nom]["lot"] for nom in acceptees)
    return {lot: compte[lot] for lot in FICHIERS}
