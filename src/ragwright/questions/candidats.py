"""Cherche les passages qui pourraient aussi répondre à une question.

Deux recherches se complètent : le même chiffre ailleurs dans les documents, et les
passages proches de la question ou de sa réponse.
"""

import re
from dataclasses import dataclass

from ragwright.decoupage.modele import Contexte, Passage, Strategie, ecrire_passage
from ragwright.decoupage.tableaux import Tableaux
from ragwright.documents.modele import Bloc, Document, SorteBloc
from ragwright.essais.atelier import Atelier, chercher, decouper_tout
from ragwright.essais.modele import Configuration
from ragwright.mesure.methodes import Recherche
from ragwright.questions.modele import Question, Zone
from ragwright.questions.proposer import lire_lignes, lire_phrases

DECOUPAGE = Configuration(
    strategie=Strategie.TITRES,
    taille=256,
    contexte=Contexte.NOM,
    tableaux=Tableaux.ENTETES,
    recherche=Recherche.FUSION,
    racines=True,
)
# Passages gardés pour chaque recherche
PAR_QUESTION = 15
PAR_REPONSE = 10
PAR_CHIFFRE = 10
MOTIF_NOMBRE = re.compile(
    r"\d{1,3}(?:[ \u00a0\u202f]\d{3})+(?:[.,]\d+)?|\d+(?:[.,]\d+)?"
)
MOTIF_ANNEE = re.compile(r"(?:19|20)\d\d")


@dataclass(frozen=True)
class Candidat:
    """Passage à relire, coupé en lignes numérotées.

    Attributes:
        passage: Passage d'origine.
        reperes: Titres et en-têtes qui le couvrent. Ils aident à comprendre.
        lignes: Phrases, éléments de liste et lignes de tableau.
    """

    passage: Passage
    reperes: tuple[Zone, ...]
    lignes: tuple[Zone, ...]


def lire_nombres(texte: str) -> set[str]:
    """Trouve les nombres d'un texte, écrits de la même façon : « 1 631,5 » → 1631,5."""
    return {
        re.sub(r"[ \u00a0\u202f]", "", nombre).replace(".", ",")
        for nombre in MOTIF_NOMBRE.findall(texte)
    }


def choisir_nombres(attendu: str) -> set[str]:
    """Garde les nombres d'une réponse qui sont assez rares pour être cherchés.

    Une année ou un nombre d'un ou deux chiffres se trouve partout.
    """
    return {
        nombre
        for nombre in lire_nombres(attendu)
        if len(nombre) >= 3 and not MOTIF_ANNEE.fullmatch(nombre)
    }


def _lire_unites(document: Document, bloc: Bloc) -> list[Zone]:
    """Coupe un bloc en parties qui ont un sens : phrases ou lignes."""
    if bloc.sorte is SorteBloc.PARAGRAPHE:
        return lire_phrases(document, bloc)
    if bloc.sorte is SorteBloc.TITRE:
        return []
    return [zone for zone in lire_lignes(document, bloc)[bloc.lignes_entete :]]


def preparer_candidat(document: Document, passage: Passage) -> Candidat:
    """Numérote les lignes d'un passage et retrouve ses titres et ses en-têtes."""
    reperes = []
    lignes = []
    for zone in passage.zones:
        for titre in document.trouver_titres(zone.debut):
            fin = document.texte.find("\n", titre.debut)
            reperes.append(Zone(titre.debut, fin if fin > 0 else len(document.texte)))
        for bloc in document.blocs:
            if bloc.fin <= zone.debut or bloc.debut >= zone.fin:
                continue
            if bloc.sorte is SorteBloc.TITRE:
                reperes.append(Zone(bloc.debut, bloc.fin))
            if bloc.lignes_entete:
                reperes += lire_lignes(document, bloc)[: bloc.lignes_entete]
            # Une phrase coupée entre deux passages est montrée en entier
            lignes += [
                unite
                for unite in _lire_unites(document, bloc)
                if unite.debut < zone.fin and zone.debut < unite.fin
            ]
    return Candidat(passage, tuple(sorted(set(reperes))), tuple(sorted(set(lignes))))


def _lister_page(
    documents: dict[str, Document], passages: list[Passage], nom: str, page: int
) -> list[int]:
    """Donne les numéros des passages qui touchent une page."""
    blocs = [
        bloc
        for bloc in documents[nom].blocs
        if bloc.page is not None and bloc.page <= page <= (bloc.page_fin or bloc.page)
    ]
    return [
        k
        for k, passage in enumerate(passages)
        if passage.document == nom
        and any(
            bloc.debut < zone.fin and zone.debut < bloc.fin
            for zone in passage.zones
            for bloc in blocs
        )
    ]


def chercher_candidats(
    atelier: Atelier,
    questions: list[tuple[Question, str]],
    pages: list[tuple[str, int]] | None = None,
) -> list[list[Candidat]]:
    """Trouve les passages à relire pour chaque question.

    Args:
        atelier: Documents et modèles.
        questions: Questions, avec leur réponse attendue.
        pages: Pour chaque question, document et page où une personne a lu la
            réponse. Tous leurs passages sont gardés, en premier.

    Returns:
        Pour chaque question, ses candidats, sans doublon.
    """
    vue = atelier.preparer_vue(DECOUPAGE.tableaux)
    passages = [
        passage
        for liste in decouper_tout(atelier, vue, DECOUPAGE).values()
        for passage in liste
    ]
    candidats = [preparer_candidat(vue.documents[p.document], p) for p in passages]
    textes = [ecrire_passage(vue.documents[p.document], p).texte for p in passages]
    nombres = [lire_nombres(texte) for texte in textes]
    n = len(questions)
    classements, _ = chercher(
        atelier,
        DECOUPAGE,
        textes,
        [q.texte for q, _ in questions] + [f"{q.texte} {a}" for q, a in questions],
        {},
    )
    resultats = []
    for i, (_, attendu) in enumerate(questions):
        par_question = [numero for numero, _ in classements[i]]
        par_reponse = [numero for numero, _ in classements[n + i]]
        cherches = choisir_nombres(attendu)
        memes = [k for k in par_reponse if cherches & nombres[k]]
        choisis = dict.fromkeys(
            (_lister_page(vue.documents, passages, *pages[i]) if pages else [])
            + memes[:PAR_CHIFFRE]
            + par_question[:PAR_QUESTION]
            + par_reponse[:PAR_REPONSE]
        )
        resultats.append([candidats[k] for k in choisis if candidats[k].lignes])
    return resultats
