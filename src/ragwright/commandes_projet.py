"""Commandes d'un projet : du PDF aux questions validées."""

import argparse
from collections import Counter
from pathlib import Path

from ragwright.agent.llm import creer_llm, lire_cles, traiter_ensemble
from ragwright.agent.preuves import Recherche, chercher_places
from ragwright.documents.modele import Bloc, Document, SorteBloc
from ragwright.essais.corpus import (
    DOSSIER_PDF,
    lire_extraits,
)
from ragwright.essais.projets import Projet, lire_projet
from ragwright.mesure.embeddings import creer_tokeniseur, creer_vectoriseur
from ragwright.preparation import (
    A_VALIDER,
    Etape,
    detailler,
    ecrire_lignes,
    enregistrer_acceptees,
    lire_a_valider,
    lire_documents,
    ouvrir_sans_questions,
    preparer_projet,
    proposer_questions,
)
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
from ragwright.questions.modele import Question
from ragwright.questions.site import PORT, ouvrir_site

MIENNES = "miennes"


def commande_creer_projet(arguments: argparse.Namespace) -> None:
    """Crée un projet, puis lit ses PDF avec Docling."""
    from ragwright.documents.lecteur_docling import lire_avec_docling

    projet = Projet(
        nom=arguments.nom,
        langue=arguments.langue,
        tableaux=arguments.tableaux,
        textes=arguments.textes,
    )
    pdfs = [
        (pdf, pdf.stem, titre)
        for pdf, titre in zip(arguments.pdf, arguments.titre, strict=True)
    ]
    preparer_projet(Path.cwd(), projet, pdfs, arguments.url or "")
    print("Lecture avec Docling...", flush=True)
    for lu in lire_documents(Path.cwd(), projet, lire_avec_docling):
        print(
            f"  {lu.nom} : {lu.pages} pages, {lu.titres} titres, "
            f"{lu.tableaux} tableaux, {lu.perdus} mots introuvables"
        )


def commande_proposer(arguments: argparse.Namespace) -> None:
    """Fait écrire les questions d'un projet, puis cherche leurs autres preuves."""
    projet = lire_projet(Path.cwd(), arguments.projet)
    lire_cles(Path.cwd() / ".env")
    bilan = proposer_questions(
        Path.cwd(),
        projet,
        creer_llm(arguments.api),
        (creer_tokeniseur(), creer_vectoriseur()),
        dire=lambda texte: print(texte, flush=True),
    )
    if bilan.pretes < bilan.voulues:
        print(
            f"\nPlus assez d'endroits : {bilan.pretes} questions au lieu de "
            f"{bilan.voulues}"
        )
    print(
        f"\n{bilan.pretes} questions prêtes, dont {bilan.douteuses} avec un doute à "
        f"vérifier"
        f"\n{bilan.appels} appels, {bilan.cout:.2f} $ avec l'API"
        f"\nPour les valider : uv run ragwright valider --projet {projet.nom}"
    )


def commande_valider(arguments: argparse.Namespace) -> None:
    """Ouvre le site où une personne valide les questions d'un projet."""
    projet = lire_projet(Path.cwd(), arguments.projet)
    dossier = projet.dossier / MIENNES if arguments.miennes else projet.dossier
    chemin = dossier / ("a-valider.jsonl" if arguments.miennes else A_VALIDER)
    if not chemin.exists():
        avant = "ajouter" if arguments.miennes else "proposer"
        raise ValueError(f"Lance d'abord : ragwright {avant} --projet {projet.nom}")
    fiches = lire_a_valider(chemin)
    documents = {d.identifiant: d for d in lire_extraits(Path.cwd(), projet.nom)}
    chemin_avis = dossier / "avis.jsonl"
    serveur = creer_serveur(
        [{"id": nom} for nom in fiches],
        lambda nom: detailler(Path.cwd(), fiches[nom], documents),
        chemin_avis,
        arguments.port,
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
    lots = enregistrer_acceptees(projet.dossier, fiches)
    compte = Counter(a.avis for a in avis.values())
    intactes = sum(est_intacte(fiches[nom], a) for nom, a in avis.items())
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
    ecrire_lignes(chemin.parent / "questions.jsonl", prets)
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
            ouvrir_sans_questions(
                Path.cwd(),
                projet,
                documents,
                creer_tokeniseur(),
                creer_vectoriseur(),
            ),
            [
                (Question(q.id, "texte", "personne", q.question, ()), q.attendu)
                for q in reste
            ],
            [(q.document, q.page) for q in reste],
        )
        print("Recherche des preuves avec le modèle", flush=True)
        for resultat in traiter_ensemble(
            lambda t: chercher_places(llm, *t, documents),
            list(zip(reste, candidats, strict=True)),
        ):
            recherche.ajouter(resultat)
            nombre = len(resultat.proposees)
            print(f"  {resultat.question} : {nombre} endroit(s)", flush=True)
    trouvees = {r.question: r for r in recherche.faits}
    fiches = [preparer_fiche(q, trouvees[q.id], documents) for q in ecrites]
    ecrire_lignes(dossier / "a-valider.jsonl", [f for f in fiches if f["preuves"]])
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
