"""Page locale où une personne donne son avis, une fiche à la fois.

Elle sert à valider les questions sans réponse, puis à noter les réponses. Chaque clic
est enregistré tout de suite : on peut s'arrêter et reprendre.
"""

import json
import threading
from collections.abc import Callable
from datetime import datetime
from http.server import ThreadingHTTPServer
from importlib.resources import files
from pathlib import Path
from typing import Literal

from pydantic import Field

from ragwright.essais.modele import Modele
from ragwright.questions.site import ADRESSE, SiteLocal

Ton = Literal["ok", "milieu", "non", "neutre"]


class Choix(Modele):
    """Réponse possible à une question posée à la personne."""

    valeur: str
    texte: str
    ton: Ton


class Champ(Modele):
    """Question posée à la personne pour chaque fiche."""

    nom: str
    titre: str
    choix: list[Choix]


class Bloc(Modele):
    """Texte montré à la personne.

    Attributes:
        titre: Titre du bloc.
        texte: Texte, avec ses tableaux.
        ton: Couleur du bord.
        important: Vrai pour un texte plus gros.
        marque: Partie du texte à surligner, ou rien.
    """

    titre: str
    texte: str
    ton: Ton = "neutre"
    important: bool = False
    marque: str = ""


class FicheAvis(Modele):
    """Ce que la personne voit pour donner son avis.

    Attributes:
        id: Identifiant, jamais montré s'il dit d'où vient la fiche.
        gauche: Ce qu'il faut juger.
        droite: Ce qui permet de juger.
        pdf: Identifiant du PDF à ouvrir, ou rien.
        page: Page où l'ouvrir.
    """

    id: str
    gauche: list[Bloc]
    droite: list[Bloc]
    pdf: str = ""
    page: int = 1


class AvisDonne(Modele):
    """Avis d'une personne sur une fiche."""

    id: str
    valeurs: dict[str, str]
    remarque: str = ""
    secondes: float = Field(ge=0)
    date: datetime


def lire_avis(chemin: Path) -> dict[str, AvisDonne]:
    """Donne le dernier avis de chaque fiche."""
    if not chemin.exists():
        return {}
    lignes = chemin.read_text(encoding="utf-8").splitlines()
    avis = [AvisDonne.model_validate_json(ligne) for ligne in lignes]
    return {a.id: a for a in avis}


def enregistrer_avis(
    recu: dict, champs: list[Champ], noms: set[str], chemin: Path
) -> None:
    """Vérifie un avis, puis l'écrit à la fin du fichier.

    Raises:
        ValueError: Si la fiche n'existe pas, ou si un choix manque ou est inconnu.
    """
    avis = AvisDonne.model_validate(recu | {"date": datetime.now().astimezone()})
    attendus = {c.nom: {choix.valeur for choix in c.choix} for c in champs}
    if avis.id not in noms:
        raise ValueError("Fiche inconnue")
    if avis.valeurs.keys() != attendus.keys():
        raise ValueError("Il manque un choix")
    if any(valeur not in attendus[nom] for nom, valeur in avis.valeurs.items()):
        raise ValueError("Choix inconnu")
    chemin.parent.mkdir(parents=True, exist_ok=True)
    with chemin.open("a", encoding="utf-8", newline="\n") as fichier:
        fichier.write(avis.model_dump_json() + "\n")


def creer_site(
    titre: str,
    champs: list[Champ],
    fiches: list[FicheAvis],
    chemin: Path,
    trouver_pdf: Callable[[str], Path],
    port: int,
) -> ThreadingHTTPServer:
    """Prépare la page, ouverte seulement sur cet ordinateur.

    Args:
        titre: Titre de la page.
        champs: Questions posées pour chaque fiche.
        fiches: Fiches, dans l'ordre.
        chemin: Fichier des avis.
        trouver_pdf: Donne le fichier d'un PDF.
        port: Port à utiliser, ou 0 pour en choisir un libre.
    """
    page = files("ragwright.reponses").joinpath("fiches.html").read_bytes()
    noms = {fiche.id for fiche in fiches}
    pdfs = {fiche.pdf for fiche in fiches if fiche.pdf}
    verrou = threading.Lock()

    class Site(SiteLocal):
        """Répond à la page des avis."""

        def do_GET(self) -> None:
            """Donne la page, toutes les fiches ou un PDF."""
            nom = self.path.removeprefix("/pdf/")
            if not self.est_local():
                self.envoyer({"erreur": "refusé"}, 403)
            elif self.path == "/":
                self.repondre(200, page, "text/html; charset=utf-8")
            elif self.path == "/fiches":
                avis = lire_avis(chemin)
                self.envoyer(
                    {
                        "titre": titre,
                        "champs": [c.model_dump() for c in champs],
                        "fiches": [f.model_dump() for f in fiches],
                        "avis": {
                            n: a.model_dump(mode="json")
                            for n, a in avis.items()
                            if n in noms
                        },
                    }
                )
            elif nom in pdfs:
                self.repondre(200, trouver_pdf(nom).read_bytes(), "application/pdf")
            else:
                self.envoyer({"erreur": "inconnu"}, 404)

        def do_POST(self) -> None:
            """Enregistre un avis, ou arrête le site."""
            corps = self.lire_corps()
            if corps is None:
                return
            if self.path == "/fin":
                self.arreter()
                return
            try:
                with verrou:
                    enregistrer_avis(json.loads(corps), champs, noms, chemin)
            except (ValueError, TypeError) as erreur:
                self.envoyer({"erreur": str(erreur)}, 400)
            else:
                self.envoyer({"ok": True})

    return ThreadingHTTPServer((ADRESSE, port), Site)
