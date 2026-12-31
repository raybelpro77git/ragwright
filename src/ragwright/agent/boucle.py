"""La boucle de l'agent, écrite avec LangGraph.

    départ → analyser → valider → lancer → analyser → … → conclure

LangGraph garde l'état après chaque étape. Il peut donc attendre l'accord d'une
personne, ou reprendre au même endroit après un arrêt.
"""

import hashlib
import operator
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime
from importlib.resources import files
from pathlib import Path
from typing import Annotated, Any, Literal, TypedDict

from pydantic import ValidationError

from ragwright.agent.dossier import Histoire, ecrire_dossier, lister_ratees
from ragwright.agent.llm import Llm
from ragwright.agent.modele import Analyse, Appel, Journal, Tour
from ragwright.essais.atelier import Atelier, noter_fiche, obtenir_essai
from ragwright.essais.fichiers import lire_fiches, lire_objectif
from ragwright.essais.modele import Configuration, Fiche
from ragwright.essais.regles import RECETTE

DOSSIER_JOURNAUX = "agent"
FICHIER_ETAT = Path("data/cache/agent.sqlite")
CONSIGNE = files("ragwright.agent").joinpath("consigne.md").read_text(encoding="utf-8")

ESSAIS_LLM = 3  # une réponse refusée par le code est redemandée deux fois
REFUS_MAXIMUM = 3  # refus d'une personne à la suite, en mode guidé


class Etat(TypedDict, total=False):
    """Ce que LangGraph garde entre deux étapes. Seulement des données simples.

    Attributes:
        essais: Numéros des essais de l'agent, recette en premier.
        tours: Passages dans la boucle déjà finis.
        attente: Passage en cours : analyse faite, essai pas encore lancé.
        remarque: Dernière réponse d'une personne.
        arret: Pourquoi l'agent s'arrête, ou vide.
        journal: Journal complet, à la fin.
    """

    essais: Annotated[list[int], operator.add]
    tours: Annotated[list[dict[str, Any]], operator.add]
    attente: dict[str, Any]
    remarque: str
    arret: str
    journal: dict[str, Any]


def verifier_analyse(
    analyse: Analyse, ratees: set[str], faits: set[Configuration], proposer: bool
) -> list[str]:
    """Cherche ce qui ne va pas dans une réponse de la bonne forme.

    Args:
        analyse: Réponse du LLM.
        ratees: Questions à expliquer.
        faits: Configurations déjà essayées par l'agent.
        proposer: Faux pour le bilan final.

    Returns:
        Les problèmes, écrits pour le LLM. Vide si tout va bien.
    """
    problemes = []
    expliquees = [explication.question for explication in analyse.explications]
    if manquantes := sorted(ratees - set(expliquees)):
        problemes.append(f"Il manque une explication pour : {', '.join(manquantes)}")
    if inconnues := sorted(set(expliquees) - ratees):
        problemes.append(f"Ces questions ne sont pas ratées : {', '.join(inconnues)}")
    if len(set(expliquees)) < len(expliquees):
        problemes.append("Une question est expliquée deux fois")

    if analyse.proposition is None:
        if not analyse.raison_arret:
            problemes.append("Il faut une proposition ou une raison d'arrêt")
        return problemes
    if not proposer:
        return [*problemes, "C'est le bilan final : aucune proposition"]
    if analyse.raison_arret:
        problemes.append("Donne une proposition ou une raison d'arrêt, pas les deux")
    try:
        configuration = analyse.proposition.reglages.convertir()
    except ValidationError as erreur:
        details = " ; ".join(detail["msg"] for detail in erreur.errors())
        problemes.append(f"Réglages impossibles : {details}")
    else:
        if configuration in faits:
            problemes.append("Cet essai est déjà fait : propose autre chose")
    return problemes


def demander_analyse(
    llm: Llm,
    dossier: str,
    ratees: set[str],
    faits: set[Configuration],
    proposer: bool = True,
) -> tuple[Analyse, list[Appel]]:
    """Demande une analyse, et la redemande si le code la refuse.

    Returns:
        L'analyse acceptée, et tous les appels faits pour l'avoir.

    Raises:
        ValueError: Si toutes les réponses ont été refusées.
    """
    message = dossier
    appels = []
    for _ in range(ESSAIS_LLM):
        reponse = llm(CONSIGNE, message, Analyse.model_json_schema())
        appels.append(reponse.appel)
        try:
            analyse = Analyse.model_validate(reponse.contenu)
        except ValidationError as erreur:
            problemes = [f"{d['loc']} : {d['msg']}" for d in erreur.errors()]
        else:
            problemes = verifier_analyse(analyse, ratees, faits, proposer)
            if not problemes:
                return analyse, appels
        message = (
            f"{dossier}\n\n# Ta réponse précédente a été refusée\n\n- "
            + "\n- ".join(problemes)
            + "\n\nRecommence ta réponse complète."
        )
    raise ValueError(f"Réponses du LLM refusées : {' ; '.join(problemes)}")


