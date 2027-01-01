"""Prépare l'écran Questions : ce qui a été lu, et ce qui a manqué.

Seules les questions de travail passent ici. Un corpus ne connaît pas ses questions
cachées : elles ne peuvent pas être montrées par erreur.
"""

import json
from functools import lru_cache
from pathlib import Path
from typing import Literal

from ragwright.carte.creer import garder_comparables
from ragwright.decoupage.modele import (
    Passage,
    PassageEcrit,
    ecrire_passage,
    lire_zone,
)
from ragwright.documents.modele import Document
from ragwright.essais.atelier import Atelier, Vue, garder_a_jour, ouvrir_atelier
from ragwright.essais.corpus import DOSSIER_PDF, Corpus
from ragwright.essais.fichiers import lire_fiches, lire_questions
from ragwright.essais.modele import Fiche, FicheQuestion, Modele, PassageNote
from ragwright.interface.journaux import lire_journaux, lister_essais, renumeroter
from ragwright.mesure.mesurer import BUDGET_PRINCIPAL, Etat
from ragwright.questions.modele import Preuve, Question, Zone
from ragwright.questions.validation import dessiner, trouver_suites

LONGUEUR_TITRE = 90


class LigneQuestion(Modele):
    """Une question dans la liste, avec son résultat pour un essai."""

    id: str
    texte: str
    etat: Etat


class Morceau(Modele):
    """Partie d'un texte lu : rien de spécial, la réponse, ou ce qu'il lui faut."""

    texte: str
    sorte: Literal["texte", "reponse", "contexte"]


class PassageLu(Modele):
    """Un passage, comme le modèle le lit.

    Attributes:
        place: Place dans le classement final.
        titre: Première ligne utile du passage.
        document: Nom du document.
        tokens: Tokens que ce passage ajoute à la lecture.
        gardes: Tokens lus avant la limite. 0 si le passage n'est pas lu.
        rangs: Place à chaque étape de la recherche.
        morceaux: Texte complet, coupé là où une preuve commence ou finit.
        reponse: Vrai si toute la réponse d'une preuve est dans ce passage.
    """

    place: int
    titre: str
    document: str
    tokens: int
    gardes: int
    rangs: dict[str, int]
    morceaux: list[Morceau]
    reponse: bool


class Element(Modele):
    """Un texte nécessaire pour comprendre la réponse.

    Attributes:
        texte: Titre, phrase d'annonce ou en-tête.
        present: Vrai s'il est dans le même passage que la réponse.
        lu_dans: Places des autres passages lus qui le contiennent.
    """

    texte: str
    present: bool
    lu_dans: list[int]


class PreuveMontree(Modele):
    """Un endroit du document qui suffit pour répondre."""

    document: str
    reponse: str
    elements: list[Element]


class Explication(Modele):
    """Cause d'un échec, avec les mots de l'agent."""

    lancement: str
    origine: str
    texte: str


class DetailQuestion(Modele):
    """Tout ce qu'il faut pour comprendre le résultat d'une question.

    Attributes:
        attendu: Réponse attendue, ou vide si elle n'a pas été écrite.
        place: Place du bon passage complet, ou None s'il n'existe pas.
        tokens: Tokens à lire pour l'avoir, ou None.
        limite: Nombre de tokens lus au maximum.
        lus: Passages lus, dans l'ordre. Le dernier peut être coupé.
        non_lu: Meilleur passage, s'il n'a pas été lu.
        meilleur: Place du meilleur passage : celui que la mesure a retenu.
        preuves: Endroits acceptés. Un seul suffit.
        choisie: Place, dans « preuves », de celle qui explique le mieux le résultat.
        explications: Ce que l'agent en a dit, une par lancement.
        pdf: Vrai si la page du PDF peut être montrée.
        documents: Nombre de documents où l'on cherche.
    """

    id: str
    texte: str
    attendu: str
    etat: Etat
    place: int | None
    tokens: int | None
    limite: int
    lus: list[PassageLu]
    non_lu: PassageLu | None
    meilleur: int
    preuves: list[PreuveMontree]
    choisie: int
    explications: list[Explication]
    pdf: bool
    documents: int


class PageMontree(Modele):
    """Image d'une page, avec la preuve surlignée si elle a été située."""

    page: int
    image: str
    situee: bool


