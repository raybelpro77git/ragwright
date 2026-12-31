"""Commandes d'un projet : du PDF aux questions validées."""

import argparse
import hashlib
import json
import shutil
from collections import Counter
from pathlib import Path

from ragwright.agent.llm import creer_llm, lire_cles, traiter_ensemble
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
from ragwright.essais.atelier import Atelier
from ragwright.essais.corpus import (
    CORPUS,
    DOSSIER_EXTRAITS,
    DOSSIER_PDF,
    SOURCES,
    lire_extraits,
)
from ragwright.essais.modele import Modele
from ragwright.essais.projets import Projet, creer_projet, lire_projet
from ragwright.mesure.embeddings import creer_tokeniseur, creer_vectoriseur
from ragwright.questions.avis import (
    appliquer_avis,
    compter_secondes,
    corriger,
    creer_serveur,
    est_intacte,
    lire_avis,
    lire_corrections,
    ouvrir_site,
)
from ragwright.questions.candidats import chercher_candidats
from ragwright.questions.modele import Preuve, Question, Zone
from ragwright.questions.tirer import LOTS
from ragwright.questions.validation import dessiner, trouver_suites

FICHIERS = {"travail": "questions.jsonl", "cache": "cachees.jsonl"}


def commande_creer_projet(arguments: argparse.Namespace) -> None:
    """Crée un projet, puis lit ses PDF avec Docling."""
    sources = []
    DOSSIER_PDF.mkdir(parents=True, exist_ok=True)
    for pdf, titre in zip(arguments.pdf, arguments.titre, strict=True):
        if not pdf.exists():
            raise FileNotFoundError(f"PDF introuvable : {pdf}")
        copie = DOSSIER_PDF / pdf.name
        if not copie.exists():
            shutil.copyfile(pdf, copie)
        empreinte = hashlib.sha256(pdf.read_bytes()).hexdigest()
        sources.append(Source(pdf.stem, titre, arguments.url or "", empreinte, LOTS[0]))
        verifier_pdf(copie, sources[-1])
    projet = Projet(
        nom=arguments.nom,
        langue=arguments.langue,
        tableaux=arguments.tableaux,
        textes=arguments.textes,
    )
    creer_projet(Path.cwd(), projet, sources)
    lire_documents_du_projet(projet.nom)


def lire_documents_du_projet(nom: str) -> None:
    """Lit les PDF d'un projet et montre ce qui a été compris."""
    from ragwright.documents.lecteur_docling import lire_avec_docling

    for source in lire_sources(SOURCES[nom], LOTS[0]):
        chemin = DOSSIER_PDF / f"{source.identifiant}.pdf"
        print(f"Lecture de {chemin.name} avec Docling...", flush=True)
        document = lire_avec_docling(chemin, source.identifiant, source.nom)
        sortes = Counter(bloc.sorte for bloc in document.blocs)
        perdus = sum(len(perte.mots) for perte in chercher_pertes(chemin, document))
        print(
            f"  {document.blocs[-1].page_fin} pages, {sortes[SorteBloc.TITRE]} titres, "
            f"{sortes[SorteBloc.TABLEAU]} tableaux, {perdus} mots introuvables"
        )
        enregistrer_document(document, DOSSIER_EXTRAITS / f"{source.identifiant}.json")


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


