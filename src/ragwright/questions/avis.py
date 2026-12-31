"""Avis d'une personne sur les questions d'un projet, enregistrés un par un.

Le site de validation tourne seulement sur l'ordinateur de la personne. Chaque clic est
écrit tout de suite dans « avis.jsonl » : on peut fermer la page et reprendre plus tard.
"""

import json
import threading
import webbrowser
from collections.abc import Callable
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib.resources import files
from pathlib import Path

from pydantic import Field, ValidationError

from ragwright.essais.modele import Modele

ADRESSE = "127.0.0.1"
PORT = 8765
# Après cinq minutes sans clic, la personne a sans doute fait une pause
PAUSE_SECONDES = 300
TAILLE_MAXIMUM = 100_000


class Avis(Modele):
    """Avis sur une question, avec ce que la personne a changé.

    Attributes:
        id: Identifiant de la question.
        avis: « acceptée », « à corriger » ou « refusée ».
        question: Question, peut-être réécrite.
        attendu: Réponse attendue, peut-être réécrite.
        preuves_retirees: Places des preuves jugées fausses, à partir de 0.
        contextes_retires: Pour chaque preuve, places des contextes inutiles.
        remarque: Raison d'un refus ou d'une correction.
        date: Moment du clic.
    """

    id: str
    avis: str = Field(pattern="^(acceptée|à corriger|refusée)$")
    question: str = Field(min_length=1)
    attendu: str = Field(min_length=1)
    preuves_retirees: list[int] = []
    contextes_retires: dict[int, list[int]] = {}
    remarque: str = ""
    date: datetime


class Correction(Modele):
    """Correction d'une question, décidée après la première validation.

    Les premiers avis ne changent jamais : le premier bilan reste vrai.

    Attributes:
        id: Identifiant de la question.
        refusee: Vrai si la question est finalement refusée.
        preuves_retirees: Places des autres preuves à retirer, à partir de 0.
        contextes_ajoutes: Pour chaque preuve, zones à ajouter aux contextes.
        raison: Pourquoi cette correction.
    """

    id: str
    refusee: bool = False
    preuves_retirees: list[int] = []
    contextes_ajoutes: dict[int, list[tuple[int, int]]] = {}
    raison: str = Field(min_length=1)


def lire_corrections(chemin: Path) -> dict[str, Correction]:
    """Donne les corrections de chaque question, s'il y en a."""
    if not chemin.exists():
        return {}
    lignes = chemin.read_text(encoding="utf-8").splitlines()
    corrections = [Correction.model_validate_json(ligne) for ligne in lignes]
    return {c.id: c for c in corrections}


def corriger(
    fiche: dict, avis: Avis, correction: Correction | None
) -> tuple[dict, Avis]:
    """Donne la fiche et l'avis d'une question après sa correction."""
    if correction is None:
        return fiche, avis
    preuves = [
        {
            **preuve,
            # À la fin, pour ne pas changer la place des contextes déjà jugés
            "contextes": [
                *preuve["contextes"],
                *map(list, correction.contextes_ajoutes.get(place, [])),
            ],
        }
        for place, preuve in enumerate(fiche["preuves"])
    ]
    retirees = sorted({*avis.preuves_retirees, *correction.preuves_retirees})
    decision = "refusée" if correction.refusee else "acceptée"
    return {**fiche, "preuves": preuves}, avis.model_copy(
        update={"avis": decision, "preuves_retirees": retirees}
    )


def lire_avis(chemin: Path) -> dict[str, Avis]:
    """Donne le dernier avis de chaque question."""
    if not chemin.exists():
        return {}
    lignes = chemin.read_text(encoding="utf-8").splitlines()
    avis = [Avis.model_validate_json(ligne) for ligne in lignes]
    return {a.id: a for a in avis}


def compter_secondes(chemin: Path) -> float:
    """Mesure le temps passé à valider, sans compter les longues pauses."""
    if not chemin.exists():
        return 0
    lignes = chemin.read_text(encoding="utf-8").splitlines()
    dates = [Avis.model_validate_json(ligne).date for ligne in lignes]
    ecarts = [
        (apres - avant).total_seconds()
        for avant, apres in zip(dates, dates[1:], strict=False)
    ]
    return sum(ecart for ecart in ecarts if ecart <= PAUSE_SECONDES)


def appliquer_avis(fiche: dict, avis: Avis) -> dict:
    """Donne la fiche d'une question acceptée, avec les changements de la personne.

    Raises:
        ValueError: Si toutes les preuves ont été retirées.
    """
    preuves = []
    for place, preuve in enumerate(fiche["preuves"]):
        if place in avis.preuves_retirees:
            continue
        retires = avis.contextes_retires.get(place, [])
        contextes = [c for i, c in enumerate(preuve["contextes"]) if i not in retires]
        preuves.append({**preuve, "contextes": contextes})
    if not preuves:
        raise ValueError(f"{avis.id} n'a plus aucune preuve : refuse-la plutôt")
    return {
        **fiche,
        "question": avis.question,
        "attendu": avis.attendu,
        "preuves": preuves,
        "avis": "acceptée",
    }


