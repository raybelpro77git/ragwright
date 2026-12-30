"""Concurrent sans LLM : des règles écrites d'avance choisissent chaque essai.

Il part de la recette fixe. À chaque tour, il compte les causes des échecs de son
meilleur essai et applique le premier remède pas encore essayé de la cause la plus
fréquente. Les règles sont décrites dans docs/plan-regles.md.
"""

from collections import Counter
from collections.abc import Iterator
from enum import StrEnum
from pathlib import Path

from ragwright.decoupage.modele import Contexte, Strategie
from ragwright.decoupage.tableaux import Tableaux
from ragwright.essais.atelier import (
    Atelier,
    decrire_changement,
    garder_a_jour,
    lancer_essai,
)
from ragwright.essais.fichiers import lire_fiches, lire_objectif, lire_questions
from ragwright.essais.modele import Configuration, Fiche, FicheQuestion, Modele
from ragwright.mesure.mesurer import BUDGET_PRINCIPAL, Etat
from ragwright.mesure.methodes import Recherche, Reranker
from ragwright.mesure.rerankers import PASSAGES_RELUS

FICHIER_REGLES = "regles.json"
TAILLES = (128, 256, 512, 1024)

RECETTE = Configuration(
    strategie=Strategie.TITRES,
    taille=512,
    contexte=Contexte.NOM,
    tableaux=Tableaux.ENTETES,
    reranker=Reranker.QWEN,
)


class Cause(StrEnum):
    """Ce qui a fait rater une question, dans l'ordre où le RAG travaille."""

    COUPEE = "réponse coupée"
    TITRE = "titre perdu"
    ABSENTE = "bon passage absent des 50 premiers"
    MAL_CLASSEE = "bon passage mal classé"


class Tour(Modele):
    """Un essai choisi par les règles.

    Attributes:
        base: Essai dont les échecs ont été comptés.
        causes: Nombre d'échecs pour chaque cause.
        cause: Cause traitée.
        changement: Réglage changé, écrit par le code.
        essai: Numéro de l'essai qui donne le résultat.
        trouvees: Questions trouvées, à 1 000 tokens lus.
    """

    base: int
    causes: dict[Cause, int]
    cause: Cause
    changement: str
    essai: int
    trouvees: int


class Parcours(Modele):
    """Tous les essais des règles et leur choix final.

    Attributes:
        depart: Essai de la recette fixe. Il ne compte pas dans les essais.
        tours: Essais, dans l'ordre.
        arret: Pourquoi les règles se sont arrêtées.
        essai_choisi: Meilleur essai, recette comprise.
        configuration: Réglages de cet essai.
    """

    depart: int
    tours: list[Tour]
    arret: str
    essai_choisi: int
    configuration: Configuration


def trouver_cause(ligne: FicheQuestion) -> Cause | None:
    """Trouve la cause d'un échec, ou None si la question est trouvée."""
    if ligne.etat is Etat.TROUVEE:
        return None
    if ligne.etat is Etat.REPONSE_COUPEE:
        return Cause.COUPEE
    if ligne.etat is Etat.TITRE_PERDU:
        return Cause.TITRE
    # On cherche la place donnée par la recherche, avant le reranker
    rangs = ligne.meilleur.rangs
    rang = ligne.place
    if rangs:
        rang = rangs.get("fusion") or rangs.get("harrier") or rangs.get("bm25")
    absente = rang is None or rang > PASSAGES_RELUS
    return Cause.ABSENTE if absente else Cause.MAL_CLASSEE


def _changer_taille(taille: int, pas: int) -> list[dict[str, object]]:
    """Donne la taille voisine, ou rien si elle n'existe pas."""
    place = TAILLES.index(taille) + pas
    return [{"taille": TAILLES[place]}] if 0 <= place < len(TAILLES) else []


def lister_remedes(cause: Cause, base: Configuration) -> list[Configuration]:
    """Donne les remèdes d'une cause, du premier à essayer au dernier.

    Chaque remède change une seule chose dans la configuration de départ. Seul le
    remède « racines » a besoin de la fusion, et l'ajoute si elle manque.
    """
    plus_grand = _changer_taille(base.taille, 1)
    plus_petit = _changer_taille(base.taille, -1)
    titres = {"contexte": Contexte.NOM_ET_TITRES}
    if cause is Cause.COUPEE:
        changements = plus_grand
    elif cause is Cause.TITRE:
        changements = [titres, {"tableaux": Tableaux.ENTETES}, *plus_grand]
    elif cause is Cause.ABSENTE:
        fusion = {"recherche": Recherche.FUSION}
        changements = [fusion, fusion | {"racines": True}, titres, *plus_petit]
    elif base.reranker is Reranker.AUCUN:
        changements = [
            {"reranker": Reranker.QWEN},
            {"reranker": Reranker.BGE},
            *plus_petit,
        ]
    else:
        qwen = base.reranker is Reranker.QWEN
        autre = Reranker.BGE if qwen else Reranker.QWEN
        changements = [{"combine": True}, {"reranker": autre}, *plus_petit]
    remedes = [Configuration(**(base.model_dump() | c)) for c in changements]
    return [remede for remede in remedes if remede != base]