def commande_proposer(arguments: argparse.Namespace) -> None:
    """Fait écrire les questions d'un projet, puis cherche leurs autres preuves."""
    projet = lire_projet(Path.cwd(), arguments.projet)
    lire_cles(Path.cwd() / ".env")
    llm = creer_llm(arguments.api)
    documents = {d.identifiant: d for d in lire_extraits(Path.cwd(), projet.nom)}
    dossier = projet.dossier / "creation"
    ecriture = Etape(dossier / "1-questions.jsonl", Brouillon)
    recherche = Etape(dossier / "2-preuves.jsonl", Recherche)
    relecture = Etape(dossier / "3-relecture.jsonl", Relecture)
    avis = lire_avis(projet.dossier / "avis.jsonl")
    corrections = lire_corrections(projet.dossier / "corrections.jsonl")
    refusees = {a.id for a in avis.values() if a.avis == "refusée"} | {
        c.id for c in corrections.values() if c.refusee
    }

    endroits = tirer_endroits(documents, projet)
    voulu = len(LOTS) * (projet.tableaux + projet.textes)
    while manquants := choisir_manquants(projet, endroits, ecriture.faits, refusees):
        print(f"\nÉcriture : {len(manquants)} endroits à lire", flush=True)
        for brouillon in traiter_ensemble(
            lambda e: ecrire_question(llm, documents[e.document], e), manquants
        ):
            ecriture.ajouter(brouillon)
            texte = brouillon.question or f"(aucune) {brouillon.raison}"
            print(f"  {brouillon.endroit.id} : {texte}", flush=True)

    bonnes = [b for b in ecriture.faits if b.question and b.endroit.id not in refusees]
    if len(bonnes) < voulu:
        print(f"\nPlus assez d'endroits : {len(bonnes)} questions au lieu de {voulu}")
    attendus = {b.endroit.id: b.attendu for b in bonnes}
    questions = [convertir(brouillon) for brouillon in bonnes]
    fouillees = {r.question for r in recherche.faits}
    relues = {r.question for r in relecture.faits}
    reste = [q for q in questions if q.identifiant not in fouillees & relues]
    if reste:
        print(f"\nRecherche des passages pour {len(reste)} questions...", flush=True)
        candidats = chercher_candidats(
            _ouvrir_sans_questions(projet, documents),
            [(q, attendus[q.identifiant]) for q in reste],
        )
        par_question = {q.identifiant: c for q, c in zip(reste, candidats, strict=True)}
        travail = [
            (q, attendus[q.identifiant], par_question[q.identifiant])
            for q in reste
            if q.identifiant not in fouillees
        ]
        print("Recherche des autres preuves", flush=True)
        for resultat in chercher_tout(llm, travail, documents):
            recherche.ajouter(resultat)
            print(
                f"  {resultat.question} : {len(resultat.proposees)} de plus", flush=True
            )
        print("Relecture sans la réponse", flush=True)
        a_relire = [q for q in reste if q.identifiant not in relues]
        for resultat in traiter_ensemble(
            lambda q: relire_question(llm, q, par_question[q.identifiant], documents),
            a_relire,
        ):
            relecture.ajouter(resultat)
            print(f"  {resultat.question} : {resultat.reponse[:80]}", flush=True)

    douteuses = assembler(projet, bonnes, recherche.faits, relecture.faits, documents)
    appels = [
        a for e in (ecriture, recherche, relecture) for r in e.faits for a in r.appels
    ]
    cout = sum(appel.cout_api or 0 for appel in appels)
    print(
        f"\n{len(bonnes)} questions prêtes, dont {douteuses} avec un doute à vérifier"
        f"\n{len(appels)} appels, {cout:.2f} $ avec l'API"
        f"\nPour les valider : uv run ragwright valider --projet {projet.nom}"
    )


def _ouvrir_sans_questions(projet: Projet, documents: dict[str, Document]) -> Atelier:
    """Prépare la recherche avant que les questions du projet existent."""
    return Atelier(
        racine=Path.cwd(),
        corpus=CORPUS[projet.nom],
        documents=documents,
        questions=[],
        empreinte_questions="",
        tokeniseur=creer_tokeniseur(),
        vectoriseur=creer_vectoriseur(),
    )


