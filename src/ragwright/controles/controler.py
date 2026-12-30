"""Vérifie un découpage sans utiliser la recherche.

Trois idées (texte perdu, blocs coupés, titres manquants) viennent d'Adaptive
Chunking (https://github.com/ekimetrics/adaptive-chunking, licence MIT). Le code
a été réécrit pour travailler avec des positions.
"""

from collections.abc import Callable
from dataclasses import dataclass

from ragwright.decoupage.jetons import Jetons
from ragwright.decoupage.modele import Passage, ecrire_passage
from ragwright.decoupage.tableaux import lister_lignes
from ragwright.documents.modele import Document, SorteBloc
from ragwright.questions.modele import Zone

# Longueur maximale lue par harrier
LIMITE_MODELE = 32_768
TAILLE_TRES_COURTE = 20


@dataclass(frozen=True)
class Controle:
    """Résultat d'un contrôle.

    Attributes:
        nom: Nom court ("texte_perdu").
        defauts: Nombre de défauts trouvés.
        total: Nombre d'éléments regardés.
        bloquant: Vrai si un seul défaut suffit pour arrêter l'essai.
    """

    nom: str
    defauts: int
    total: int
    bloquant: bool

    @property
    def rate(self) -> bool:
        """Dit si ce contrôle arrête l'essai."""
        return self.bloquant and self.defauts > 0


def _contient(zones: tuple[Zone, ...], cherchee: Zone) -> bool:
    """Dit si une zone est entière dans une des zones données."""
    return any(z.debut <= cherchee.debut and cherchee.fin <= z.fin for z in zones)


def compter_caracteres_perdus(document: Document, passages: list[Passage]) -> int:
    """Compte les lettres et les chiffres qui ne sont dans aucun passage."""
    perdus = 0
    fin_lue = 0
    zones = sorted(z for p in passages for z in (*p.zones, *p.contextes))
    for zone in (*zones, Zone(len(document.texte), len(document.texte) + 1)):
        # La tranche est vide si la zone commence dans du texte déjà lu
        trou = document.texte[fin_lue : zone.debut]
        perdus += sum(caractere.isalnum() for caractere in trou)
        fin_lue = max(fin_lue, zone.fin)
    return perdus


def compter_positions_fausses(document: Document, passages: list[Passage]) -> int:
    """Compte les passages dont les positions ne peuvent pas être justes.

    Une position est fausse si elle sort du document, si elle recule, si un
    contexte n'est pas un bloc entier, ou si un en-tête répété n'est pas le début du
    tableau où le passage commence.
    """
    blocs = {Zone(bloc.debut, bloc.fin) for bloc in document.blocs}
    fins = {b.debut: b.fin for b in document.blocs if b.sorte is SorteBloc.TABLEAU}
    faux = 0
    precedent = -1
    for passage in passages:
        debut = passage.zones[-1].debut
        faux += (
            any(zone.fin > len(document.texte) for zone in passage.zones)
            or not set(passage.contextes) <= blocs
            or debut <= precedent
            or any(
                not entete.fin <= passage.zones[0].debut < fins.get(entete.debut, 0)
                for entete in passage.entetes
            )
        )
        precedent = debut
    return faux


def _manque_titre(document: Document, passage: Passage) -> bool:
    """Dit si le titre le plus proche n'est ni dans le texte ni dans l'en-tête."""
    titres = document.trouver_titres(passage.zones[0].debut)
    if not titres:
        return False
    ligne = Zone(titres[-1].debut, titres[-1].debut + 1)
    return not _contient((*passage.zones, *passage.contextes), ligne)


def _finit_par_un_titre(document: Document, passage: Passage) -> bool:
    """Dit si la dernière ligne du passage est un titre, coupé de son texte."""
    zone = passage.zones[-1]
    return any(
        bloc.sorte is SorteBloc.TITRE and bloc.debut < zone.fin <= bloc.fin
        for bloc in document.blocs
    )


def controler(
    documents: dict[str, Document],
    passages: dict[str, list[Passage]],
    jetons: dict[str, Jetons],
    compter_ecrit: Callable[[str], int],
    taille: int | None,
) -> list[Controle]:
    """Passe tous les contrôles sur un découpage.

    Args:
        documents: Documents découpés, rangés par identifiant.
        passages: Passages de chaque document, dans l'ordre du texte.
        jetons: Tokens de chaque document.
        compter_ecrit: Compte les tokens d'un texte.
        taille: Taille maximale demandée, ou None pour le repère. Le repère
            n'est jamais arrêté pour du texte perdu : ses défauts sont connus.

    Returns:
        Trois contrôles bloquants, puis cinq contrôles à titre d'information.
    """
    tous = [(documents[nom], p) for nom, liste in passages.items() for p in liste]
    tailles = [sum(map(jetons[d.identifiant].compter, p.zones)) for d, p in tous]
    n = len(tous)

    trop_longs = sum(taille is not None and longueur > taille for longueur in tailles)
    trop_longs += sum(
        compter_ecrit(ecrire_passage(d, p).texte) > LIMITE_MODELE for d, p in tous
    )

    blocs = [
        (nom, Zone(bloc.debut, bloc.fin))
        for nom, document in documents.items()
        for bloc in document.blocs
        if bloc.sorte is not SorteBloc.TITRE
    ]
    zones = {
        nom: tuple(z for p in liste for z in p.zones) for nom, liste in passages.items()
    }
    coupes = sum(not _contient(zones.get(nom, ()), bloc) for nom, bloc in blocs)

    lignes = [
        (nom, ligne)
        for nom, document in documents.items()
        for bloc in document.blocs
        if bloc.sorte is SorteBloc.TABLEAU
        for ligne in lister_lignes(document, bloc)
    ]
    lignes_coupees = sum(not _contient(zones.get(nom, ()), z) for nom, z in lignes)

    perdus = sum(
        compter_caracteres_perdus(document, passages.get(nom, []))
        for nom, document in documents.items()
    )
    caracteres = sum(c.isalnum() for d in documents.values() for c in d.texte)
    faux = sum(
        compter_positions_fausses(documents[nom], liste)
        for nom, liste in passages.items()
    )
    return [
        Controle("texte_perdu", perdus, caracteres, bloquant=taille is not None),
        Controle("passages_trop_longs", trop_longs, n, bloquant=True),
        Controle("positions_fausses", faux, n, bloquant=True),
        Controle("blocs_coupes", coupes, len(blocs), bloquant=False),
        Controle("lignes_coupees", lignes_coupees, len(lignes), bloquant=False),
        Controle(
            "sans_titre_proche",
            sum(_manque_titre(d, p) for d, p in tous),
            n,
            bloquant=False,
        ),
        Controle(
            "finit_par_un_titre",
            sum(_finit_par_un_titre(d, p) for d, p in tous),
            n,
            bloquant=False,
        ),
        Controle(
            "tres_courts",
            sum(longueur < TAILLE_TRES_COURTE for longueur in tailles),
            n,
            bloquant=False,
        ),
    ]
