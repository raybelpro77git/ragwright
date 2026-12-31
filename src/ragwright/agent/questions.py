"""Fait écrire des questions par un LLM, puis les fait relire à l'aveugle.

Le hasard choisit l'endroit et la formulation. Le code vérifie que la réponse est bien
là. Une personne valide ensuite chaque question.
"""

import random
from importlib.resources import files

from pydantic import ValidationError

from ragwright.agent.llm import Llm
from ragwright.agent.modele import Appel
from ragwright.agent.preuves import (
    ESSAIS_LLM,
    Recherche,
    numeroter_candidats,
)
from ragwright.decoupage.modele import Passage, lire_zone
from ragwright.documents.modele import Document, SorteBloc
from ragwright.essais.modele import Modele
from ragwright.essais.projets import Projet
from ragwright.questions.candidats import Candidat, lire_nombres, preparer_candidat
from ragwright.questions.modele import Question, Zone
from ragwright.questions.proposer import lire_lignes
from ragwright.questions.tirer import LOTS, lire_type

CONSIGNE_QUESTIONS, CONSIGNE_RELECTURE = (
    files("ragwright.agent").joinpath(nom).read_text(encoding="utf-8")
    for nom in ("consigne_questions.md", "consigne_relecture.md")
)
FORMULATIONS = ("mots du document", "autres mots")
# Texte montré autour de l'endroit, de chaque côté
CARACTERES_AUTOUR = 2_500
# Une ligne de tableau plus courte ne dit presque rien
CARACTERES_LIGNE = 12


class EndroitTire(Modele):
    """Endroit tiré au sort pour une question.

    Attributes:
        id: Identifiant de la question : « q012 », ou « c012 » pour une cachée.
        lot: « travail » ou « cache ».
        type: « tableau » ou « texte ».
        formulation: Mots à utiliser, tirés au sort aussi.
        document: Identifiant du document.
        zone: Ligne de tableau ou bloc de texte.
        page: Page où commence le bloc.
    """

    id: str
    lot: str
    type: str
    formulation: str
    document: str
    zone: tuple[int, int]
    page: int | None


class ReponseQuestion(Modele):
    """Réponse du LLM qui écrit une question."""

    possible: bool
    raison: str
    question: str = ""
    attendu: str = ""
    ligne: int | None = None
    contextes: list[int] = []


class Brouillon(Modele):
    """Question écrite, ou raison pour laquelle l'endroit n'en permet pas.

    Attributes:
        endroit: Endroit tiré au sort.
        raison: Raison donnée par le LLM.
        question: Question, ou None si l'endroit ne convient pas.
        attendu: Réponse attendue.
        reponse: Position de la ligne qui répond.
        contextes: Positions des lignes nécessaires pour la comprendre.
        appels: Appels du LLM.
    """

    endroit: EndroitTire
    raison: str
    question: str | None = None
    attendu: str = ""
    reponse: tuple[int, int] | None = None
    contextes: list[tuple[int, int]] = []
    appels: list[Appel]


class ReponseRelecture(Modele):
    """Réponse du LLM qui relit une question sans connaître sa réponse."""

    reponse: str
    lignes: list[int] = []
    precision_manquante: str = ""


class Relecture(Modele):
    """Relecture à l'aveugle d'une question.

    Attributes:
        question: Identifiant de la question.
        reponse: Réponse trouvée par le relecteur.
        lignes: Endroits qu'il a cités.
        precision_manquante: Ce que la question devrait préciser.
        appels: Appels du LLM.
    """

    question: str
    reponse: str
    lignes: list[tuple[str, int, int]]
    precision_manquante: str
    appels: list[Appel]


def tirer_endroits(documents: dict[str, Document], projet: Projet) -> list[EndroitTire]:
    """Mélange les endroits de chaque type et les partage entre les deux lots.

    Dans un tableau, on tire une ligne : un document a souvent peu de tableaux, mais
    beaucoup de lignes différentes.

    Returns:
        Tous les endroits, dans l'ordre du tirage. On prend le suivant si un endroit
        ne permet aucune question.
    """
    hasard = random.Random(f"{projet.graine}-{projet.nom}")
    places: dict[str, list[tuple[str, Zone, int | None]]] = {"tableau": [], "texte": []}
    for nom, document in documents.items():
        for bloc in document.blocs:
            sorte = lire_type(document, bloc)
            if sorte is None:
                continue
            zones = [Zone(bloc.debut, bloc.fin)]
            if bloc.sorte is SorteBloc.TABLEAU:
                zones = [
                    zone
                    for zone in lire_lignes(document, bloc)[bloc.lignes_entete :]
                    if len(lire_zone(document, zone).replace("|", "").strip())
                    >= CARACTERES_LIGNE
                ]
            places[sorte] += [(nom, zone, bloc.page) for zone in zones]
    endroits = []
    compte = dict.fromkeys(LOTS, 0)
    for sorte, liste in places.items():
        hasard.shuffle(liste)
        for i, (nom, zone, page) in enumerate(liste):
            lot = LOTS[i % len(LOTS)]
            compte[lot] += 1
            endroits.append(
                EndroitTire(
                    id=f"{'q' if lot == 'travail' else 'c'}{compte[lot]:03}",
                    lot=lot,
                    type=sorte,
                    formulation=hasard.choice(FORMULATIONS),
                    document=nom,
                    zone=(zone.debut, zone.fin),
                    page=page,
                )
            )
    return endroits


