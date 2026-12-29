"""Propose les preuves d'une question à partir de ses extraits (pré-annotation).

Le code propose, une relecture corrige : une proposition n'est jamais utilisée
telle quelle pour mesurer un découpage. Les règles de relecture sont écrites dans
data/questions/REGLES.md.
"""

import re
from dataclasses import dataclass

from ragwright.documents.modele import Bloc, Document, SorteBloc
from ragwright.questions.modele import Preuve, Zone

# Une phrase finit par une ponctuation, suivie d'un espace et d'une majuscule
MOTIF_ENTRE_PHRASES = re.compile(r"(?<=[.!?])\s+(?=[A-ZÀÂÇÉÈÊÎÔŒ])")

NIVEAU_SECTION = 1


@dataclass(frozen=True)
class Proposition:
    """Preuve proposée par le code, à relire.

    Attributes:
        preuve: Preuve proposée.
        doutes: Raisons de la relire avec attention.
    """

    preuve: Preuve
    doutes: tuple[str, ...]


def trouver_extraits(document: Document, numero: str, extrait: str) -> list[int]:
    """Trouve toutes les positions d'un extrait dans une section.

    Args:
        document: Document où chercher.
        numero: Numéro de la section ("4.2").
        extrait: Texte à chercher, à la lettre près.

    Returns:
        La position de chaque apparition, dans l'ordre du texte.

    Raises:
        ValueError: Si la section n'existe pas.
    """
    for titre in document.titres:
        if titre.niveau == NIVEAU_SECTION and titre.texte.startswith(f"{numero} "):
            texte = document.texte[titre.debut : titre.fin]
            motif = re.escape(extrait)
            return [titre.debut + m.start() for m in re.finditer(motif, texte)]
    raise ValueError(f"Section {numero} absente de {document.identifiant}")


def _trouver_bloc(document: Document, position: int) -> int:
    """Renvoie la place, dans la liste des blocs, de celui qui contient la position."""
    return next(
        i for i, bloc in enumerate(document.blocs) if bloc.debut <= position < bloc.fin
    )


def _lire_lignes(document: Document, bloc: Bloc) -> list[Zone]:
    """Donne la zone de chaque ligne d'un bloc, sans les espaces du début."""
    lignes = []
    debut = bloc.debut
    for ligne in document.texte[bloc.debut : bloc.fin].split("\n"):
        decalage = len(ligne) - len(ligne.lstrip())
        lignes.append(Zone(debut + decalage, debut + len(ligne)))
        debut += len(ligne) + 1
    return lignes


def _lire_phrases(document: Document, bloc: Bloc) -> list[Zone]:
    """Donne la zone de chaque phrase d'un paragraphe."""
    texte = document.texte[bloc.debut : bloc.fin]
    coupes = [(m.start(), m.end()) for m in MOTIF_ENTRE_PHRASES.finditer(texte)]
    debuts = [0, *(fin for _, fin in coupes)]
    fins = [*(debut for debut, _ in coupes), len(texte)]
    return [
        Zone(bloc.debut + debut, bloc.debut + fin)
        for debut, fin in zip(debuts, fins, strict=True)
    ]


def _choisir(zones: list[Zone], position: int) -> int:
    """Renvoie la place de la dernière zone qui commence avant la position."""
    return max(i for i, zone in enumerate(zones) if i == 0 or zone.debut <= position)


def etendre_reponse(document: Document, position: int) -> Zone:
    """Passe d'un extrait à la partie du texte qui a un sens complet.

    Args:
        document: Document de l'extrait.
        position: Position de l'extrait.

    Returns:
        La phrase d'un paragraphe, l'élément d'une liste ou la ligne d'un
        tableau. Pour un titre, le bloc qui le suit : c'est lui qui répond.
    """
    place = _trouver_bloc(document, position)
    bloc = document.blocs[place]

    if bloc.sorte is SorteBloc.TITRE:
        suivants = document.blocs[place + 1 : place + 2]
        if suivants and suivants[0].sorte is not SorteBloc.TITRE:
            bloc = suivants[0]
        return Zone(bloc.debut, bloc.fin)

    if bloc.sorte is SorteBloc.PARAGRAPHE:
        zones = _lire_phrases(document, bloc)
    else:
        zones = _lire_lignes(document, bloc)
    return zones[_choisir(zones, position)]