def creer_boucle(
    atelier: Atelier, llm: Llm, nom: str, mode: Literal["guide", "auto"], memoire: Any
) -> Any:
    """Assemble les étapes de l'agent.

    Args:
        atelier: Documents, questions de travail et modèles.
        llm: LLM à interroger.
        nom: Nom du lancement.
        mode: « guide » attend un accord avant chaque essai.
        memoire: Endroit où LangGraph garde l'état.

    Returns:
        La boucle, prête à être lancée.

    Raises:
        ValueError: Si l'objectif n'est pas écrit.
    """
    from langgraph.graph import END, START, StateGraph
    from langgraph.types import interrupt

    objectif = lire_objectif(atelier.essais)
    if objectif is None:
        raise ValueError("Écris d'abord l'objectif : ragwright objectif")

    def lire(etat: Etat) -> list[Fiche]:
        fiches = {fiche.numero: fiche for fiche in lire_fiches(atelier.essais)}
        return [fiches[numero] for numero in etat["essais"]]

    def analyser_essai(etat: Etat, lue: Fiche, proposer: bool) -> dict[str, Any]:
        fiches = lire(etat)
        tours = [Tour.model_validate(tour) for tour in etat.get("tours", [])]
        analyse, appels = demander_analyse(
            llm,
            ecrire_dossier(atelier, Histoire(fiches, tours, objectif), lue, proposer),
            {ligne.question for ligne in lister_ratees(atelier, lue)},
            {fiche.configuration for fiche in fiches},
            proposer,
        )
        tour = Tour(essai_lu=lue.numero, analyse=analyse, appels=appels)
        return tour.model_dump(mode="json")

    def partir(etat: Etat) -> Etat:
        fiche = obtenir_essai(atelier, RECETTE, "Agent : recette de départ", None)
        return {"essais": [fiche.numero]}

    def analyser(etat: Etat) -> Etat:
        tour = analyser_essai(etat, lire(etat)[-1], proposer=True)
        raison = tour["analyse"]["raison_arret"]
        if tour["analyse"]["proposition"] is None:
            return {"tours": [tour], "arret": f"l'agent s'arrête : {raison}"}
        return {"attente": tour}

    def valider(etat: Etat) -> Etat:
        # interrupt met la boucle en pause et rend la réponse de la personne
        remarque = interrupt(etat["attente"]).strip() if mode == "guide" else ""
        if not remarque:
            return {"remarque": ""}
        tours = [*etat.get("tours", []), etat["attente"] | {"remarque": remarque}]
        refus = 0
        while refus < len(tours) and tours[-1 - refus]["remarque"]:
            refus += 1
        suite: Etat = {"remarque": remarque, "tours": tours[-1:]}
        if refus == REFUS_MAXIMUM:
            suite["arret"] = f"{REFUS_MAXIMUM} propositions refusées à la suite"
        return suite

    def lancer(etat: Etat) -> Etat:
        tour = Tour.model_validate(etat["attente"])
        proposition = tour.analyse.proposition
        configuration = proposition.reglages.convertir()
        numero = len(etat["essais"])
        raison = (
            f"Agent {nom}, essai {numero}. Problème : {proposition.probleme} "
            f"Raison : {proposition.raison}"
        )
        fiche = obtenir_essai(atelier, configuration, raison, etat["essais"][-1])
        trouvees = noter_fiche(fiche)[0]
        fini = {"essai": fiche.numero, "trouvees": trouvees}
        suite: Etat = {
            "essais": [fiche.numero],
            "tours": [etat["attente"] | fini],
        }
        if trouvees >= objectif.trouvees:
            suite["arret"] = "objectif atteint"
        elif numero == objectif.essais:
            suite["arret"] = f"{objectif.essais} essais faits"
        return suite

    def conclure(etat: Etat) -> Etat:
        # À égalité, max garde le premier essai, comme pour les règles écrites
        choisie = max(lire(etat), key=noter_fiche)
        tours = list(etat.get("tours", []))
        # L'essai gardé doit avoir ses explications : une personne les jugera
        deja = tours and tours[-1]["essai_lu"] == choisie.numero
        bilan = (
            []
            if deja and not tours[-1]["essai"]
            else [analyser_essai(etat, choisie, proposer=False)]
        )
        journal = Journal(
            nom=nom,
            mode=mode,
            date=datetime.now().astimezone(),
            depart=etat["essais"][0],
            tours=[*tours, *bilan],
            arret=etat["arret"],
            essai_choisi=choisie.numero,
            configuration=choisie.configuration,
            consigne=hashlib.sha256(CONSIGNE.encode()).hexdigest()[:16],
        )
        enregistrer_journal(journal, atelier.essais)
        return {"tours": bilan, "journal": journal.model_dump(mode="json")}

    boucle = StateGraph(Etat)
    for etape in (partir, analyser, valider, lancer, conclure):
        boucle.add_node(etape.__name__, etape)
    boucle.add_edge(START, "partir")
    boucle.add_edge("partir", "analyser")
    boucle.add_conditional_edges(
        "analyser",
        lambda etat: "conclure" if etat.get("arret") else "valider",
        ["conclure", "valider"],
    )
    boucle.add_conditional_edges(
        "valider",
        lambda etat: (
            "conclure"
            if etat.get("arret")
            else "analyser"
            if etat["remarque"]
            else "lancer"
        ),
        ["conclure", "analyser", "lancer"],
    )
    boucle.add_conditional_edges(
        "lancer",
        lambda etat: "conclure" if etat.get("arret") else "analyser",
        ["conclure", "analyser"],
    )
    boucle.add_edge("conclure", END)
    return boucle.compile(checkpointer=memoire)


