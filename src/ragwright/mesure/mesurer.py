"""Mesure d'un découpage : la preuve est-elle lue avant la limite de tokens ?"""

from bisect import bisect_left
from dataclasses import dataclass, replace
from enum import StrEnum

from ragwright.decoupage.modele import Passage, PassageEcrit, nettoyer_titre
from ragwright.documents.modele import Document
from ragwright.questions.modele import Preuve, Question, Zone

BUDGETS = (500, 1000, 2000)
BUDGET_PRINCIPAL = 1000

# À augmenter dès que la règle change : les anciens essais ne sont plus comparés
# aux nouveaux.
#   1 : première version
#   2 : les marques d'un titre (« ## ») ne font plus partie de la preuve
VERSION_MESURE = 2


class Etat(StrEnum):
    """Résultat d'une question, à 1 000 tokens lus."""

    TROUVEE = "trouvee"
    TROP_LOIN = "trop_loin"
    TITRE_PERDU = "titre_perdu"
    REPONSE_COUPEE = "reponse_coupee"


@dataclass(frozen=True)
class PassageIndexe:
    """Passage prêt à être mesuré.

    Attributes:
        passage: Positions du passage dans son document.
        ecrit: Texte lu par le modèle.
        debuts: Début de chaque token de ce texte.
        nouveaux: Tokens qui n'ont pas encore été lus, si une partie de ce texte l'a
            déjà été. None si tout est nouveau.
    """

    passage: Passage
    ecrit: PassageEcrit
    debuts: list[int]
    nouveaux: int | None = None

    @property
    def cout(self) -> int:
        """Nombre de tokens que ce texte ajoute à la lecture."""
        return len(self.debuts) if self.nouveaux is None else self.nouveaux


@dataclass(frozen=True)
class ResultatQuestion:
    """Résultat d'une question pour un essai.

    Attributes:
        question: Identifiant de la question.
        etat: Résultat à 1 000 tokens lus.
        place: Place du premier passage avec la preuve entière, à partir de 1.
        tokens: Tokens à lire pour avoir la preuve entière, ou None.
        tokens_sans_titres: Pareil, en demandant seulement la réponse.
        lus: Numéros des passages lus avant la limite, dans l'ordre.
        meilleur: Numéro du passage à montrer si la question est ratée : le
            premier avec la preuve, sinon celui qui a le plus de la réponse.
        place_meilleur: Place de ce passage.
    """

    question: str
    etat: Etat
    place: int | None
    tokens: int | None
    tokens_sans_titres: int | None
    lus: tuple[int, ...]
    meilleur: int
    place_meilleur: int


def nettoyer_preuves(question: Question, documents: dict[str, Document]) -> Question:
    """Retire les marques de titre des preuves d'une question.

    Un passage peut commencer juste après « ## » : il ne lui manque alors aucun
    mot, et la preuve doit être acceptée.

    Args:
        question: Question avec ses preuves relues.
        documents: Documents cités, rangés par identifiant.
    """
    preuves = []
    for preuve in question.preuves:
        document = documents[preuve.document]
        preuves.append(
            Preuve(
                document=preuve.document,
                reponse=nettoyer_titre(document, preuve.reponse),
                contextes=tuple(nettoyer_titre(document, z) for z in preuve.contextes),
            )
        )
    return replace(question, preuves=tuple(preuves))


def _trouver_fin(ecrit: PassageEcrit, zone: Zone) -> int | None:
    """Donne la fin d'une zone dans le texte écrit, ou None si elle est coupée."""
    fins = [
        place + zone.fin - copiee.debut
        for copiee, place in ecrit.places
        if copiee.debut <= zone.debut and zone.fin <= copiee.fin
    ]
    return min(fins, default=None)


def contient_preuve(ecrit: PassageEcrit, preuves: tuple[Preuve, ...], fin: int) -> bool:
    """Dit si une preuve entière, avec ses contextes, est lue avant une position.

    Args:
        ecrit: Passage, comme le modèle le lit.
        preuves: Preuves du même document que le passage.
        fin: Position où la lecture s'arrête dans ce texte.
    """
    for preuve in preuves:
        fins = [_trouver_fin(ecrit, z) for z in (preuve.reponse, *preuve.contextes)]
        if None not in fins and max(fins) <= fin:
            return True
    return False


