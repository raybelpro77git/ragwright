"""Transforme des textes en vecteurs avec un modèle, et garde les résultats."""

import hashlib
import os
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING

import numpy as np

if TYPE_CHECKING:
    from ragwright.mesure.modeles import ModeleEmbeddings

MODELE = "microsoft/harrier-oss-v1-0.6b"
# Version exacte : une mise à jour changerait les vecteurs et donc les résultats
VERSION_MODELE = "f9b9dc8d367d443f2479d27aa5d8d2850c0774ee"
# Consigne ajoutée devant les questions ; harrier n'en veut pas pour les passages
CONSIGNE_QUESTION = "web_search_query"
# Textes traités en même temps par une carte graphique de 8 Go
BATCH_SIZE = 8

Vectoriseur = Callable[[list[str], str | None], np.ndarray]


def creer_tokeniseur() -> Callable[[str], list[int]]:
    """Charge le tokeniseur de harrier, sans charger le modèle.

    Returns:
        Une fonction qui donne la position du début de chaque token.
    """
    # Importé ici : transformers est long à charger
    from transformers import AutoTokenizer

    tokeniseur = AutoTokenizer.from_pretrained(MODELE, revision=VERSION_MODELE)

    def trouver_debuts(texte: str) -> list[int]:
        resultat = tokeniseur(
            texte, add_special_tokens=False, return_offsets_mapping=True, verbose=False
        )
        return [debut for debut, _ in resultat["offset_mapping"]]

    return trouver_debuts


def creer_vectoriseur(modele: "ModeleEmbeddings | None" = None) -> Vectoriseur:
    """Prépare un modèle. Il n'est chargé qu'au premier texte à calculer.

    Args:
        modele: Modèle ajouté depuis l'interface, ou None pour harrier.

    Returns:
        Une fonction qui donne un vecteur de longueur 1 par texte.
    """
    nom = modele.nom if modele else MODELE
    version = modele.version if modele else VERSION_MODELE
    modeles = []

    def vectoriser(textes: list[str], consigne: str | None) -> np.ndarray:
        if not modeles:
            from sentence_transformers import SentenceTransformer

            # « auto » garde le format d'origine des poids, deux fois plus léger. Un
            # modèle ne peut ni exécuter son propre code, ni charger un autre format
            modeles.append(
                SentenceTransformer(
                    nom,
                    revision=version,
                    trust_remote_code=False,
                    model_kwargs={"dtype": "auto", "use_safetensors": True},
                )
            )
        # Sans consigne, on le dit : certains modèles en ajoutent une d'office
        choix = {"prompt_name": consigne} if consigne else {"prompt": ""}
        vecteurs = modeles[0].encode(
            textes, **choix, batch_size=BATCH_SIZE, show_progress_bar=True
        )
        # Le modèle normalise en bfloat16, peu précis : on refait le calcul
        vecteurs = vecteurs.astype(np.float32)
        return vecteurs / np.linalg.norm(vecteurs, axis=1, keepdims=True)

    return vectoriser


def vectoriser_avec_cache(
    textes: list[str],
    consigne: str | None,
    vectoriser: Vectoriseur,
    dossier: Path,
    version: str = VERSION_MODELE,
) -> np.ndarray:
    """Relit les vecteurs déjà calculés, ou les calcule et les enregistre.

    Args:
        textes: Textes à transformer.
        consigne: Nom de la consigne du modèle, ou None.
        vectoriser: Fonction qui calcule les vecteurs.
        dossier: Dossier du cache.
        version: Version exacte du modèle. Elle suffit à le reconnaître.

    Returns:
        Une ligne par texte, dans le même ordre.
    """
    # Le nom dépend de tout ce qui change le résultat : modèle, consigne, textes
    empreinte = hashlib.sha256(f"{version}\0{consigne}".encode())
    for texte in textes:
        empreinte.update(b"\0" + texte.encode())
    chemin = dossier / f"{empreinte.hexdigest()[:32]}.npy"
    if chemin.exists():
        return np.load(chemin)

    vecteurs = vectoriser(textes, consigne)
    dossier.mkdir(parents=True, exist_ok=True)
    # Écrit sous un autre nom puis renommé : un arrêt en plein milieu ne laisse
    # jamais un cache incomplet
    provisoire = chemin.with_suffix(".tmp.npy")
    np.save(provisoire, vecteurs)
    os.replace(provisoire, chemin)
    return vecteurs
