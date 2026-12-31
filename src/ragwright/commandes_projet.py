"""Commandes d'un projet : du PDF aux questions validées."""

import argparse
import hashlib
import json
import shutil
from collections import Counter
from pathlib import Path

from ragwright.agent.llm import creer_llm, lire_cles, traiter_ensemble
from ragwright.agent.preuves import Recherche, chercher_places, chercher_tout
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
from ragwright.documents.modele import Bloc, Document, SorteBloc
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
)
from ragwright.questions.candidats import (
    chercher_candidats,
    choisir_nombres,
    lire_nombres,
)
from ragwright.questions.ecrites import QuestionEcrite, creer_formulaire, lire_ecrites
from ragwright.questions.modele import Preuve, Question, Zone
from ragwright.questions.site import PORT, ouvrir_site
from ragwright.questions.tirer import LOTS
from ragwright.questions.validation import dessiner, trouver_suites

A_VALIDER = "creation/a-valider.jsonl"
FICHIERS = {"travail": "questions.jsonl", "cache": "cachees.jsonl"}
MIENNES = "miennes"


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
    dossier = projet.dossier / MIENNES if arguments.miennes else projet.dossier
    chemin = dossier / ("a-valider.jsonl" if arguments.miennes else A_VALIDER)
    if not chemin.exists():
        avant = "ajouter" if arguments.miennes else "proposer"
        raise ValueError(f"Lance d'abord : ragwright {avant} --projet {projet.nom}")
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

    chemin_avis = dossier / "avis.jsonl"
    serveur = creer_serveur(
        [{"id": nom} for nom in fiches], detailler, chemin_avis, arguments.port
    )
    ouvrir_site(serveur)
    if arguments.miennes:
        resumer_miennes(fiches, chemin_avis)
    else:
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


def resumer_miennes(fiches: dict[str, dict], chemin: Path) -> None:
    """Enregistre les questions de la personne qui ont été acceptées."""
    avis = {nom: a for nom, a in lire_avis(chemin).items() if nom in fiches}
    corrections = lire_corrections(chemin.parent / "corrections.jsonl")
    corrigees = [
        corriger(fiches[nom], a, corrections.get(nom))
        for nom, a in sorted(avis.items())
    ]
    prets = [
        {
            cle: valeur
            for cle, valeur in appliquer_avis(fiche, a).items()
            if cle not in ("lot", "doutes")
        }
        for fiche, a in corrigees
        if a.avis == "acceptée"
    ]
    _ecrire_lignes(chemin.parent / "questions.jsonl", prets)
    compte = Counter(a.avis for a in avis.values())
    print(
        f"\nJugées : {len(avis)} sur {len(fiches)}"
        f"\nAcceptées : {compte['acceptée']}"
        f"\nÀ revoir : {compte['à corriger']} ; refusées : {compte['refusée']}"
        f"\nCorrigées ensuite : {len(corrections.keys() & avis.keys())}"
        f"\nPrêtes : {len(prets)}"
        f"\nTemps passé : {compter_secondes(chemin) / 60:.0f} min"
    )


