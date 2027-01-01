"""Appel du LLM. C'est le seul fichier à changer pour en utiliser un autre.

Le LLM n'a aucun outil : il lit le dossier préparé par le code et répond dans la forme
demandée. Il ne peut ouvrir aucun fichier, donc aucune question cachée.
"""

import asyncio
import os
import tempfile
import time
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from pathlib import Path

from ragwright.agent.modele import Appel

MODELE_LLM = "claude-sonnet-5-6"
# Nom montré à la personne : à changer avec le modèle
NOM_LLM = "Claude Sonnet 5.6"
# Une réponse dans la mauvaise forme est redemandée par le SDK, dans le même appel
TOURS_MAXIMUM = 6
APPELS_EN_MEME_TEMPS = 4


@dataclass(frozen=True)
class Reponse:
    """Réponse brute du LLM, pas encore vérifiée.

    Attributes:
        contenu: Réponse dans la forme demandée.
        appel: Modèle, tokens et durée.
    """

    contenu: dict[str, object]
    appel: Appel


# consigne, message, schéma JSON de la réponse
Llm = Callable[[str, str, dict[str, object]], Reponse]


def lire_cles(chemin: Path) -> None:
    """Ajoute les clés d'un fichier .env à l'environnement, s'il existe.

    Une clé déjà présente n'est pas remplacée. Le fichier n'est jamais dans Git.
    """
    if not chemin.exists():
        return
    for ligne in chemin.read_text(encoding="utf-8-sig").splitlines():
        nom, signe, valeur = ligne.partition("=")
        if signe and not nom.strip().startswith("#"):
            os.environ.setdefault(nom.strip(), valeur.strip().strip("\"'"))


def _compter_lus(usage: dict[str, object]) -> int:
    """Compte tous les tokens lus, même ceux repris d'un cache."""
    return sum(
        int(usage.get(nom) or 0)
        for nom in (
            "input_tokens",
            "cache_creation_input_tokens",
            "cache_read_input_tokens",
        )
    )


def _preparer_environnement(avec_api: bool) -> dict[str, str]:
    """Choisit comment payer, et coupe la mémoire automatique de Claude Code.

    Raises:
        ValueError: Si l'API est demandée sans clé.
    """
    # Claude Code garde Haiku, moins cher, pour ses petites tâches de fond, comme donner
    # un titre à la session. La demande d'accord de l'interface le dit
    environnement = {"CLAUDE_CODE_DISABLE_AUTO_MEMORY": "1"}
    if not avec_api:
        # Une clé présente sur la machine serait utilisée, et payée, sans le dire
        environnement["ANTHROPIC_API_KEY"] = ""
    elif not os.environ.get("ANTHROPIC_API_KEY"):
        raise ValueError("Ajoute ANTHROPIC_API_KEY dans le fichier .env")
    return environnement


def creer_llm(avec_api: bool = False) -> Llm:
    """Prépare Claude, avec l'abonnement de la personne ou avec une clé d'API.

    Args:
        avec_api: Vrai pour payer avec la clé d'API du fichier .env.

    Raises:
        ImportError: Si les bibliothèques de l'agent ne sont pas installées.
        ValueError: Si l'API est demandée sans clé.
    """
    try:
        from claude_agent_sdk import (
            ClaudeAgentOptions,
            ClaudeSDKError,
            RateLimitEvent,
            ResultMessage,
            query,
        )
    except ImportError as erreur:
        raise ImportError(
            "L'agent n'est pas installé : uv sync --all-extras"
        ) from erreur

    environnement = _preparer_environnement(avec_api)

    async def appeler(
        consigne: str, message: str, schema: dict[str, object], dossier: str
    ) -> Reponse:
        options = ClaudeAgentOptions(
            model=MODELE_LLM,
            system_prompt=consigne,
            output_format={"type": "json_schema", "schema": schema},
            max_turns=TOURS_MAXIMUM,
            # Aucun outil, aucun réglage de la machine, et un dossier vide
            tools=[],
            skills=[],
            setting_sources=[],
            strict_mcp_config=True,
            cwd=dossier,
            env=environnement,
            # Un « @fichier » écrit dans un document ne doit rien ouvrir
            verbatim_prompts=True,
        )
        debut = time.perf_counter()
        resultat = None
        limite = False
        try:
            async for recu in query(prompt=message, options=options):
                if isinstance(recu, RateLimitEvent):
                    limite = recu.rate_limit_info.status == "rejected"
                elif isinstance(recu, ResultMessage):
                    resultat = recu
        except ClaudeSDKError as erreur:
            if resultat is None:
                raise ValueError(f"Claude ne répond pas : {erreur}") from erreur
        if limite or (resultat and resultat.api_error_status == 429):
            raise ValueError(
                "La limite de Claude est atteinte. Recommence plus tard : le travail "
                "reprendra au même endroit"
            )
        if resultat is None or resultat.is_error or not resultat.structured_output:
            detail = resultat and (resultat.errors or resultat.result)
            raise ValueError(f"Claude n'a pas donné de réponse utilisable : {detail}")
        usage = resultat.usage or {}
        modeles = ", ".join(resultat.model_usage or {}) or MODELE_LLM
        return Reponse(
            resultat.structured_output,
            Appel(
                modele=modeles,
                tokens_lus=_compter_lus(usage),
                tokens_ecrits=int(usage.get("output_tokens") or 0),
                secondes=round(time.perf_counter() - debut, 1),
                cout_api=resultat.total_cost_usd,
            ),
        )

    def demander(consigne: str, message: str, schema: dict[str, object]) -> Reponse:
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as dossier:
            return asyncio.run(appeler(consigne, message, schema, dossier))

    return demander


def traiter_ensemble[T, R](
    tache: Callable[[T], R], travail: list[T], ensemble: int = APPELS_EN_MEME_TEMPS
) -> Iterator[R]:
    """Lance plusieurs appels en même temps, et donne les résultats dès qu'ils sont là.

    Après une erreur, les appels qui attendent ne sont pas lancés.
    """
    with ThreadPoolExecutor(ensemble) as groupe:
        taches = [groupe.submit(tache, element) for element in travail]
        try:
            for finie in as_completed(taches):
                yield finie.result()
        finally:
            for reste in taches:
                reste.cancel()
