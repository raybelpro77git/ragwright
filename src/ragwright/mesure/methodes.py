"""Façons de chercher les passages : par le sens, par les mots, puis en relisant."""

from enum import StrEnum


class Recherche(StrEnum):
    """Ce qui classe tous les passages."""

    SENS = "sens"
    MOTS = "mots"
    FUSION = "fusion"


class Reranker(StrEnum):
    """Modèle qui relit les premiers passages, ou aucun."""

    AUCUN = "aucun"
    BGE = "bge"
    QWEN = "qwen"
