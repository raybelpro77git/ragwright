"""Appel d'un LLM installé sur l'ordinateur, avec Ollama.

Il s'utilise comme celui de llm.py : rien ne part sur internet.
"""

import json
import time
import urllib.error
import urllib.request

from ragwright.agent.llm import Llm, Reponse
from ragwright.agent.modele import Appel

ADRESSE = "http://127.0.0.1:11434"
MODELE_LOCAL = "ministral-3:8b"
# Sans cette taille, Ollama peut couper les passages sans le dire
CONTEXTE = 8192
# Largement assez pour trois phrases. Arrête une réponse sans fin
ECRITS_MAXIMUM = 800
SECONDES_MAXIMUM = 300


def _demander(chemin: str, contenu: dict | None = None) -> dict:
    """Envoie une demande à Ollama et lit sa réponse.

    Raises:
        ValueError: Si Ollama est fermé, trop lent ou refuse la demande.
    """
    requete = urllib.request.Request(
        ADRESSE + chemin,
        data=None if contenu is None else json.dumps(contenu).encode(),
        headers={"Content-Type": "application/json"},
    )
    # Un proxy ne sait pas joindre cet ordinateur
    ouvreur = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with ouvreur.open(requete, timeout=SECONDES_MAXIMUM) as reponse:
            return json.load(reponse)
    except urllib.error.HTTPError as erreur:
        detail = erreur.read().decode(errors="replace")[:300]
        raise ValueError(f"Ollama refuse la demande : {detail}") from erreur
    except OSError as erreur:
        raise ValueError(
            "Ollama ne répond pas : ouvre l'application Ollama, puis recommence"
        ) from erreur


def _lire_version(modele: str) -> str:
    """Donne la version exacte du modèle installé.

    Raises:
        ValueError: S'il n'est pas installé.
    """
    for installe in _demander("/api/tags")["models"]:
        if installe["name"] == modele:
            return installe["digest"][:12]
    raise ValueError(f"{modele} n'est pas installé : ollama pull {modele}")


def creer_ollama(modele: str = MODELE_LOCAL, garder: bool = True) -> Llm:
    """Prépare un modèle local.

    Args:
        modele: Nom du modèle dans Ollama.
        garder: Faux pour libérer la carte graphique après chaque réponse. La recherche
            en a besoin pour la question suivante.

    Raises:
        ValueError: Si Ollama est fermé ou si le modèle n'est pas installé.
    """
    nom = f"{modele}@{_lire_version(modele)}"

    def demander(consigne: str, message: str, schema: dict[str, object]) -> Reponse:
        debut = time.perf_counter()
        recu = _demander(
            "/api/chat",
            {
                "model": modele,
                "messages": [
                    {"role": "system", "content": consigne},
                    {"role": "user", "content": message},
                ],
                "format": schema,
                "stream": False,
                **({} if garder else {"keep_alive": 0}),
                # 0 : toujours le token le plus probable
                "options": {
                    "temperature": 0,
                    "num_ctx": CONTEXTE,
                    "num_predict": ECRITS_MAXIMUM,
                },
            },
        )
        lus = int(recu.get("prompt_eval_count") or 0)
        ecrits = int(recu.get("eval_count") or 0)
        if lus + ecrits >= CONTEXTE:
            raise ValueError(f"Les passages ne tiennent pas dans {CONTEXTE} tokens")
        try:
            contenu = json.loads(recu["message"]["content"])
        except json.JSONDecodeError:
            # Réponse coupée : elle sera refusée par Pydantic, puis redemandée
            contenu = {}
        return Reponse(
            contenu,
            Appel(
                modele=nom,
                tokens_lus=lus,
                tokens_ecrits=ecrits,
                secondes=round(time.perf_counter() - debut, 1),
            ),
        )

    return demander