def _trouver_lignes_parentes(
    document: Document, bloc: Bloc, reponse: Zone
) -> list[Zone]:
    """Trouve les lignes du même bloc dont une ligne dépend.

    Dans un tableau, c'est le dernier titre intermédiaire (« Affections
    cardiaques »). Dans une liste, ce sont les éléments moins décalés.
    """
    lignes = _lire_lignes(document, bloc)
    precedentes = lignes[: _choisir(lignes, reponse.debut)]

    if bloc.sorte is SorteBloc.TABLEAU:
        titres = [
            ligne
            for ligne in precedentes
            if " | " not in document.texte[ligne.debut : ligne.fin]
        ]
        return titres[-1:]

    def decalage(ligne: Zone) -> int:
        return ligne.debut - (document.texte.rfind("\n", 0, ligne.debut) + 1)

    parentes: list[Zone] = []
    niveau = decalage(reponse)
    for ligne in reversed(precedentes):
        if decalage(ligne) < niveau:
            parentes.append(ligne)
            niveau = decalage(ligne)
    return parentes


def trouver_contextes(document: Document, reponse: Zone) -> tuple[Zone, ...]:
    """Propose les zones nécessaires pour comprendre une réponse.

    Args:
        document: Document de la réponse.
        reponse: Zone renvoyée par etendre_reponse.

    Returns:
        Les titres qui la couvrent, sauf celui de la section, la phrase qui
        l'annonce et les lignes dont elle dépend, dans l'ordre du texte.
    """
    place = _trouver_bloc(document, reponse.debut)
    bloc = document.blocs[place]
    contextes = []

    for titre in document.trouver_titres(reponse.debut):
        if titre.niveau > NIVEAU_SECTION:
            ligne = document.blocs[_trouver_bloc(document, titre.debut)]
            contextes.append(Zone(ligne.debut, ligne.fin))

    # « Contre-indiqué dans les situations suivantes : », juste avant la liste
    avant = document.blocs[place - 1] if place else None
    if (
        avant
        and avant.sorte is SorteBloc.PARAGRAPHE
        and document.texte[avant.debut : avant.fin].endswith(":")
    ):
        contextes.append(Zone(avant.debut, avant.fin))

    if bloc.sorte in (SorteBloc.LISTE, SorteBloc.TABLEAU):
        contextes.extend(_trouver_lignes_parentes(document, bloc, reponse))
    return tuple(sorted(zone for zone in contextes if zone != reponse))


def proposer_preuves(
    attendus: list[dict[str, str]], documents: dict[str, Document]
) -> list[Proposition]:
    """Propose une preuve pour chaque apparition des extraits d'une question.

    Args:
        attendus: Réponses acceptées, avec un « id_section » ("66281427-4.2") et
            un « extrait ».
        documents: Documents, rangés par identifiant.

    Returns:
        Les propositions, sans doublon. La liste est vide si aucun extrait n'est
        trouvé.
    """
    propositions: dict[Preuve, tuple[str, ...]] = {}
    for attendu in attendus:
        identifiant, numero = attendu["id_section"].split("-")
        document = documents[identifiant]
        # Dans l'ancien projet, « > Allaitement » désignait un titre du chemin
        extrait = attendu["extrait"].removeprefix("> ")
        positions = trouver_extraits(document, numero, extrait)

        for position in positions:
            reponse = etendre_reponse(document, position)
            preuve = Preuve(identifiant, reponse, trouver_contextes(document, reponse))
            doutes = []
            if len(positions) > 1:
                doutes.append("extrait répété")
            bloc = document.blocs[_trouver_bloc(document, position)]
            if bloc.sorte is SorteBloc.TITRE:
                doutes.append("extrait dans un titre")
            propositions.setdefault(preuve, tuple(doutes))
    return [Proposition(preuve, doutes) for preuve, doutes in propositions.items()]
