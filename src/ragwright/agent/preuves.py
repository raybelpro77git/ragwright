"""Demande à un LLM quels autres endroits répondent aussi à une question.

Le code choisit les passages à lire et vérifie les numéros de la réponse. Le LLM ne
peut donc pas inventer un texte qui n'est pas dans les documents.
"""

from collections.abc import Iterator
from importlib.resources import files

from pydantic import Field, ValidationError

from ragwright.agent.llm import Llm, traiter_ensemble
from ragwright.agent.modele import Appel
from ragwright.decoupage.modele import lire_zone
from ragwright.documents.modele import Document
from ragwright.essais.modele import Modele
from ragwright.questions.candidats import Candidat
from ragwright.questions.ecrites import QuestionEcrite
from ragwright.questions.modele import Preuve, Question, Zone

CONSIGNE = (
    files("ragwright.agent").joinpath("consigne_preuves.md").read_text(encoding="utf-8")
)
CONSIGNE_PLACES = (
    files("ragwright.agent").joinpath("consigne_places.md").read_text(encoding="utf-8")
)
ESSAIS_LLM = 2


class PreuveTrouvee(Modele):
    """Endroit proposé par le LLM, avec les numéros du message."""

    ligne: int
    contextes: list[int] = []
    pourquoi: str = Field(min_length=1)


class ReponsePreuves(Modele):
    """Réponse complète du LLM."""

    preuves: list[PreuveTrouvee]


class PreuveProposee(Modele):
    """Endroit proposé, noté par ses positions.

    Attributes:
        document: Identifiant du document.
        reponse: Position de la ligne qui répond.
        contextes: Positions des lignes nécessaires pour la comprendre.
        pourquoi: Raison donnée par le LLM.
    """

    document: str
    reponse: tuple[int, int]
    contextes: list[tuple[int, int]]
    pourquoi: str


class Recherche(Modele):
    """Résultat pour une question.

    Attributes:
        question: Identifiant de la question.
        lus: Lignes que le LLM a pu lire, pour savoir ce qu'il ne pouvait pas trouver.
        proposees: Endroits proposés.
        appels: Appels du LLM.
    """

    question: str
    lus: list[tuple[str, int, int]]
    proposees: list[PreuveProposee]
    appels: list[Appel]


def numeroter_candidats(
    candidats: list[Candidat], documents: dict[str, Document]
) -> tuple[str, dict[int, tuple[str, Zone]], set[int]]:
    """Écrit des passages avec leurs lignes numérotées.

    Returns:
        Le texte, la zone de chaque numéro, et les numéros qui peuvent répondre.
    """
    parties = []
    zones: dict[int, tuple[str, Zone]] = {}
    reponses = set()
    numeros: dict[tuple[str, Zone], int] = {}

    def numeroter(candidat: Candidat, zone: Zone) -> str:
        # Un titre commun à plusieurs passages garde le même numéro
        cle = (candidat.passage.document, zone)
        numero = numeros.setdefault(cle, len(numeros) + 1)
        zones[numero] = cle
        texte = lire_zone(documents[cle[0]], zone).replace("\n", " ")
        return f"[{numero}] {texte}"

    for rang, candidat in enumerate(candidats, start=1):
        reperes = [numeroter(candidat, zone) for zone in candidat.reperes]
        lignes = [numeroter(candidat, zone) for zone in candidat.lignes]
        reponses |= {
            numeros[candidat.passage.document, zone] for zone in candidat.lignes
        }
        nom = documents[candidat.passage.document].nom
        parties.append(
            f"## Passage {rang}, {nom}\n\nRepères :\n"
            + ("\n".join(reperes) or "aucun")
            + "\n\nLignes :\n"
            + "\n".join(lignes)
        )
    return "\n\n".join(parties), zones, reponses


def ecrire_message(
    question: Question,
    attendu: str,
    candidats: list[Candidat],
    documents: dict[str, Document],
) -> tuple[str, dict[int, tuple[str, Zone]], set[int]]:
    """Écrit la question, sa réponse et les passages à relire.

    Returns:
        Le message, la zone de chaque numéro, et les numéros qui peuvent répondre.
    """
    connue = question.preuves[0]
    document = documents[connue.document]
    passages, zones, reponses = numeroter_candidats(candidats, documents)
    parties = [
        f"# Question\n\n{question.texte}",
        f"Réponse attendue : {attendu}",
        f"Endroit déjà connu, dans {document.nom} :\n"
        f"« {lire_zone(document, connue.reponse)} »",
        "# Passages",
        passages,
    ]
    return "\n\n".join(parties), zones, reponses


