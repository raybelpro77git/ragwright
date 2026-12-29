"""Lecture des RCP extraits par le projet rag-medicaments."""

import json
import re
from collections.abc import Iterable
from pathlib import Path

from ragwright.documents.modele import Bloc, Document, SorteBloc, Titre

SEPARATEUR = "\n\n"

# Niveaux des titres, du plus général au plus précis : 1 pour une section, 4 pour
# une ligne courte. « + Lithium » nomme un médicament associé, dans la section 4.5
NIVEAU_SECTION = 1
MARQUES_TITRE = {"## ": 2, "### ": 3, "+ ": 5}
NIVEAU_LIGNE_COURTE = 4

# Le numéro est exigé : « # Voir rubriques 4.4 et 4.5 » est une note de tableau
MOTIF_SECTION = re.compile(r"# \d+\.\d+ ")

# Une ligne courte qui commence par une majuscule et finit sans ponctuation est
# presque toujours un titre que le RCP n'a pas signalé : « Allaitement »
LONGUEUR_MAX_TITRE = 120
MOTIF_LIGNE_COURTE = re.compile(r"[A-ZÀÂÇÉÈÊÎÔŒ][^\n]*[^\s.;,:!?…]")


def classer_bloc(texte: str) -> tuple[SorteBloc, int | None]:
    """Reconnaît la sorte d'un bloc à sa forme.

    Se tromper ici ne fait perdre aucun mot : le texte n'est pas modifié.

    Args:
        texte: Texte du bloc.

    Returns:
        La sorte du bloc, et son niveau si c'est un titre (None sinon).
    """
    if "\n" not in texte:
        if MOTIF_SECTION.match(texte):
            return SorteBloc.TITRE, NIVEAU_SECTION
        for marque, niveau in MARQUES_TITRE.items():
            if texte.startswith(marque):
                return SorteBloc.TITRE, niveau

    # À tester avant les lignes courtes : une ligne de tableau peut être courte
    if " | " in texte:
        return SorteBloc.TABLEAU, None
    if texte.lstrip().startswith("- "):
        return SorteBloc.LISTE, None

    if (
        len(texte) <= LONGUEUR_MAX_TITRE
        and MOTIF_LIGNE_COURTE.fullmatch(texte)
        and " : " not in texte  # « Rare : céphalées » est déjà une information
    ):
        return SorteBloc.TITRE, NIVEAU_LIGNE_COURTE
    return SorteBloc.PARAGRAPHE, None


def calculer_zones(
    titres: list[tuple[str, int, int]], fin_texte: int
) -> tuple[Titre, ...]:
    """Trouve où s'arrête la zone de chaque titre.

    Args:
        titres: Texte, niveau et début de chaque titre, dans l'ordre du texte.
        fin_texte: Longueur du texte complet.

    Returns:
        Les titres avec leur zone, dans le même ordre.
    """
    zones = []
    for i, (texte, niveau, debut) in enumerate(titres):
        # Un titre se ferme au prochain titre de même niveau ou plus général
        fin = next(
            (suivant for _, n, suivant in titres[i + 1 :] if n <= niveau), fin_texte
        )
        zones.append(Titre(texte, niveau, debut, fin))
    return tuple(zones)


def construire_document(sections: list[dict[str, str]]) -> Document:
    """Assemble les sections d'un médicament en un seul document.

    Args:
        sections: Sections du même médicament, dans l'ordre du RCP. Chacune a
            les clés code_cis, molecule, denomination, numero, titre et texte.

    Returns:
        Le document, avec les positions de ses blocs et de ses titres.
    """
    premiere = sections[0]
    texte = SEPARATEUR.join(
        f"# {section['numero']} {section['titre']}{SEPARATEUR}{section['texte']}"
        for section in sections
    )

    blocs = []
    titres = []
    debut = 0
    for morceau in texte.split(SEPARATEUR):
        fin = debut + len(morceau)
        sorte, niveau = classer_bloc(morceau)
        blocs.append(Bloc(sorte, debut, fin))
        if niveau is not None:
            titres.append((morceau.lstrip("#+ "), niveau, debut))
        debut = fin + len(SEPARATEUR)

    return Document(
        identifiant=premiere["code_cis"],
        # La molécule et la marque : un soignant peut chercher l'une ou l'autre
        nom=f"{premiere['molecule']} – {premiere['denomination']}",
        texte=texte,
        blocs=tuple(blocs),
        titres=calculer_zones(titres, len(texte)),
    )


def _regrouper(lignes: Iterable[str]) -> dict[str, list[dict[str, str]]]:
    """Regroupe les sections par médicament, sans changer leur ordre."""
    groupes: dict[str, list[dict[str, str]]] = {}
    for ligne in lignes:
        section = json.loads(ligne)
        groupes.setdefault(section["code_cis"], []).append(section)
    return groupes


def lire_rcp(chemin: Path) -> list[Document]:
    """Lit les RCP d'un fichier.

    Args:
        chemin: Fichier JSONL, avec une section par ligne.

    Returns:
        Un document par médicament, dans l'ordre du fichier.
    """
    with chemin.open(encoding="utf-8") as fichier:
        groupes = _regrouper(fichier)
    return [construire_document(sections) for sections in groupes.values()]