def _montrer_autour(
    document: Document, endroit: EndroitTire
) -> tuple[str, dict[int, Zone], set[int]]:
    """Écrit l'endroit et ce qui l'entoure, dans l'ordre du document.

    Returns:
        Le texte, la zone de chaque numéro, et les numéros de l'endroit tiré.
    """
    debut, fin = endroit.zone
    autour = [
        bloc
        for bloc in document.blocs
        if bloc.fin > debut - CARACTERES_AUTOUR and bloc.debut < fin + CARACTERES_AUTOUR
    ]
    passage = Passage(document.identifiant, (Zone(autour[0].debut, autour[-1].fin),))
    candidat = preparer_candidat(document, passage)
    titres = {titre.debut for titre in document.titres}
    zones = {}
    choisis = set()
    lignes = []
    for numero, zone in enumerate(
        sorted({*candidat.reperes, *candidat.lignes}), start=1
    ):
        zones[numero] = zone
        marque = "T" if zone.debut in titres else ""
        dedans = zone in candidat.lignes and zone.debut < fin and debut < zone.fin
        if dedans:
            choisis.add(numero)
        texte = lire_zone(document, zone).replace("\n", " ")
        lignes.append(f"{'>>> ' if dedans else ''}[{marque}{numero}] {texte}")
    return "\n".join(lignes), zones, choisis


def ecrire_question(llm: Llm, document: Document, endroit: EndroitTire) -> Brouillon:
    """Demande une question sur un endroit, et vérifie sa réponse.

    Une question refusée deux fois par le code est abandonnée : on prendra l'endroit
    suivant.
    """
    texte, zones, choisis = _montrer_autour(document, endroit)
    numeros = ", ".join(map(str, sorted(choisis)))
    message = (
        f"# Extrait de « {document.nom} »\n\n{texte}\n\n"
        f"# Endroit choisi au hasard\n\nLignes {numeros}, marquées par >>>.\n\n"
        f"# Formulation demandée\n\n{endroit.formulation}"
    )
    demande = message
    appels = []
    for _ in range(ESSAIS_LLM):
        reponse = llm(CONSIGNE_QUESTIONS, demande, ReponseQuestion.model_json_schema())
        appels.append(reponse.appel)
        try:
            ecrite = ReponseQuestion.model_validate(reponse.contenu)
        except ValidationError as erreur:
            probleme = str(erreur)
        else:
            if not ecrite.possible:
                return Brouillon(endroit=endroit, raison=ecrite.raison, appels=appels)
            probleme = _trouver_probleme(document, ecrite, zones, choisis)
            if not probleme:
                contextes = {zones[n] for n in ecrite.contextes if n != ecrite.ligne}
                zone = zones[ecrite.ligne]
                return Brouillon(
                    endroit=endroit,
                    raison=ecrite.raison,
                    question=ecrite.question.strip(),
                    attendu=ecrite.attendu.strip(),
                    reponse=(zone.debut, zone.fin),
                    contextes=[(z.debut, z.fin) for z in sorted(contextes)],
                    appels=appels,
                )
        demande = f"{message}\n\n# Ta réponse a été refusée\n\n{probleme}"
    return Brouillon(
        endroit=endroit, raison=f"Refusée par le code : {probleme}", appels=appels
    )


def _trouver_probleme(
    document: Document,
    ecrite: ReponseQuestion,
    zones: dict[int, Zone],
    choisis: set[int],
) -> str:
    """Dit ce qui ne va pas dans une question, ou rien si tout est correct."""
    if not ecrite.question.strip() or not ecrite.attendu.strip():
        return "Il manque la question ou la réponse."
    if ecrite.ligne not in choisis:
        return f"La ligne {ecrite.ligne} n'est pas dans l'endroit choisi."
    if inconnus := set(ecrite.contextes) - set(zones):
        return f"Ces numéros n'existent pas : {sorted(inconnus)}"
    preuve = " ".join(
        lire_zone(document, zones[n]) for n in (ecrite.ligne, *ecrite.contextes)
    )
    if absents := lire_nombres(ecrite.attendu) - lire_nombres(preuve):
        return (
            f"Ces nombres de la réponse ne sont ni dans la ligne ni dans ses "
            f"contextes : {', '.join(sorted(absents))}"
        )
    return ""


def relire_question(
    llm: Llm,
    question: Question,
    candidats: list[Candidat],
    documents: dict[str, Document],
) -> Relecture:
    """Fait répondre à une question sans donner la réponse attendue."""
    passages, zones, reponses = numeroter_candidats(candidats, documents)
    message = f"# Question\n\n{question.texte}\n\n# Passages\n\n{passages}"
    reponse = llm(CONSIGNE_RELECTURE, message, ReponseRelecture.model_json_schema())
    relue = ReponseRelecture.model_validate(reponse.contenu)
    return Relecture(
        question=question.identifiant,
        reponse=relue.reponse,
        # Un numéro faux est ignoré : la personne verra un désaccord
        lignes=[
            (zones[n][0], zones[n][1].debut, zones[n][1].fin)
            for n in relue.lignes
            if n in reponses
        ],
        precision_manquante=relue.precision_manquante,
        appels=[reponse.appel],
    )


def lister_doutes(
    question: Question, recherche: Recherche, relecture: Relecture
) -> list[str]:
    """Rassemble ce qu'une personne doit vérifier avec attention."""
    doutes = []
    preuves = [
        (p.document, p.reponse.debut, p.reponse.fin) for p in question.preuves
    ] + [(p.document, *p.reponse) for p in recherche.proposees]
    accord = any(
        a[0] == b[0] and a[1] < b[2] and b[1] < a[2]
        for a in relecture.lignes
        for b in preuves
    )
    if not accord:
        doutes.append(
            f"Un relecteur, sans connaître la réponse, a trouvé autre chose : "
            f"« {relecture.reponse} »"
        )
    if relecture.precision_manquante.strip():
        doutes.append(f"Question peut-être imprécise : {relecture.precision_manquante}")
    return doutes