def chercher_preuves(
    llm: Llm,
    question: Question,
    attendu: str,
    candidats: list[Candidat],
    documents: dict[str, Document],
) -> Recherche:
    """Demande les autres endroits d'une question, et vérifie les numéros."""
    message = ecrire_message(question, attendu, candidats, documents)
    return demander_preuves(llm, CONSIGNE, question.identifiant, *message)


def demander_preuves(
    llm: Llm,
    consigne: str,
    identifiant: str,
    message: str,
    zones: dict[int, tuple[str, Zone]],
    reponses: set[int],
) -> Recherche:
    """Envoie un message aux lignes numérotées, et vérifie les numéros donnés.

    Args:
        llm: Modèle à appeler.
        consigne: Consigne à suivre.
        identifiant: Identifiant de la question.
        message: Question et passages.
        zones: Zone de chaque numéro.
        reponses: Numéros qui peuvent répondre.
    """
    appels = []
    demande = message
    trouvees: list[PreuveTrouvee] = []
    for _ in range(ESSAIS_LLM):
        reponse = llm(consigne, demande, ReponsePreuves.model_json_schema())
        appels.append(reponse.appel)
        try:
            trouvees = ReponsePreuves.model_validate(reponse.contenu).preuves
        except ValidationError as erreur:
            probleme = str(erreur)
        else:
            faux = {p.ligne for p in trouvees} - reponses
            faux |= {n for p in trouvees for n in p.contextes} - set(zones)
            if not faux:
                break
            probleme = f"Ces numéros ne sont pas des lignes : {sorted(faux)}"
        demande = f"{message}\n\n# Ta réponse a été refusée\n\n{probleme}"

    proposees = []
    for preuve in trouvees:
        # Après deux réponses, une ligne qui n'existe pas est ignorée
        if preuve.ligne not in reponses:
            continue
        document, zone = zones[preuve.ligne]
        contextes = {
            zones[numero][1]
            for numero in preuve.contextes
            if numero in zones
            and zones[numero][0] == document
            and numero != preuve.ligne
        }
        proposees.append(
            PreuveProposee(
                document=document,
                reponse=(zone.debut, zone.fin),
                contextes=[(z.debut, z.fin) for z in sorted(contextes)],
                pourquoi=preuve.pourquoi,
            )
        )
    return Recherche(
        question=identifiant,
        lus=[(d, z.debut, z.fin) for n, (d, z) in zones.items() if n in reponses],
        proposees=proposees,
        appels=appels,
    )


def chercher_places(
    llm: Llm,
    ecrite: QuestionEcrite,
    candidats: list[Candidat],
    documents: dict[str, Document],
) -> Recherche:
    """Cherche toutes les preuves d'une question écrite par une personne."""
    passages, zones, reponses = numeroter_candidats(candidats, documents)
    message = "\n\n".join(
        [
            f"# Question\n\n{ecrite.question}",
            f"Réponse attendue : {ecrite.attendu}",
            f"Page indiquée : {ecrite.page} de {documents[ecrite.document].nom}. "
            "Les passages de cette page sont donnés en premier.",
            "# Passages",
            passages,
        ]
    )
    return demander_preuves(llm, CONSIGNE_PLACES, ecrite.id, message, zones, reponses)


def chercher_tout(
    llm: Llm,
    travail: list[tuple[Question, str, list[Candidat]]],
    documents: dict[str, Document],
) -> Iterator[Recherche]:
    """Traite plusieurs questions en même temps, dans un ordre quelconque."""
    yield from traiter_ensemble(
        lambda t: chercher_preuves(llm, *t, documents=documents), travail
    )


def se_touchent(a: Preuve, b: PreuveProposee) -> bool:
    """Dit si deux preuves désignent le même endroit."""
    debut, fin = b.reponse
    return a.document == b.document and a.reponse.debut < fin and debut < a.reponse.fin