@lru_cache(maxsize=8)
def _ouvrir(racine: Path, corpus: Corpus, _modifie: int) -> Atelier:
    """Lit les documents une seule fois, tant que les questions ne changent pas.

    Rien n'est mesuré ici : le tokeniseur et le modèle ne servent pas.
    """
    return ouvrir_atelier(racine, lambda _: [], None, corpus)


def ouvrir_documents(racine: Path, corpus: Corpus) -> Atelier:
    """Donne les documents et les questions de travail d'un corpus.

    Raises:
        FileNotFoundError: Si les documents ne sont pas sur cet ordinateur.
    """
    modifie = (racine / corpus.questions).stat().st_mtime_ns
    return _ouvrir(racine, corpus, modifie)


def trouver_fiche(atelier: Atelier, numero: int) -> Fiche:
    """Donne un essai dont les positions sont encore valables.

    Raises:
        KeyError: Si l'essai n'existe pas ou n'est pas comparable aux autres.
        ValueError: Si les documents ou les questions ont changé depuis.
    """
    fiches = {f.numero: f for f in garder_comparables(lire_fiches(atelier.essais))}
    fiche = fiches[numero]
    if not garder_a_jour(atelier, [fiche]):
        raise ValueError(
            f"Les documents ou les questions ont changé depuis l'essai {numero} : "
            "ses passages ne peuvent plus être montrés"
        )
    return fiche


def lister_questions(atelier: Atelier, fiche: Fiche) -> list[LigneQuestion]:
    """Donne les questions d'un essai, dans l'ordre de leur fichier."""
    lignes = {ligne.question: ligne for ligne in _lire(atelier, fiche)}
    return [
        LigneQuestion(
            id=question.identifiant,
            texte=question.texte,
            etat=lignes[question.identifiant].etat,
        )
        for question in atelier.questions
    ]


def _lire(atelier: Atelier, fiche: Fiche) -> list[FicheQuestion]:
    """Lit le résultat de chaque question d'un essai."""
    return lire_questions(atelier.essais, fiche.numero)


def _ecrire(note: PassageNote, vue: Vue) -> PassageEcrit:
    """Réécrit un passage comme le modèle l'a lu, à partir de ses positions."""

    def convertir(positions: list[tuple[int, int]]) -> tuple[Zone, ...]:
        return tuple(Zone(debut, fin) for debut, fin in positions)

    passage = Passage(
        note.document,
        convertir(note.zones),
        convertir(note.contextes),
        convertir(note.entetes),
    )
    return ecrire_passage(vue.documents[note.document], passage)


def _contient(ecrit: PassageEcrit, zone: Zone) -> bool:
    """Dit si une zone est entière dans un passage, comme pour la mesure."""
    return any(
        copiee.debut <= zone.debut and zone.fin <= copiee.fin
        for copiee, _ in ecrit.places
    )


def _colorier(
    ecrit: PassageEcrit, document: Document, preuves: tuple[Preuve, ...]
) -> list[Morceau]:
    """Coupe le texte d'un passage là où une preuve commence ou finit.

    Une réponse à moitié présente est aussi montrée : c'est ce qui explique une
    réponse coupée.
    """
    sortes = ["texte"] * len(ecrit.texte)
    zones = []
    for preuve in preuves:
        if preuve.document == document.identifiant:
            suites = trouver_suites(document.texte, preuve)
            for zone, suite in zip(preuve.contextes, suites, strict=True):
                zones.append(("reponse" if suite else "contexte", zone))
            zones.append(("reponse", preuve.reponse))
    # La réponse passe après : elle gagne si deux zones se touchent
    for sorte, zone in sorted(zones, key=lambda paire: paire[0] == "reponse"):
        for copiee, place in ecrit.places:
            debut = max(zone.debut, copiee.debut) - copiee.debut + place
            fin = min(zone.fin, copiee.fin) - copiee.debut + place
            for position in range(max(debut, 0), fin):
                sortes[position] = sorte
    morceaux = []
    debut = 0
    for position in range(1, len(sortes) + 1):
        if position == len(sortes) or sortes[position] != sortes[debut]:
            texte = ecrit.texte[debut:position]
            morceaux.append(Morceau(texte=texte, sorte=sortes[debut]))
            debut = position
    return morceaux


