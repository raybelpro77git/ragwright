"""Examine, télécharge et vérifie un modèle de Hugging Face.

Un modèle vient d'un inconnu. L'examen ne lit que sa fiche et ses réglages. Le modèle
est refusé s'il demande d'exécuter son propre code, ou si ses poids sont dans un
format qui peut en contenir.
"""

import gc
import json
import re
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import PurePosixPath
from typing import Any

from pydantic import BaseModel, ConfigDict

from ragwright.mesure.embeddings import Vectoriseur, creer_vectoriseur
from ragwright.mesure.modeles import ModeleEmbeddings

NOM_VALIDE = re.compile(r"[\w.-]+/[\w.-]+")
ADRESSE = re.compile(r"^(https?://)?(www\.)?huggingface\.co/")
# Place gardée pour la relecture et les calculs, en plus des poids du modèle
RESERVE = 2_500_000_000
# Noms habituels des consignes, du plus précis au plus courant
CONSIGNES_QUESTION = ("web_search_query", "retrieval.query", "search_query", "query")
CONSIGNES_PASSAGE = (
    "retrieval.passage",
    "retrieval.document",
    "search_document",
    "passage",
    "document",
)
LICENCES_LIBRES = {"mit", "apache-2.0", "bsd-3-clause", "bsd-2-clause", "cc-by-4.0"}
FICHIERS_LUS = (
    "config.json",
    "modules.json",
    "config_sentence_transformers.json",
    "sentence_bert_config.json",
    "tokenizer_config.json",
)
# Fichiers utiles au modèle. Le reste du dépôt, comme les copies ONNX, est ignoré
TEXTES = (".json", ".txt", ".model", ".jinja")
POIDS_SURS = ".safetensors"
POIDS_REFUSES = (".bin", ".pt", ".pth", ".ckpt", ".pkl")

Suivi = Callable[[str, int, int], None]


@dataclass(frozen=True)
class Depot:
    """Ce qu'on lit d'un dépôt avant de le télécharger.

    Attributes:
        nom: Nom complet.
        version: Version exacte la plus récente.
        licence: Licence écrite dans la fiche, ou vide.
        accord: Vrai si l'auteur demande d'accepter ses conditions sur son site.
        fichiers: Taille de chaque fichier, en octets.
        reglages: Contenu des petits fichiers de réglages présents.
    """

    nom: str
    version: str
    licence: str
    accord: bool
    fichiers: dict[str, int]
    reglages: dict[str, Any] = field(default_factory=dict)


class Carte(BaseModel):
    """Carte graphique de l'ordinateur, en octets."""

    model_config = ConfigDict(frozen=True)

    nom: str
    totale: int
    libre: int


class Examen(BaseModel):
    """Ce que la page montre avant le téléchargement.

    Attributes:
        modele: Modèle, prêt à être ajouté.
        telechargement: Taille totale des fichiers utiles, en octets.
        texte_question: Ce qui est écrit devant chaque question.
        texte_passage: Ce qui est écrit devant chaque passage.
        place: Mémoire à prévoir sur la carte, relecture comprise.
        refus: Raisons de ne pas l'ajouter. Vide si on peut.
        avertissements: Ce qu'il faut savoir avant de l'ajouter.
    """

    model_config = ConfigDict(frozen=True)

    modele: ModeleEmbeddings
    telechargement: int
    texte_question: str
    texte_passage: str
    place: int
    refus: list[str]
    avertissements: list[str]


def nettoyer_nom(texte: str) -> str:
    """Donne le nom d'un modèle, même si l'adresse de sa page est collée.

    Raises:
        ValueError: Si ce n'est pas un nom de modèle.
    """
    nom = "/".join(ADRESSE.sub("", texte.strip()).strip("/").split("/")[:2])
    if not NOM_VALIDE.fullmatch(nom):
        raise ValueError("Écris un nom comme Qwen/Qwen3-Embedding-0.6B")
    return nom


def lire_depot(nom: str) -> Depot:
    """Lit la fiche et les réglages d'un modèle, sans télécharger ses poids.

    Raises:
        ValueError: Si le modèle n'existe pas ou si le site ne répond pas.
    """
    from huggingface_hub import HfApi, hf_hub_download
    from huggingface_hub.errors import (
        GatedRepoError,
        HfHubHTTPError,
        RepositoryNotFoundError,
    )

    try:
        fiche = HfApi().model_info(nom, files_metadata=True)
        fichiers = {f.rfilename: f.size or 0 for f in fiche.siblings or []}
        reglages = {}
        if not fiche.gated:
            for fichier in FICHIERS_LUS:
                if fichier in fichiers:
                    chemin = hf_hub_download(nom, fichier, revision=fiche.sha)
                    with open(chemin, encoding="utf-8") as contenu:
                        reglages[fichier] = json.load(contenu)
    except (RepositoryNotFoundError, GatedRepoError) as erreur:
        raise ValueError(
            f"Le modèle {nom} n'existe pas ou n'est pas public"
        ) from erreur
    except (HfHubHTTPError, OSError) as erreur:
        raise ValueError(f"Hugging Face ne répond pas : {erreur}") from erreur
    licence = fiche.card_data.get("license") if fiche.card_data else None
    return Depot(
        nom=fiche.id,
        version=fiche.sha,
        licence=licence if isinstance(licence, str) else ", ".join(licence or []),
        accord=bool(fiche.gated),
        fichiers=fichiers,
        reglages=reglages,
    )