def assembler(
    projet: Projet,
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
    _ecrire_lignes(projet.dossier / "creation/a-valider.jsonl", fiches)
    return sum(bool(fiche["doutes"]) for fiche in fiches)


def _ecrire_lignes(chemin: Path, fiches: list[dict]) -> None:
    """Écrit une fiche par ligne."""
    texte = "".join(json.dumps(fiche, ensure_ascii=False) + "\n" for fiche in fiches)
    chemin.write_text(texte, encoding="utf-8", newline="\n")


def commande_valider(arguments: argparse.Namespace) -> None:
    """Ouvre le site où une personne valide les questions d'un projet."""
    projet = lire_projet(Path.cwd(), arguments.projet)
    chemin = projet.dossier / "creation/a-valider.jsonl"
    if not chemin.exists():
        raise ValueError(f"Lance d'abord : ragwright proposer --projet {projet.nom}")
    lignes = chemin.read_text(encoding="utf-8").splitlines()
    fiches = {fiche["id"]: fiche for fiche in map(json.loads, lignes)}
    documents = {d.identifiant: d for d in lire_extraits(Path.cwd(), projet.nom)}

    def detailler(identifiant: str) -> dict:
        fiche = fiches[identifiant]
        preuves = []
        for preuve in fiche["preuves"]:
            document = documents[preuve["document"]]
            zones = tuple(Zone(*zone) for zone in preuve["contextes"])
            place = Preuve(document.identifiant, Zone(*preuve["reponse"]), zones)
            preuves.append(
                {
                    "document": document.nom,
                    "reponse": lire_zone(document, place.reponse),
                    "contextes": [lire_zone(document, zone) for zone in zones],
                    "suites": trouver_suites(document.texte, place),
                    "pourquoi": preuve["pourquoi"],
                    "images": dessiner(
                        DOSSIER_PDF / f"{document.identifiant}.pdf", document, place
                    ),
                }
            )
        return {
            "id": identifiant,
            "question": fiche["question"],
            "attendu": fiche["attendu"],
            "doutes": fiche["doutes"],
            "preuves": preuves,
        }

    chemin_avis = projet.dossier / "avis.jsonl"
    serveur = creer_serveur(
        [{"id": nom} for nom in fiches], detailler, chemin_avis, arguments.port
    )
    ouvrir_site(serveur)
    resumer_avis(projet, fiches, chemin_avis)


def resumer_avis(projet: Projet, fiches: dict[str, dict], chemin: Path) -> None:
    """Enregistre les questions acceptées et montre le bilan."""
    avis = {nom: a for nom, a in lire_avis(chemin).items() if nom in fiches}
    corrections = lire_corrections(projet.dossier / "corrections.jsonl")
    corrigees = {
        nom: corriger(fiches[nom], a, corrections.get(nom)) for nom, a in avis.items()
    }
    acceptees = {n: c for n, c in corrigees.items() if c[1].avis == "acceptée"}
    for lot, nom_fichier in FICHIERS.items():
        _ecrire_lignes(
            projet.dossier / nom_fichier,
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
    compte = Counter(a.avis for a in avis.values())
    intactes = sum(est_intacte(fiches[nom], a) for nom, a in avis.items())
    lots = Counter(fiches[nom]["lot"] for nom in acceptees)
    a_revoir = [n for n, c in corrigees.items() if c[1].avis == "à corriger"]
    print(
        f"\nJugées : {len(avis)} sur {len(fiches)}"
        f"\nAcceptées : {compte['acceptée']}, dont {intactes} sans correction"
        f"\nÀ revoir : {compte['à corriger']} ; refusées : {compte['refusée']}"
        f"\nCorrigées ensuite : {len(corrections.keys() & avis.keys())} ; "
        f"encore à revoir : {len(a_revoir)}"
        f"\nPrêtes : {lots['travail']} de travail et {lots['cache']} cachées"
        f"\nTemps passé : {compter_secondes(chemin) / 60:.0f} min"
    )
    if len(avis) < len(fiches):
        print("Relance la même commande pour continuer.")
    elif compte["refusée"]:
        print(
            "Pour remplacer les questions refusées : "
            f"uv run ragwright proposer --projet {projet.nom}"
        )


def ajouter_commandes(commandes: argparse._SubParsersAction) -> None:
    """Ajoute les commandes des projets à la ligne de commande."""
    creer = commandes.add_parser(
        "creer-projet", help="préparer un projet à partir de PDF"
    )
    creer.add_argument("nom", help="nom court, en minuscules")
    creer.add_argument("--pdf", type=Path, nargs="+", required=True)
    creer.add_argument(
        "--titre", nargs="+", required=True, help="nom lisible de chaque PDF"
    )
    creer.add_argument("--url", help="adresse où le PDF a été téléchargé")
    creer.add_argument("--langue", choices=["french", "english"], default="french")
    creer.add_argument(
        "--tableaux", type=int, default=15, help="questions sur des tableaux, par lot"
    )
    creer.add_argument(
        "--textes", type=int, default=15, help="questions sur du texte, par lot"
    )
    creer.set_defaults(fonction=commande_creer_projet)

    proposer = commandes.add_parser(
        "proposer", help="faire écrire les questions d'un projet"
    )
    proposer.add_argument("--projet", required=True)
    proposer.add_argument(
        "--api", action="store_true", help="payer avec la clé d'API du fichier .env"
    )
    proposer.set_defaults(fonction=commande_proposer)

    valider = commandes.add_parser(
        "valider", help="valider les questions d'un projet dans le navigateur"
    )
    valider.add_argument("--projet", required=True)
    valider.add_argument("--port", type=int, default=8765)
    valider.set_defaults(fonction=commande_valider)