def est_intacte(fiche: dict, avis: Avis) -> bool:
    """Dit si la question a été acceptée sans rien changer d'important.

    Retirer une preuve ajoutée ensuite n'est pas une correction : elle était proposée
    pour être triée.
    """
    return (
        avis.avis == "acceptée"
        and avis.question == fiche["question"]
        and avis.attendu == fiche["attendu"]
        and 0 not in avis.preuves_retirees
        and not avis.contextes_retires.get(0)
    )


def creer_serveur(
    resumes: list[dict], detailler: Callable[[str], dict], chemin: Path, port: int
) -> ThreadingHTTPServer:
    """Prépare le site de validation, ouvert seulement sur cet ordinateur.

    Args:
        resumes: Identifiant de chaque question, dans l'ordre.
        detailler: Donne tout ce qu'il faut montrer pour une question.
        chemin: Fichier des avis.
        port: Port à utiliser, ou 0 pour en choisir un libre.
    """
    page = files("ragwright.questions").joinpath("avis.html").read_bytes()
    connus = {resume["id"] for resume in resumes}
    verrou = threading.Lock()
    details: dict[str, dict] = {}

    def lire_details(identifiant: str) -> dict:
        # La lecture d'un PDF ne se fait qu'une à la fois
        with verrou:
            if identifiant not in details:
                details[identifiant] = detailler(identifiant)
            return details[identifiant]

    class Site(BaseHTTPRequestHandler):
        """Répond à la page de validation."""

        def _repondre(self, code: int, contenu: bytes, sorte: str) -> None:
            self.send_response(code)
            self.send_header("Content-Type", f"{sorte}; charset=utf-8")
            self.send_header("Content-Length", str(len(contenu)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(contenu)

        def _envoyer(self, objet: object, code: int = 200) -> None:
            texte = json.dumps(objet, ensure_ascii=False)
            self._repondre(code, texte.encode(), "application/json")

        def _est_local(self) -> bool:
            """Refuse un autre site ouvert dans le même navigateur."""
            hote = self.headers.get("Host", "")
            origine = self.headers.get("Origin")
            port = self.server.server_port
            permis = {f"{ADRESSE}:{port}", f"localhost:{port}"}
            return hote in permis and (
                origine is None or origine.removeprefix("http://") in permis
            )

        def do_GET(self) -> None:
            """Donne la page, la liste des questions ou une question."""
            if not self._est_local():
                self._envoyer({"erreur": "refusé"}, 403)
            elif self.path == "/":
                self._repondre(200, page, "text/html")
            elif self.path == "/questions":
                avis = lire_avis(chemin)
                self._envoyer(
                    [
                        resume
                        | {
                            "avis": avis[resume["id"]].model_dump(mode="json")
                            if resume["id"] in avis
                            else None
                        }
                        for resume in resumes
                    ]
                )
            elif self.path.removeprefix("/question/") in connus:
                self._envoyer(lire_details(self.path.removeprefix("/question/")))
            else:
                self._envoyer({"erreur": "inconnu"}, 404)

        def do_POST(self) -> None:
            """Enregistre un avis, ou arrête le site."""
            taille = int(self.headers.get("Content-Length") or 0)
            sorte = self.headers.get("Content-Type", "")
            if (
                not self._est_local()
                or sorte != "application/json"
                or taille > TAILLE_MAXIMUM
            ):
                self._envoyer({"erreur": "refusé"}, 403)
                return
            corps = self.rfile.read(taille)
            if self.path == "/fin":
                self._envoyer({"ok": True})
                threading.Thread(target=self.server.shutdown).start()
                return
            try:
                recu = json.loads(corps)
                avis = Avis(**{**recu, "date": datetime.now().astimezone()})
            except (ValueError, TypeError, ValidationError) as erreur:
                self._envoyer({"erreur": str(erreur)}, 400)
                return
            if avis.id not in connus:
                self._envoyer({"erreur": "inconnu"}, 404)
                return
            with verrou, chemin.open("a", encoding="utf-8", newline="\n") as fichier:
                fichier.write(avis.model_dump_json() + "\n")
            self._envoyer({"ok": True})

        def log_message(self, *_: object) -> None:
            """N'écrit rien dans le terminal à chaque clic."""

    return ThreadingHTTPServer((ADRESSE, port), Site)


def ouvrir_site(serveur: ThreadingHTTPServer) -> None:
    """Ouvre le navigateur et attend que la personne ait fini."""
    adresse = f"http://{ADRESSE}:{serveur.server_port}/"
    print(f"Page ouverte : {adresse}")
    print("Clique sur « J'ai fini » dans la page, ou fais Ctrl+C ici.", flush=True)
    webbrowser.open(adresse)
    try:
        serveur.serve_forever()
    except KeyboardInterrupt:
        print("\nArrêté. Tes réponses sont enregistrées.")
    finally:
        serveur.server_close()