def lister_utiles(depot: Depot) -> list[str]:
    """Donne les fichiers à télécharger : les réglages et les poids sûrs."""
    modules = depot.reglages.get("modules.json", [])
    dossiers = {""} | {module["path"].strip("/") for module in modules}
    return [
        nom
        for nom in depot.fichiers
        if str(PurePosixPath(nom).parent).strip(".") in dossiers
        and nom.endswith((*TEXTES, POIDS_SURS))
    ]


def _choisir_consigne(prompts: dict[str, str], noms: tuple[str, ...]) -> str | None:
    """Trouve la consigne d'un modèle parmi des noms habituels."""
    # Certains modèles écrivent « Retrieval-query », d'autres « retrieval.query »
    ranges = {nom.lower().replace("-", "."): nom for nom in prompts}
    return next((ranges[nom] for nom in noms if nom in ranges), None)


def _trouver_longueur(reglages: dict[str, Any]) -> int:
    """Donne le nombre maximal de tokens lus par le modèle, ou 512 par prudence.

    Plusieurs fichiers peuvent donner une limite : la plus petite est la vraie.
    """
    config = reglages.get("config.json", {})
    texte = config.get("text_config") or config
    limites = (
        reglages.get("sentence_bert_config.json", {}).get("max_seq_length"),
        reglages.get("tokenizer_config.json", {}).get("model_max_length"),
        texte.get("max_position_embeddings"),
    )
    return int(min((limite for limite in limites if limite), default=512))


def _chercher_refus(depot: Depot) -> list[str]:
    """Donne les raisons de ne pas ajouter un modèle."""
    if depot.accord:
        return ["Son auteur demande d'accepter ses conditions sur Hugging Face."]
    refus = []
    modules = depot.reglages.get("modules.json")
    config = depot.reglages.get("config.json", {})
    if modules is None:
        refus.append(
            "Il n'est pas prêt pour sentence-transformers : ce n'est sans doute pas un "
            "modèle d'embeddings."
        )
    if "auto_map" in config or any(
        not module["type"].startswith("sentence_transformers.")
        for module in modules or []
    ):
        refus.append("Il demande d'exécuter son propre code sur ton ordinateur.")
    dossiers = {str(PurePosixPath(nom).parent) for nom in lister_utiles(depot)}
    surs = {
        str(PurePosixPath(nom).parent)
        for nom in depot.fichiers
        if nom.endswith(POIDS_SURS)
    }
    autres = {
        str(PurePosixPath(nom).parent)
        for nom in depot.fichiers
        if nom.endswith(POIDS_REFUSES)
    }
    if "." not in surs or (autres & dossiers) - surs:
        refus.append(
            "Ses poids ne sont pas au format safetensors. Les autres formats peuvent "
            "contenir du code."
        )
    return refus


def juger(depot: Depot, carte: Carte | None) -> Examen:
    """Dit si on peut ajouter un modèle, et ce qu'il faut savoir avant.

    Args:
        depot: Fiche et réglages du modèle.
        carte: Carte graphique, ou None s'il n'y en a pas.
    """
    utiles = lister_utiles(depot)
    poids = sum(depot.fichiers[nom] for nom in utiles if nom.endswith(POIDS_SURS))
    fichier = depot.reglages.get("config_sentence_transformers.json", {})
    prompts = fichier.get("prompts") or {}
    question = _choisir_consigne(prompts, CONSIGNES_QUESTION)
    passage = _choisir_consigne(prompts, CONSIGNES_PASSAGE)
    place = poids + RESERVE

    refus = _chercher_refus(depot)
    if not refus and carte and place > carte.totale:
        refus.append(
            f"Il est trop grand pour ta carte : il faut environ {place / 1e9:.1f} Go, "
            f"relecture comprise, et elle en a {carte.totale / 1e9:.1f}."
        )
    avertissements = []
    licence = depot.licence.lower()
    if "nc" in re.split(r"[^a-z]+", licence):
        avertissements.append("Sa licence interdit un usage commercial.")
    elif licence not in LICENCES_LIBRES:
        avertissements.append(
            "Lis sa licence sur sa page avant de l'utiliser : elle n'est pas dans la "
            "liste des licences libres connues de ragwright."
        )
    if carte is None:
        avertissements.append("Aucune carte graphique trouvée : ce sera très lent.")
    if question is None:
        avertissements.append(
            "Ses réglages ne disent pas quoi écrire devant une question. Si sa page en "
            "demande une, son score sera trop bas."
        )
    return Examen(
        modele=ModeleEmbeddings(
            nom=depot.nom,
            version=depot.version,
            licence=depot.licence,
            poids=poids,
            longueur=_trouver_longueur(depot.reglages),
            consigne_question=question,
            consigne_passage=passage,
        ),
        telechargement=sum(depot.fichiers[nom] for nom in utiles),
        texte_question=prompts.get(question, "") if question else "",
        texte_passage=prompts.get(passage, "") if passage else "",
        place=place,
        refus=refus,
        avertissements=avertissements,
    )