def _nommer_passage(note: PassageNote, document: Document) -> str:
    """Donne la première ligne d'un passage, ou le titre écrit devant.

    Le titre vient toujours du passage lui-même. Aller chercher celui du document
    cacherait justement le problème d'un titre perdu.
    """
    texte = lire_zone(document, Zone(*note.zones[0])).strip()
    if not texte.startswith("#") and note.contextes:
        texte = lire_zone(document, Zone(*note.contextes[-1])).strip()
    ligne = texte.split("\n")[0].strip("#|■- ")
    return ligne if len(ligne) <= LONGUEUR_TITRE else ligne[:LONGUEUR_TITRE] + "…"


def _lire_rangs(note: PassageNote) -> dict[str, int]:
    """Donne la place d'un passage à chaque étape, la recherche par le sens d'abord.

    Les fiches notent « harrier » pour lui et « sens » pour les autres modèles : la
    page n'a besoin que d'un nom.
    """
    if not note.rangs:
        # Avec harrier seul, la fiche ne note que la place finale : c'est la sienne
        return {"sens": note.place}
    return {
        "sens" if nom == "harrier" else nom: rang for nom, rang in note.rangs.items()
    }


def _preparer_passage(
    note: PassageNote, gardes: int, question: Question, vue: Vue
) -> PassageLu:
    """Prépare un passage, avec ses couleurs."""
    ecrit = _ecrire(note, vue)
    document = vue.documents[note.document]
    return PassageLu(
        place=note.place,
        titre=_nommer_passage(note, document),
        document=document.nom,
        tokens=note.tokens,
        gardes=gardes,
        rangs=_lire_rangs(note),
        morceaux=_colorier(ecrit, document, question.preuves),
        reponse=any(
            preuve.document == note.document and _contient(ecrit, preuve.reponse)
            for preuve in question.preuves
        ),
    )


def _comparer_preuve(preuve: Preuve, ligne: FicheQuestion, vue: Vue) -> list[Element]:
    """Dit où est chaque texte nécessaire : avec la réponse, ailleurs, ou nulle part."""

    def est_dans(note: PassageNote, zone: Zone) -> bool:
        return note.document == preuve.document and _contient(_ecrire(note, vue), zone)

    document = vue.documents[preuve.document]
    autres = [note for note in ligne.lus if note.place != ligne.meilleur.place]
    suites = trouver_suites(document.texte, preuve)
    elements = [
        (
            suite,
            Element(
                texte=lire_zone(document, zone),
                present=est_dans(ligne.meilleur, zone),
                lu_dans=[note.place for note in autres if est_dans(note, zone)],
            ),
        )
        for zone, suite in zip(preuve.contextes, suites, strict=True)
    ]
    # La suite d'une liste fait partie de la réponse : elle ne compte à part que si
    # le découpage l'en a séparée
    return [e for suite, e in elements if not (suite and e.present)]


def _lire_reponse(document: Document, preuve: Preuve) -> str:
    """Donne la réponse avec ses lignes suivantes, d'un seul tenant."""
    suites = trouver_suites(document.texte, preuve)
    fins = [z.fin for z, s in zip(preuve.contextes, suites, strict=True) if s]
    fin = max(fins, default=preuve.reponse.fin)
    return lire_zone(document, Zone(preuve.reponse.debut, fin))


def _choisir_preuve(
    question: Question, preuves: list[PreuveMontree], ligne: FicheQuestion, vue: Vue
) -> int:
    """Choisit la preuve qui explique le mieux le résultat.

    C'est celle dont la réponse est dans le meilleur passage. S'il y en a plusieurs,
    c'est celle à qui il manque le moins de texte.
    """
    ecrit = _ecrire(ligne.meilleur, vue)

    def noter(rang: int) -> tuple[bool, int]:
        preuve = question.preuves[rang]
        absente = preuve.document != ligne.meilleur.document or not _contient(
            ecrit, preuve.reponse
        )
        return absente, sum(not e.present for e in preuves[rang].elements)

    return min(range(len(preuves)), key=noter)


