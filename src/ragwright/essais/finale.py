"""Compare les concurrents, une seule fois, sur les questions cachées.

Les réglages viennent des fichiers écrits avant : rien ne peut être choisi ici. Les
règles de décision sont dans docs/plan-comparaison.md pour la finance, et dans
docs/plan-questions.md pour un projet.
"""

import json
from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path

import numpy as np

from ragwright.essais.atelier import Atelier, obtenir_essai
from ragwright.essais.corpus import CACHEES, FINANCE, Corpus
from ragwright.essais.fichiers import lire_questions
from ragwright.essais.modele import Configuration, Fiche, Modele
from ragwright.essais.regles import FICHIER_REGLES, RECETTE
from ragwright.mesure.mesurer import Etat
from ragwright.mesure.tirages import SEUIL, calculer_parts_premier


def cacher(corpus: Corpus) -> Corpus:
    """Donne le corpus avec ses questions cachées.

    Il n'est pas dans CORPUS : aucune autre commande ne peut l'utiliser.
    """
    return replace(
        corpus,
        nom=f"{corpus.nom}-cache",
        questions=CACHEES[corpus.nom],
        essais=corpus.essais / "cachees",
        objectif=False,
    )


FINANCE_CACHE = cacher(FINANCE)
FICHIER_COMPARAISON = "comparaison.json"
# Après la correction d'une preuve. Le premier résultat reste, car il décide
FICHIER_CORRIGE = "comparaison-corrigee.json"
AGENT = "agent"
LANCEMENTS = (1, 2, 3)


class Score(Modele):
    """Résultat d'un concurrent sur les questions cachées.

    Attributes:
        concurrent: Nom du concurrent.
        essai: Numéro de la fiche, dans le dossier des questions cachées.
        configuration: Réglage choisi avant la comparaison.
        trouvees: Questions trouvées pour chaque limite de tokens.
    """

    concurrent: str
    essai: int
    configuration: Configuration
    trouvees: dict[int, int]


class Duel(Modele):
    """Agent comparé à un autre concurrent, question par question.

    Attributes:
        agent: Nom du lancement de l'agent.
        contre: Nom de l'autre concurrent.
        gagnees: Questions trouvées seulement par l'agent.
        perdues: Questions trouvées seulement par l'autre.
        part: Part des tirages au sort où l'agent est premier. Une égalité compte
            pour moitié.
    """

    agent: str
    contre: str
    gagnees: list[str]
    perdues: list[str]
    part: float


class Bilan(Modele):
    """Comparaison complète, avec la décision du plan."""

    scores: list[Score]
    duels: list[Duel]
    verdict: str


def lire_choix(racine: Path, corpus: Corpus = FINANCE) -> dict[str, Configuration]:
    """Lit le réglage choisi par chaque concurrent.

    Sur un projet, il y a seulement la recette fixe et un lancement de l'agent.

    Raises:
        FileNotFoundError: Si un concurrent n'a pas encore choisi.
    """
    dossier = racine / corpus.essais

    def lire(chemin: str) -> dict[str, object]:
        return json.loads((dossier / chemin).read_text(encoding="utf-8"))

    choix = {"recette fixe": RECETTE.model_dump()}
    lancements = LANCEMENTS[:1]
    if corpus is FINANCE:
        choix["règles écrites"] = lire(FICHIER_REGLES)["configuration"]
        choix["personne"] = lire("choix.json")["personne"]["configuration"]
        lancements = LANCEMENTS
    for numero in lancements:
        journal = lire(f"agent/auto-{numero}.json")
        choix[f"{AGENT} {numero}"] = journal["configuration"]
    return {nom: Configuration(**reglages) for nom, reglages in choix.items()}


def decider(duels: list[Duel]) -> str:
    """Applique la règle de décision, écrite avant la mesure."""
    decisifs = [duel for duel in duels if duel.contre != "personne"]
    if all(duel.part >= SEUIL for duel in decisifs):
        return "L'agent est utile : il bat la recette fixe et les règles écrites"
    if any(duel.part <= round(1 - SEUIL, 4) for duel in decisifs):
        return "L'agent n'est pas utile : la recette fixe ou les règles le battent"
    return (
        "Pas de gagnant net : l'agent est utile seulement si une personne juge ses "
        "explications justes"
    )


def decider_projet(duels: list[Duel]) -> str:
    """Applique la règle d'un projet, écrite avant la mesure."""
    [duel] = duels
    if duel.part >= SEUIL:
        return "L'agent est meilleur que la recette fixe"
    if duel.part <= round(1 - SEUIL, 4):
        return "La recette fixe est meilleure que l'agent"
    return "Pas de gagnant net entre l'agent et la recette fixe"


def comparer_concurrents(
    atelier: Atelier, corpus: Corpus = FINANCE
) -> Iterator[Fiche | Bilan]:
    """Mesure chaque réglage sur les questions cachées, puis applique la règle.

    Un réglage commun à plusieurs concurrents n'est mesuré qu'une fois. Relancer la
    commande relit les mêmes fiches : le résultat ne peut pas changer.

    Args:
        atelier: Atelier ouvert avec les questions cachées du corpus.
        corpus: Corpus où les réglages ont été choisis.

    Yields:
        Chaque fiche, puis le bilan, déjà enregistré.
    """
    scores = []
    reussites = {}
    for nom, configuration in lire_choix(atelier.racine, corpus).items():
        raison = f"Comparaison finale : {nom}"
        fiche = obtenir_essai(atelier, configuration, raison, None)
        if fiche.numero not in {score.essai for score in scores}:
            yield fiche
        scores.append(
            Score(
                concurrent=nom,
                essai=fiche.numero,
                configuration=configuration,
                trouvees=fiche.resultats.trouvees,
            )
        )
        reussites[nom] = {
            ligne.question: ligne.etat is Etat.TROUVEE
            for ligne in lire_questions(atelier.essais, fiche.numero)
        }

    agents = [nom for nom in reussites if nom.startswith(AGENT)]
    duels = []
    for agent in agents:
        for contre in (nom for nom in reussites if nom not in agents):
            a, b = reussites[agent], reussites[contre]
            tableau = np.array([[b[q], a[q]] for q in a])
            duels.append(
                Duel(
                    agent=agent,
                    contre=contre,
                    gagnees=[q for q in a if a[q] and not b[q]],
                    perdues=[q for q in a if b[q] and not a[q]],
                    part=round(float(calculer_parts_premier(tableau)[1]), 4),
                )
            )
    verdict = decider(duels) if corpus is FINANCE else decider_projet(duels)
    bilan = Bilan(scores=scores, duels=duels, verdict=verdict)
    enregistrer_bilan(bilan, atelier.essais)
    yield bilan


def enregistrer_bilan(bilan: Bilan, dossier: Path) -> None:
    """Écrit le bilan, sans jamais remplacer le premier par un résultat corrigé."""
    chemin = dossier / FICHIER_COMPARAISON
    if chemin.exists():
        premier = Bilan.model_validate_json(chemin.read_text(encoding="utf-8"))
        if premier != bilan:
            chemin = dossier / FICHIER_CORRIGE
    texte = bilan.model_dump_json(indent=2) + "\n"
    chemin.write_text(texte, encoding="utf-8", newline="\n")
