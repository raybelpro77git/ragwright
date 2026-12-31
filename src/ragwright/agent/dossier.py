"""Prépare ce que le LLM lit : les documents en bref, les essais et les échecs.

Le code compte et rassemble. Le LLM ne lit que des textes déjà choisis, et jamais un
essai demandé par un autre concurrent.
"""

import statistics
from dataclasses import dataclass

from ragwright.agent.modele import Tour
from ragwright.decoupage.modele import Passage, ecrire_passage, lire_zone
from ragwright.decoupage.tableaux import Tableaux
from ragwright.documents.modele import Document, SorteBloc
from ragwright.essais.atelier import Atelier, Vue
from ragwright.essais.fichiers import lire_questions
from ragwright.essais.modele import Fiche, FicheQuestion, Objectif, PassageNote
from ragwright.mesure.mesurer import Etat
from ragwright.questions.modele import Question, Zone

ETATS = {
    Etat.TROP_LOIN: "le bon passage existe, mais il est lu trop tard",
    Etat.TITRE_PERDU: "la réponse est dans un passage, sans ce qu'il faut pour la "
    "comprendre",
    Etat.REPONSE_COUPEE: "aucun passage ne contient toute la réponse",
}


@dataclass(frozen=True)
class Histoire:
    """Essais que l'agent connaît : la recette, puis ceux qu'il a demandés.

    Attributes:
        fiches: Fiches, dans l'ordre. L'agent les voit numérotées à partir de 0.
        tours: Passages dans la boucle déjà finis.
        objectif: Objectif à atteindre.
    """

    fiches: list[Fiche]
    tours: list[Tour]
    objectif: Objectif


def lister_ratees(atelier: Atelier, fiche: Fiche) -> list[FicheQuestion]:
    """Donne les questions ratées d'un essai."""
    lignes = lire_questions(atelier.essais, fiche.numero)
    return [ligne for ligne in lignes if ligne.etat is not Etat.TROUVEE]


