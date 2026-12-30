"""Second calcul des résultats, écrit autrement que le premier.

Le premier calcul compare des positions. Celui-ci recolle les textes lus, coupe à
la limite et cherche la réponse mot pour mot, comme on le ferait à la main. Si les
deux ne sont pas d'accord, l'un des deux a une erreur.

Il peut se tromper quand la même phrase est écrite à plusieurs endroits d'un
document : chaque désaccord est donc à regarder, sans conclure trop vite.
"""

from collections.abc import Callable

from ragwright.decoupage.modele import SEPARATEUR
from ragwright.documents.modele import Document
from ragwright.essais.modele import FicheQuestion, PassageNote
from ragwright.mesure.mesurer import BUDGET_PRINCIPAL
from ragwright.questions.modele import Question


def _recoller(document: Document, note: PassageNote) -> str:
    """Réécrit un passage à partir de sa fiche."""
    titres = [document.texte[a:b].strip("#+ ").rstrip(" :") for a, b in note.contextes]
    entete = " > ".join([document.nom, *titres])
    zones = [document.texte[a:b] for a, b in note.zones]
    if note.entetes:
        zones[0] = "\n".join(
            [*(document.texte[a:b] for a, b in note.entetes), zones[0]]
        )
    return SEPARATEUR.join([entete, *zones])


def retrouver_reponse(
    question: Question,
    fiche: FicheQuestion,
    documents: dict[str, Document],
    tokeniseur: Callable[[str], list[int]],
) -> bool:
    """Cherche la réponse mot pour mot dans les textes lus.

    Args:
        question: Question avec ses preuves.
        fiche: Résultat enregistré pour cette question.
        documents: Documents, rangés par identifiant.
        tokeniseur: Donne le début de chaque token d'un texte.

    Returns:
        Vrai si un même passage contient la réponse et tout ce qui est nécessaire
        pour la comprendre, avant la limite de tokens.
    """
    reste = BUDGET_PRINCIPAL
    for note in fiche.lus:
        document = documents[note.document]
        texte = _recoller(document, note)
        debuts = tokeniseur(texte)
        if len(debuts) > reste:
            texte = texte[: debuts[reste]]
        for preuve in question.preuves:
            zones = (preuve.reponse, *preuve.contextes)
            phrases = [document.texte[z.debut : z.fin] for z in zones]
            if preuve.document == note.document and all(p in texte for p in phrases):
                return True
        reste -= len(debuts)
        if reste <= 0:
            break
    return False
