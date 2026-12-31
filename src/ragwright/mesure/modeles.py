"""Modèles d'embeddings disponibles : harrier, et ceux ajoutés depuis l'interface.

Les modèles ajoutés sont notés dans modeles.json, avec leur version exacte. Un essai
peut donc être refait plus tard avec le même modèle.
"""

import json
import os
from datetime import datetime
from pathlib import Path

from pydantic import BaseModel, ConfigDict

from ragwright.mesure.embeddings import (
    CONSIGNE_QUESTION,
    MODELE,
    VERSION_MODELE,
)

FICHIER_MODELES = Path("modeles.json")
# Un autre tokeniseur compte plus de tokens que harrier pour le même texte : un
# passage doit rester assez loin de la limite du modèle, sinon sa fin serait ignorée
PART_LISIBLE = 0.8


class ModeleEmbeddings(BaseModel):
    """Modèle qui transforme des textes en vecteurs.

    Attributes:
        nom: Nom complet sur Hugging Face, comme « Qwen/Qwen3-Embedding-0.6B ».
        version: Version exacte des fichiers.
        licence: Licence, ou vide si le dépôt n'en donne pas.
        poids: Taille des poids, en octets.
        longueur: Nombre maximal de tokens lus par le modèle.
        consigne_question: Nom de la consigne écrite devant une question, ou None.
        consigne_passage: Nom de la consigne écrite devant un passage, ou None.
        ajoute: Date de l'ajout, ou None pour harrier.
        memoire: Mémoire maximale mesurée sur la carte graphique, en octets.
        vitesse: Passages longs transformés en une seconde, pendant la vérification.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    nom: str
    version: str
    licence: str
    poids: int
    longueur: int
    consigne_question: str | None = None
    consigne_passage: str | None = None
    ajoute: datetime | None = None
    memoire: int = 0
    vitesse: float = 0


HARRIER = ModeleEmbeddings(
    nom=MODELE,
    version=VERSION_MODELE,
    licence="mit",
    poids=1_192_133_232,
    longueur=32_768,
    consigne_question=CONSIGNE_QUESTION,
)


def lire_modeles(racine: Path) -> list[ModeleEmbeddings]:
    """Donne harrier, puis les modèles ajoutés, du plus ancien au plus récent."""
    chemin = racine / FICHIER_MODELES
    if not chemin.exists():
        return [HARRIER]
    ajoutes = json.loads(chemin.read_text(encoding="utf-8"))
    return [HARRIER, *map(ModeleEmbeddings.model_validate, ajoutes)]


def trouver_modele(racine: Path, nom: str) -> ModeleEmbeddings:
    """Trouve un modèle par son nom.

    Raises:
        ValueError: Si ce modèle n'a pas été ajouté.
    """
    for modele in lire_modeles(racine):
        if modele.nom == nom:
            return modele
    raise ValueError(f"Le modèle {nom} n'a pas été ajouté : passe par l'écran Modèles")


def ajouter_modele(racine: Path, modele: ModeleEmbeddings) -> None:
    """Note un nouveau modèle dans modeles.json.

    Raises:
        ValueError: S'il y est déjà. Changer sa version rendrait ses essais
            incomparables avec les suivants.
    """
    connus = lire_modeles(racine)
    if modele.nom in {connu.nom for connu in connus}:
        raise ValueError(f"Le modèle {modele.nom} est déjà ajouté")
    chemin = racine / FICHIER_MODELES
    contenu = [m.model_dump(mode="json") for m in [*connus[1:], modele]]
    # Écrit sous un autre nom puis renommé : un arrêt ne laisse jamais un fichier abîmé
    provisoire = chemin.with_suffix(".tmp")
    texte = json.dumps(contenu, ensure_ascii=False, indent=2) + "\n"
    provisoire.write_text(texte, encoding="utf-8", newline="\n")
    os.replace(provisoire, chemin)


def verifier_taille(modele: ModeleEmbeddings, taille: int | None) -> None:
    """Refuse des passages que le modèle ne pourrait pas lire en entier.

    Raises:
        ValueError: Si la fin des passages risque d'être ignorée.
    """
    if (taille or 0) > PART_LISIBLE * modele.longueur:
        raise ValueError(
            f"{modele.nom} lit au plus {modele.longueur} tokens : la fin des passages "
            f"de {taille} tokens risque d'être ignorée. Choisis une taille plus petite"
        )
