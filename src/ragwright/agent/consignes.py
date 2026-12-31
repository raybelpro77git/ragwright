"""Compare trois consignes de Qwen : l'actuelle, celle d'une personne et de l'agent.

Tout le reste de l'essai est identique. Les règles sont dans docs/plan-consignes.md.
"""

from collections.abc import Iterator
from datetime import datetime
from importlib.resources import files
from pathlib import Path

import numpy as np
from pydantic import Field

from ragwright.agent.dossier import decrire_echec, lister_ratees
from ragwright.agent.llm import Llm
from ragwright.agent.modele import Appel
from ragwright.essais.atelier import Atelier, obtenir_essai
from ragwright.essais.fichiers import lire_questions
from ragwright.essais.modele import Fiche, Modele
from ragwright.mesure.mesurer import Etat
from ragwright.mesure.rerankers import CONSIGNE_QWEN
from ragwright.mesure.tirages import calculer_parts_premier

FICHIER = "consignes.json"
CONSIGNE = (
    files("ragwright.agent").joinpath("consigne_qwen.md").read_text(encoding="utf-8")
)
ACTUELLE = "actuelle"


class ReponseConsigne(Modele):
    """Consigne écrite par l'agent, avec son raisonnement."""

    analyse: str = Field(min_length=1)
    consigne: str = Field(min_length=1, max_length=600)
    traduction: str = Field(min_length=1)
    raison: str = Field(min_length=1)


class ConsigneEcrite(Modele):
    """Consigne proposée pour Qwen.

    Attributes:
        texte: Texte donné à Qwen, en anglais.
        traduction: Le même texte en français.
        date: Date où elle a été écrite.
        analyse: Ce que l'agent a vu dans les échecs. Vide pour la personne.
        raison: Pourquoi elle devrait aider.
        appel: Appel du LLM, ou None pour la personne.
    """

    texte: str
    traduction: str
    date: datetime
    analyse: str = ""
    raison: str
    appel: Appel | None = None


class Consignes(Modele):
    """Consignes comparées. Celle de l'agent est ajoutée une seule fois."""

    essai: int
    personne: ConsigneEcrite
    agent: ConsigneEcrite | None = None


class Resultat(Modele):
    """Score d'une consigne, comparé à la consigne actuelle.

    Attributes:
        nom: Qui a écrit la consigne.
        essai: Numéro de la fiche.
        trouvees: Questions trouvées pour chaque limite de tokens.
        premiers: Questions où Qwen met le bon passage en premier, sur toutes.
        gagnees: Questions trouvées seulement avec cette consigne.
        perdues: Questions trouvées seulement avec la consigne actuelle.
        part: Part des tirages au sort où elle est première. Une égalité compte pour
            moitié. None pour la consigne actuelle.
    """

    nom: str
    essai: int
    trouvees: dict[int, int]
    premiers: int
    gagnees: list[str] = []
    perdues: list[str] = []
    part: float | None = None


def lire_consignes(essais: Path) -> Consignes:
    """Lit les consignes déjà écrites."""
    return Consignes.model_validate_json((essais / FICHIER).read_text(encoding="utf-8"))


def _trouver_fiche(atelier: Atelier, numero: int) -> Fiche:
    chemin = atelier.essais / f"{numero:04}/fiche.json"
    return Fiche.model_validate_json(chemin.read_text(encoding="utf-8"))


def ecrire_message(atelier: Atelier, fiche: Fiche) -> str:
    """Prépare ce que l'agent lit : la consigne actuelle et les échecs.

    La consigne de la personne n'y est pas.
    """
    vue = atelier.preparer_vue(
        fiche.configuration.tableaux, fiche.configuration.niveaux
    )
    questions = {question.identifiant: question for question in vue.questions}
    echecs = [
        decrire_echec(ligne, questions[ligne.question], vue)
        for ligne in lister_ratees(atelier, fiche)
    ]
    trouvees = fiche.resultats.trouvees[1000]
    return "\n\n".join(
        [
            f"# La consigne actuelle\n\n{CONSIGNE_QWEN}",
            f"Elle trouve {trouvees} questions sur {fiche.resultats.questions}.",
            "# Ses échecs\n\n" + "\n\n".join(echecs),
            "# Ce que tu dois faire\n\nÉcris une nouvelle consigne pour Qwen.",
        ]
    )


def demander_consigne(atelier: Atelier, llm: Llm) -> Consignes:
    """Demande sa consigne à l'agent, puis l'enregistre avant toute mesure."""
    consignes = lire_consignes(atelier.essais)
    if consignes.agent:
        return consignes
    fiche = _trouver_fiche(atelier, consignes.essai)
    reponse = llm(
        CONSIGNE, ecrire_message(atelier, fiche), ReponseConsigne.model_json_schema()
    )
    contenu = ReponseConsigne.model_validate(reponse.contenu)
    consignes = consignes.model_copy(
        update={
            "agent": ConsigneEcrite(
                texte=contenu.consigne,
                traduction=contenu.traduction,
                date=datetime.now().astimezone(),
                analyse=contenu.analyse,
                raison=contenu.raison,
                appel=reponse.appel,
            )
        }
    )
    texte = consignes.model_dump_json(indent=2) + "\n"
    (atelier.essais / FICHIER).write_text(texte, encoding="utf-8", newline="\n")
    return consignes


def comparer_consignes(atelier: Atelier, consignes: Consignes) -> Iterator[Resultat]:
    """Mesure chaque consigne avec le même réglage.

    Yields:
        Le résultat de la consigne actuelle, puis ceux des deux autres.
    """
    base = _trouver_fiche(atelier, consignes.essai).configuration
    textes = {
        ACTUELLE: "",
        "personne": consignes.personne.texte,
        "agent": consignes.agent.texte,
    }
    reference = {}
    for nom, texte in textes.items():
        fiche = obtenir_essai(
            atelier,
            base.model_copy(update={"consigne": texte}),
            f"Consigne de Qwen : {nom}",
            consignes.essai,
        )
        lignes = lire_questions(atelier.essais, fiche.numero)
        trouvees = {ligne.question: ligne.etat is Etat.TROUVEE for ligne in lignes}
        reference = reference or trouvees
        resultat = Resultat(
            nom=nom,
            essai=fiche.numero,
            trouvees=fiche.resultats.trouvees,
            premiers=sum(ligne.meilleur.rangs.get("reranker") == 1 for ligne in lignes),
        )
        if nom != ACTUELLE:
            tableau = np.array([[reference[q], trouvees[q]] for q in trouvees])
            resultat = resultat.model_copy(
                update={
                    "gagnees": [q for q in trouvees if trouvees[q] > reference[q]],
                    "perdues": [q for q in trouvees if trouvees[q] < reference[q]],
                    "part": round(float(calculer_parts_premier(tableau)[1]), 4),
                }
            )
        yield resultat