def enregistrer_journal(journal: Journal, dossier: Path) -> None:
    """Écrit le journal d'un lancement à côté des essais."""
    chemin = dossier / DOSSIER_JOURNAUX / f"{journal.nom}.json"
    chemin.parent.mkdir(parents=True, exist_ok=True)
    texte = journal.model_dump_json(indent=2) + "\n"
    chemin.write_text(texte, encoding="utf-8", newline="\n")


@contextmanager
def ouvrir_memoire(racine: Path) -> Iterator[Any]:
    """Ouvre le fichier où LangGraph garde l'état des lancements.

    Raises:
        ImportError: Si les bibliothèques de l'agent ne sont pas installées.
    """
    try:
        from langgraph.checkpoint.sqlite import SqliteSaver
    except ImportError as erreur:
        raise ImportError(
            "L'agent n'est pas installé : uv sync --all-extras"
        ) from erreur
    chemin = racine / FICHIER_ETAT
    chemin.parent.mkdir(parents=True, exist_ok=True)
    with SqliteSaver.from_conn_string(str(chemin)) as memoire:
        yield memoire


def nommer_fil(corpus: str, lancement: str) -> str:
    """Donne le nom sous lequel la mémoire garde un lancement.

    Les lancements sur la finance ont été gardés avant les projets, sans leur corpus.
    """
    return lancement if corpus == "finance" else f"{corpus}/{lancement}"


def suivre_boucle(boucle: Any, nom: str) -> Iterator[tuple[str, dict[str, Any]]]:
    """Fait avancer l'agent, ou le fait reprendre là où il s'était arrêté.

    Quand la boucle attend un accord, l'étape « question » est donnée. La réponse de la
    personne est à renvoyer avec « send » : vide pour accepter.

    Args:
        boucle: Boucle créée par creer_boucle.
        nom: Nom du lancement.

    Yields:
        Le nom de chaque étape finie, et ce qu'elle a changé.
    """
    from langgraph.types import Command

    reglages = {"configurable": {"thread_id": nom}}
    etat = boucle.get_state(reglages)
    entree: Any = None if etat.next else {}
    if etat.values and not etat.next:
        yield "fini", etat.values
        return
    while True:
        question = None
        for morceau in boucle.stream(entree, reglages, stream_mode="updates"):
            for etape, changement in morceau.items():
                if etape == "__interrupt__":
                    question = changement[0].value
                else:
                    yield etape, changement or {}
        if question is None:
            return
        reponse = yield "question", question
        entree = Command(resume=reponse or "")