def decrire_documents(vue: Vue) -> str:
    """Résume la forme de chaque document : sections, tableaux et longueurs."""
    lignes = [
        "| Document | Pages | Tokens | Titres | Tokens par section (médiane) | "
        "Tableaux | Tableaux de plus de 256 tokens | Plus de 512 |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for nom, document in vue.documents.items():
        jetons = vue.jetons[nom]
        bornes = [t.debut for t in document.titres] + [len(document.texte)]
        sections = [
            jetons.compter(Zone(debut, fin))
            for debut, fin in zip(bornes, bornes[1:], strict=False)
        ]
        tableaux = [
            jetons.compter(Zone(bloc.debut, bloc.fin))
            for bloc in document.blocs
            if bloc.sorte is SorteBloc.TABLEAU
        ]
        cases = [
            document.nom,
            document.blocs[-1].page_fin or "?",
            len(jetons.debuts),
            len(document.titres),
            round(statistics.median(sections)) if sections else 0,
            len(tableaux),
            sum(tokens > 256 for tokens in tableaux),
            sum(tokens > 512 for tokens in tableaux),
        ]
        lignes.append("| " + " | ".join(map(str, cases)) + " |")
    return "\n".join(lignes)


def _decrire_essai(numero: int, fiche: Fiche, ratees: list[FicheQuestion]) -> str:
    """Donne les réglages et les résultats d'un essai."""
    resultats = fiche.resultats
    reglages = ", ".join(
        f"{nom}={valeur}"
        for nom, valeur in fiche.configuration.model_dump().items()
        # La boucle ne règle pas la consigne : elle ne la voit que si elle a changé
        if nom != "consigne" or valeur
    )
    trouvees = ", ".join(
        f"{nombre} à {budget} tokens" for budget, nombre in resultats.trouvees.items()
    )
    return (
        f"## Essai {numero}{' (recette de départ)' if numero == 0 else ''}\n\n"
        f"- Réglages : {reglages}\n"
        f"- {fiche.passages} passages\n"
        f"- Questions trouvées sur {resultats.questions} : {trouvees}\n"
        f"- Questions ratées : {', '.join(r.question for r in ratees)}"
    )


def _decrire_tour(tour: Tour) -> str:
    """Rappelle ce que l'agent avait proposé, et ce qu'une personne a répondu."""
    proposition = tour.analyse.proposition
    if proposition is None:
        return ""
    texte = (
        f"\n- Ta raison : {proposition.raison}"
        f"\n- Effet que tu attendais : {proposition.sens}. {proposition.effet_attendu}"
    )
    if tour.remarque:
        texte += f"\n- Proposition refusée par une personne : {tour.remarque}"
    return texte


def ecrire_note(note: PassageNote, documents: dict[str, Document]) -> str:
    """Réécrit un passage comme il a été lu, à partir de ses positions."""

    def convertir(positions: list[tuple[int, int]]) -> tuple[Zone, ...]:
        return tuple(Zone(debut, fin) for debut, fin in positions)

    passage = Passage(
        note.document,
        convertir(note.zones),
        convertir(note.contextes),
        convertir(note.entetes),
    )
    return ecrire_passage(documents[note.document], passage).texte


def _decrire_passage(note: PassageNote, documents: dict[str, Document]) -> str:
    """Donne la place d'un passage à chaque étape, puis son texte."""
    # Avec harrier seul, la fiche ne note que la place finale
    rangs = ", ".join(f"{nom} {rang}" for nom, rang in note.rangs.items())
    tete = f"Place {note.place}, {note.tokens} tokens" + (f" ({rangs})" * bool(rangs))
    return f"{tete}\n<passage>\n{ecrire_note(note, documents)}\n</passage>"


def decrire_echec(ligne: FicheQuestion, question: Question, vue: Vue) -> str:
    """Montre une question ratée avec les passages lus et le bon passage."""
    preuves = []
    for preuve in question.preuves:
        document = vue.documents[preuve.document]
        texte = f"- {document.nom} : « {lire_zone(document, preuve.reponse)} »"
        contextes = [lire_zone(document, zone) for zone in preuve.contextes]
        if contextes:
            texte += " ; il faut aussi : « " + " » et « ".join(contextes) + " »"
        preuves.append(texte)
    lus = "\n\n".join(_decrire_passage(note, vue.documents) for note in ligne.lus)
    parties = [
        f"## {ligne.question} : {question.texte}",
        f"Échec : {ETATS[ligne.etat]}.",
        "Réponses acceptées, une seule suffit :\n" + "\n".join(preuves),
        f"### Passages lus\n\n{lus}",
    ]
    if ligne.meilleur.place not in {note.place for note in ligne.lus}:
        meilleur = _decrire_passage(ligne.meilleur, vue.documents)
        parties.append(f"### Le passage le plus utile, non lu\n\n{meilleur}")
    return "\n\n".join(parties)


def ecrire_dossier(
    atelier: Atelier, histoire: Histoire, lue: Fiche, proposer: bool
) -> str:
    """Écrit le message complet envoyé au LLM.

    Args:
        atelier: Documents et questions de travail.
        histoire: Essais connus de l'agent.
        lue: Essai dont il doit expliquer les échecs.
        proposer: Faux pour le bilan final : l'agent explique sans rien proposer.
    """
    numeros = {fiche.numero: i for i, fiche in enumerate(histoire.fiches)}
    essais = []
    for i, fiche in enumerate(histoire.fiches):
        texte = _decrire_essai(i, fiche, lister_ratees(atelier, fiche))
        for tour in histoire.tours:
            if tour.essai == fiche.numero:
                texte += _decrire_tour(tour)
        essais.append(texte)
    refus = [
        "- Réglages refusés : "
        f"{tour.analyse.proposition.reglages.model_dump(mode='json')}"
        f"{_decrire_tour(tour)}"
        for tour in histoire.tours
        if tour.remarque
    ]

    vue = atelier.preparer_vue(lue.configuration.tableaux, lue.configuration.niveaux)
    questions = {question.identifiant: question for question in vue.questions}
    echecs = [
        decrire_echec(ligne, questions[ligne.question], vue)
        for ligne in lister_ratees(atelier, lue)
    ]
    faits = len(histoire.fiches) - 1
    objectif = histoire.objectif
    demande = (
        f"Explique chaque échec de l'essai {numeros[lue.numero]}, puis propose "
        "l'essai suivant."
        if proposer
        else f"C'est la fin : l'essai {numeros[lue.numero]} est gardé. Explique chacun "
        "de ses échecs. Mets `proposition` à null et résume dans `raison_arret` ce "
        "qui limite encore ce réglage."
    )
    parties = [
        f"# Objectif\n\nTrouver {objectif.trouvees} questions à 1 000 tokens lus, en "
        f"{objectif.essais} essais au maximum. Essais déjà faits : {faits}.",
        "# Documents\n\n" + decrire_documents(atelier.preparer_vue(Tableaux.TEL_QUEL)),
        "# Essais déjà faits\n\n" + "\n\n".join(essais),
        *(["# Propositions refusées\n\n" + "\n".join(refus)] if refus else []),
        f"# Échecs de l'essai {numeros[lue.numero]}\n\n" + "\n\n".join(echecs),
        f"# Ce que tu dois faire\n\n{demande}",
    ]
    return "\n\n".join(parties)