def lire_carte() -> Carte | None:
    """Décrit la carte graphique, ou None si PyTorch n'en trouve pas."""
    try:
        import torch
    except ImportError:
        return None
    if not torch.cuda.is_available():
        return None
    libre, totale = torch.cuda.mem_get_info()
    return Carte(nom=torch.cuda.get_device_name(), totale=totale, libre=libre)


def telecharger(depot: Depot, suivre: Suivi) -> None:
    """Télécharge les fichiers utiles, dans la version examinée.

    Un téléchargement arrêté reprend où il en était la fois suivante.

    Args:
        depot: Dépôt examiné.
        suivre: Prévenu à chaque morceau reçu. Il peut lever une erreur pour arrêter.
    """
    from huggingface_hub import hf_hub_download
    from tqdm.auto import tqdm

    noms = lister_utiles(depot)
    total = sum(depot.fichiers[nom] for nom in noms)
    fini = 0
    montre = 0

    class Barre(tqdm):
        """Barre invisible : elle transmet l'avancement à la page."""

        def __init__(self, *arguments: Any, **options: Any) -> None:
            options.pop("name", None)
            super().__init__(*arguments, **{**options, "disable": False})

        def display(self, *arguments: Any, **options: Any) -> None:
            """N'écrit rien dans le terminal."""

        def update(self, n: float | None = 1) -> bool | None:
            nonlocal montre
            resultat = super().update(n)
            # Un gros fichier a plusieurs barres : on garde la plus avancée
            montre = min(max(montre, fini + int(self.n)), total)
            suivre("telechargement", montre, total)
            return resultat

    for nom in noms:
        suivre("telechargement", max(montre, fini), total)
        hf_hub_download(depot.nom, nom, revision=depot.version, tqdm_class=Barre)
        fini += depot.fichiers[nom]
    suivre("telechargement", total, total)


def liberer_carte() -> None:
    """Rend à la carte graphique la mémoire des modèles qui ne servent plus."""
    gc.collect()
    torch = sys.modules.get("torch")
    if torch and torch.cuda.is_available():
        torch.cuda.empty_cache()


# Exemple facile : un modèle qui le rate est mal chargé, ou ne comprend pas le français
QUESTION_FACILE = "Quel est le délai pour déclarer un vol ?"
PASSAGES_FACILES = [
    "La peinture des murs doit sécher pendant une journée entière.",
    "Un cambriolage doit être signalé à l'assureur sous deux jours ouvrés.",
    "Le jardin est ouvert au public du printemps à l'automne.",
]
# Texte long d'environ 1 000 tokens, comme les plus grands passages
LONG = "L'assuré déclare le sinistre à l'assureur dès qu'il en a connaissance. " * 55


def essayer(
    modele: ModeleEmbeddings,
    creer: Callable[[ModeleEmbeddings], Vectoriseur] = creer_vectoriseur,
) -> ModeleEmbeddings:
    """Charge un modèle et vérifie qu'il marche sur cet ordinateur.

    Returns:
        Le modèle, avec sa date, sa mémoire et sa vitesse mesurées.

    Raises:
        ValueError: S'il ne tient pas sur la carte ou rate l'exemple facile.
    """
    torch = sys.modules.get("torch")
    if creer is creer_vectoriseur:
        import torch
    carte = torch is not None and torch.cuda.is_available()
    avant = 0
    if carte:
        liberer_carte()
        avant = torch.cuda.memory_allocated()
        torch.cuda.reset_peak_memory_stats()
    try:
        vectoriser = creer(modele)
        question = vectoriser([QUESTION_FACILE], modele.consigne_question)
        passages = vectoriser(PASSAGES_FACILES, modele.consigne_passage)
        debut = time.perf_counter()
        longs = [f"{numero}. {LONG}" for numero in range(8)]
        vectoriser(longs, modele.consigne_passage)
        duree = time.perf_counter() - debut
    except RuntimeError as erreur:
        if "out of memory" in str(erreur).lower():
            raise ValueError("Il ne tient pas sur ta carte graphique") from erreur
        raise
    memoire = torch.cuda.max_memory_allocated() - avant if carte else 0
    if (passages @ question[0]).argmax() != 1:
        raise ValueError(
            "Il ne retrouve pas une réponse très facile en français : il n'a pas été "
            "ajouté"
        )
    return modele.model_copy(
        update={
            "ajoute": datetime.now().astimezone(),
            "memoire": memoire,
            "vitesse": round(len(longs) / duree, 1),
        }
    )