def choisir_remede(
    causes: Counter[Cause], base: Configuration, essayees: set[Configuration]
) -> tuple[Cause, Configuration] | None:
    """Choisit l'essai suivant, ou None s'il ne reste aucun remède.

    À égalité, la cause qui arrive le plus tôt dans le RAG passe en premier : la
    recherche ne peut pas retrouver une réponse déjà coupée.
    """
    ordre = list(Cause)
    for cause in sorted(causes, key=lambda c: (-causes[c], ordre.index(c))):
        for remede in lister_remedes(cause, base):
            if remede not in essayees:
                return cause, remede
    return None


def _noter(fiche: Fiche) -> tuple[int, int]:
    """Donne le score à 1 000 tokens, puis à 500 pour départager."""
    trouvees = fiche.resultats.trouvees
    return trouvees[BUDGET_PRINCIPAL], trouvees[500]


def _mesurer(
    atelier: Atelier, configuration: Configuration, raison: str, base: int | None
) -> Fiche:
    """Reprend un essai déjà fait avec les mêmes données, ou le lance.

    Raises:
        ValueError: Si un contrôle bloquant arrête l'essai.
    """
    for fiche in garder_a_jour(atelier, lire_fiches(atelier.essais)):
        if fiche.configuration == configuration:
            return fiche
    fiche = lancer_essai(atelier, configuration, raison, base)
    if fiche.resultats is None:
        raise ValueError(f"L'essai {fiche.numero} a raté un contrôle : {fiche.arret}")
    return fiche


def suivre_regles(atelier: Atelier) -> Iterator[Tour | Parcours]:
    """Lance les essais choisis par les règles.

    Un essai déjà fait par un autre concurrent est repris sans être relancé, mais il
    compte. Les règles ne regardent jamais un résultat qu'elles n'ont pas demandé.

    Args:
        atelier: Documents, questions et modèles.

    Yields:
        Chaque tour, puis le parcours complet, déjà enregistré.

    Raises:
        ValueError: Si l'objectif n'est pas écrit.
    """
    objectif = lire_objectif(atelier.essais)
    if objectif is None:
        raise ValueError("Écris d'abord l'objectif : ragwright objectif")
    depart = _mesurer(atelier, RECETTE, "Règles : recette de départ", None)
    fiches = [depart]
    tours: list[Tour] = []
    while True:
        # À égalité, max garde le premier essai
        meilleure = max(fiches, key=_noter)
        if _noter(meilleure)[0] >= objectif.trouvees:
            arret = "objectif atteint"
            break
        if len(tours) == objectif.essais:
            arret = f"{objectif.essais} essais faits"
            break
        lignes = lire_questions(atelier.essais, meilleure.numero)
        causes = Counter(cause for x in lignes if (cause := trouver_cause(x)))
        essayees = {fiche.configuration for fiche in fiches}
        choix = choisir_remede(causes, meilleure.configuration, essayees)
        if choix is None:
            arret = "plus aucun remède à essayer"
            break
        cause, configuration = choix
        raison = f"Règles, essai {len(tours) + 1} : {cause} ({causes[cause]} échecs)"
        fiche = _mesurer(atelier, configuration, raison, meilleure.numero)
        fiches.append(fiche)
        tour = Tour(
            base=meilleure.numero,
            causes=dict(causes),
            cause=cause,
            changement=decrire_changement(meilleure.configuration, configuration),
            essai=fiche.numero,
            trouvees=_noter(fiche)[0],
        )
        tours.append(tour)
        yield tour

    parcours = Parcours(
        depart=depart.numero,
        tours=tours,
        arret=arret,
        essai_choisi=meilleure.numero,
        configuration=meilleure.configuration,
    )
    enregistrer_parcours(parcours, atelier.essais)
    yield parcours


def enregistrer_parcours(parcours: Parcours, dossier: Path) -> None:
    """Écrit le parcours des règles à côté des essais."""
    chemin = dossier / FICHIER_REGLES
    texte = parcours.model_dump_json(indent=2) + "\n"
    chemin.write_text(texte, encoding="utf-8", newline="\n")