def _compter_tokens(indexe: PassageIndexe, zones: tuple[Zone, ...]) -> int | None:
    """Compte les tokens à lire dans un passage pour avoir toutes les zones."""
    fins = [_trouver_fin(indexe.ecrit, zone) for zone in zones]
    if None in fins:
        return None
    if indexe.nouveaux is not None:
        # Le texte en plus peut être avant ou après : il faut l'avoir lu en entier
        return indexe.nouveaux
    # Le token qui contient le dernier caractère doit être lu
    return bisect_left(indexe.debuts, max(fins))


def _lire_preuves(
    indexe: PassageIndexe, preuves: tuple[Preuve, ...], avec_contextes: bool
) -> int | None:
    """Compte les tokens à lire pour la première preuve entière du passage."""
    couts = []
    for preuve in preuves:
        if preuve.document != indexe.passage.document:
            continue
        zones = (preuve.reponse, *(preuve.contextes if avec_contextes else ()))
        cout = _compter_tokens(indexe, zones)
        if cout is not None:
            couts.append(cout)
    return min(couts, default=None)


def _mesurer_part(indexe: PassageIndexe, preuves: tuple[Preuve, ...]) -> float:
    """Donne la plus grande part de réponse contenue dans un passage."""
    return max(
        (
            max(0, min(zone.fin, p.reponse.fin) - max(zone.debut, p.reponse.debut))
            / (p.reponse.fin - p.reponse.debut)
            for p in preuves
            if p.document == indexe.passage.document
            for zone, _ in indexe.ecrit.places
        ),
        default=0.0,
    )


def _lister_lus(
    passages: list[PassageIndexe], classement: list[tuple[int, float]]
) -> tuple[int, ...]:
    """Liste les passages lus avant la limite. Le dernier peut être coupé."""
    lus = []
    total = 0
    for numero, _ in classement:
        if total >= BUDGET_PRINCIPAL:
            break
        lus.append(numero)
        total += passages[numero].cout
    return tuple(lus)


def mesurer_question(
    question: Question,
    passages: list[PassageIndexe],
    classement: list[tuple[int, float]],
) -> ResultatQuestion:
    """Lit les passages dans l'ordre du classement et cherche la preuve.

    Args:
        question: Question posée.
        passages: Tous les passages de l'essai.
        classement: Numéro et score des passages, du plus proche au plus loin.

    Returns:
        L'état de la question et ce qui permet de l'expliquer.
    """
    place = tokens = tokens_sans_titres = place_reponse = None
    numero_reponse = -1
    deja_lus = 0
    for rang, (numero, _) in enumerate(classement, start=1):
        indexe = passages[numero]
        if tokens_sans_titres is None:
            cout = _lire_preuves(indexe, question.preuves, avec_contextes=False)
            if cout is not None:
                tokens_sans_titres = deja_lus + cout
                place_reponse, numero_reponse = rang, numero
        cout = _lire_preuves(indexe, question.preuves, avec_contextes=True)
        if cout is not None:
            place, tokens = rang, deja_lus + cout
            break
        deja_lus += indexe.cout

    if tokens is not None:
        etat = Etat.TROUVEE if tokens <= BUDGET_PRINCIPAL else Etat.TROP_LOIN
        meilleur, place_meilleur = classement[place - 1][0], place
    elif tokens_sans_titres is not None:
        etat = Etat.TITRE_PERDU
        meilleur, place_meilleur = numero_reponse, place_reponse
    else:
        etat = Etat.REPONSE_COUPEE
        parts = [_mesurer_part(passages[n], question.preuves) for n, _ in classement]
        place_meilleur = parts.index(max(parts)) + 1
        meilleur = classement[place_meilleur - 1][0]

    return ResultatQuestion(
        question=question.identifiant,
        etat=etat,
        place=place,
        tokens=tokens,
        tokens_sans_titres=tokens_sans_titres,
        lus=_lister_lus(passages, classement),
        meilleur=meilleur,
        place_meilleur=place_meilleur,
    )