def _lire_explications(
    atelier: Atelier, numero: int, question: str
) -> list[Explication]:
    """Retrouve ce que l'agent a dit d'un échec, une fois par lancement."""
    explications = []
    for journal in lire_journaux(atelier.essais):
        trouvees = [
            explication
            for tour in journal.tours
            if tour.essai_lu == numero
            for explication in tour.analyse.explications
            if explication.question == question
        ]
        if trouvees:
            # L'agent relit l'essai choisi à la fin : sa dernière analyse compte
            derniere = trouvees[-1]
            texte = renumeroter(derniere.explication, lister_essais(journal))
            explications.append(
                Explication(
                    lancement=journal.nom, origine=derniere.origine, texte=texte
                )
            )
    return explications


def _lire_attendu(atelier: Atelier, question: str) -> str:
    """Lit la réponse attendue. Celle des notices n'a pas été écrite."""
    chemin = atelier.racine / atelier.corpus.questions
    for ligne in chemin.read_text(encoding="utf-8").splitlines():
        fiche = json.loads(ligne)
        if fiche["id"] == question:
            return fiche.get("attendu", "")
    return ""


def _trouver_pdf(atelier: Atelier, preuve: Preuve) -> Path:
    """Donne le chemin du PDF d'une preuve, qu'il existe ou non."""
    return atelier.racine / DOSSIER_PDF / f"{preuve.document}.pdf"


def preparer_question(
    atelier: Atelier, fiche: Fiche, identifiant: str
) -> DetailQuestion:
    """Rassemble ce qui explique le résultat d'une question.

    Raises:
        KeyError: Si la question n'existe pas.
    """
    # Les positions d'un essai valent pour ses documents : les lignes des tableaux
    # peuvent y être réécrites
    vue = atelier.preparer_vue(fiche.configuration.tableaux)
    question = {q.identifiant: q for q in vue.questions}[identifiant]
    ligne = {x.question: x for x in _lire(atelier, fiche)}[identifiant]

    lus = []
    reste = BUDGET_PRINCIPAL
    for note in ligne.lus:
        gardes = min(note.tokens, max(reste, 0))
        lus.append(_preparer_passage(note, gardes, question, vue))
        reste -= note.tokens
    non_lu = None
    if ligne.meilleur.place not in {note.place for note in ligne.lus}:
        non_lu = _preparer_passage(ligne.meilleur, 0, question, vue)

    preuves = []
    for preuve in question.preuves:
        document = vue.documents[preuve.document]
        preuves.append(
            PreuveMontree(
                document=document.nom,
                reponse=_lire_reponse(document, preuve),
                elements=_comparer_preuve(preuve, ligne, vue),
            )
        )
    return DetailQuestion(
        id=identifiant,
        texte=question.texte,
        attendu=_lire_attendu(atelier, identifiant),
        etat=ligne.etat,
        place=ligne.place,
        tokens=ligne.tokens,
        limite=BUDGET_PRINCIPAL,
        lus=lus,
        non_lu=non_lu,
        meilleur=ligne.meilleur.place,
        preuves=preuves,
        choisie=_choisir_preuve(question, preuves, ligne, vue),
        explications=_lire_explications(atelier, fiche.numero, identifiant),
        pdf=all(_trouver_pdf(atelier, preuve).exists() for preuve in question.preuves),
        documents=len(atelier.documents),
    )


@lru_cache(maxsize=64)
def dessiner_pages(
    chemin: Path, document: Document, preuve: Preuve
) -> list[PageMontree]:
    """Garde les dernières pages dessinées : revenir en arrière est immédiat."""
    return [PageMontree(**image) for image in dessiner(chemin, document, preuve)]


def montrer_pages(atelier: Atelier, identifiant: str, rang: int) -> list[PageMontree]:
    """Dessine les pages d'une preuve, surlignées.

    Raises:
        KeyError: Si la question ou la preuve n'existe pas.
        FileNotFoundError: Si le PDF n'est pas sur cet ordinateur.
    """
    question = {q.identifiant: q for q in atelier.questions}[identifiant]
    if not 0 <= rang < len(question.preuves):
        raise KeyError(rang)
    preuve = question.preuves[rang]
    chemin = _trouver_pdf(atelier, preuve)
    if not chemin.exists():
        raise FileNotFoundError(f"{chemin.name} n'est pas sur cet ordinateur")
    return dessiner_pages(chemin, atelier.documents[preuve.document], preuve)