def commande_ajouter(arguments: argparse.Namespace) -> None:
    """Laisse une personne écrire ses questions, puis cherche leurs preuves."""
    projet = lire_projet(Path.cwd(), arguments.projet)
    documents = {d.identifiant: d for d in lire_extraits(Path.cwd(), projet.nom)}
    dossier = projet.dossier / MIENNES
    if not arguments.sans_page:
        choix = [
            {
                "id": d.identifiant,
                "nom": d.nom,
                "pages": max(b.page_fin or b.page or 1 for b in d.blocs),
            }
            for d in documents.values()
        ]
        ouvrir_site(
            creer_formulaire(
                choix, DOSSIER_PDF, dossier / "ecrites.jsonl", arguments.port
            )
        )
    ecrites = lire_ecrites(dossier / "ecrites.jsonl")
    if not ecrites:
        print("Aucune question écrite.")
        return
    recherche = Etape(dossier / "preuves.jsonl", Recherche)
    faites = {r.question for r in recherche.faits}
    reste = [q for q in ecrites if q.id not in faites]
    if reste:
        lire_cles(Path.cwd() / ".env")
        llm = creer_llm(arguments.api)
        print(f"\nRecherche des passages pour {len(reste)} questions...", flush=True)
        candidats = chercher_candidats(
            _ouvrir_sans_questions(projet, documents),
            [
                (Question(q.id, "texte", "personne", q.question, ()), q.attendu)
                for q in reste
            ],
            [(q.document, q.page) for q in reste],
        )
        print("Recherche des preuves avec Claude", flush=True)
        for resultat in traiter_ensemble(
            lambda t: chercher_places(llm, *t, documents),
            list(zip(reste, candidats, strict=True)),
        ):
            recherche.ajouter(resultat)
            nombre = len(resultat.proposees)
            print(f"  {resultat.question} : {nombre} endroit(s)", flush=True)
    trouvees = {r.question: r for r in recherche.faits}
    fiches = [preparer_fiche(q, trouvees[q.id], documents) for q in ecrites]
    _ecrire_lignes(dossier / "a-valider.jsonl", [f for f in fiches if f["preuves"]])
    sans = [f["id"] for f in fiches if not f["preuves"]]
    print(f"\n{len(fiches) - len(sans)} questions à valider")
    for q in ecrites:
        if q.id in sans:
            print(f"Sans preuve, à écrire autrement : {q.question}")
    print(
        f"Pour les valider : uv run ragwright valider --projet {projet.nom} --miennes"
    )


def preparer_fiche(
    ecrite: QuestionEcrite, recherche: Recherche, documents: dict[str, Document]
) -> dict:
    """Prépare une question écrite par une personne pour la page de validation."""

    def lire_bloc(preuve: dict) -> Bloc:
        blocs = documents[preuve["document"]].blocs
        return next(b for b in blocs if b.debut <= preuve["reponse"][0] < b.fin)

    def est_sur_la_page(preuve: dict) -> bool:
        bloc = lire_bloc(preuve)
        return preuve["document"] == ecrite.document and (
            bloc.page is not None
            and bloc.page <= ecrite.page <= (bloc.page_fin or bloc.page)
        )

    preuves = [p.model_dump(mode="json") for p in recherche.proposees]
    preuves.sort(key=lambda p: not est_sur_la_page(p))
    doutes = []
    if preuves and not est_sur_la_page(preuves[0]):
        doutes.append(f"Aucune preuve n'a été trouvée à la page {ecrite.page}.")
    texte = " ".join(
        documents[p["document"]].texte[slice(*zone)]
        for p in preuves
        for zone in (p["reponse"], *p["contextes"])
    )
    absents = choisir_nombres(ecrite.attendu) - lire_nombres(texte)
    if preuves and absents:
        doutes.append(f"Ces nombres ne sont dans aucune preuve : {sorted(absents)}.")
    tableau = preuves and lire_bloc(preuves[0]).sorte is SorteBloc.TABLEAU
    return {
        "id": ecrite.id,
        "lot": "personne",
        "type": "tableau" if tableau else "texte",
        "difficulte": "personne",
        "question": ecrite.question,
        "attendu": ecrite.attendu,
        "preuves": [
            p | {"empreinte": documents[p["document"]].empreinte} for p in preuves
        ],
        "doutes": doutes,
    }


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

    ajouter = commandes.add_parser(
        "ajouter", help="écrire ses propres questions pour un projet"
    )
    ajouter.add_argument("--projet", required=True)
    ajouter.add_argument(
        "--sans-page", action="store_true", help="reprendre la recherche des preuves"
    )
    ajouter.add_argument(
        "--api", action="store_true", help="payer avec la clé d'API du fichier .env"
    )
    ajouter.add_argument("--port", type=int, default=PORT)
    ajouter.set_defaults(fonction=commande_ajouter)

    valider = commandes.add_parser(
        "valider", help="valider les questions d'un projet dans le navigateur"
    )
    valider.add_argument("--projet", required=True)
    valider.add_argument(
        "--miennes", action="store_true", help="valider les questions que tu as écrites"
    )
    valider.add_argument("--port", type=int, default=PORT)
    valider.set_defaults(fonction=commande_valider)
