"""Questions écrites par la personne elle-même, avec le PDF sous les yeux."""

import json
import threading
from datetime import datetime
from http.server import ThreadingHTTPServer
from importlib.resources import files
from pathlib import Path

from pydantic import Field, ValidationError

from ragwright.essais.modele import Modele
from ragwright.questions.site import ADRESSE, SiteLocal


class QuestionEcrite(Modele):
    """Question d'une personne, avant la recherche de ses preuves.

    Attributes:
        id: Identifiant de la question.
        question: Question, comme un vrai utilisateur la poserait.
        attendu: Réponse attendue.
        document: Document où la personne a lu la réponse.
        page: Page du fichier où elle l'a lue. Sans elle, une réponse que la
            recherche ne trouve pas serait oubliée, et la mesure serait trop bonne.
        retiree: Vrai si la personne l'a retirée ensuite.
        date: Moment de l'ajout.
    """

    id: str
    question: str = Field(min_length=5)
    attendu: str = Field(min_length=1)
    document: str
    page: int = Field(ge=1)
    retiree: bool = False
    date: datetime


def lire_ecrites(chemin: Path) -> list[QuestionEcrite]:
    """Donne les questions gardées, dans l'ordre où elles ont été écrites."""
    if not chemin.exists():
        return []
    lignes = chemin.read_text(encoding="utf-8").splitlines()
    lues = [QuestionEcrite.model_validate_json(ligne) for ligne in lignes]
    return [q for q in {q.id: q for q in lues}.values() if not q.retiree]


def creer_formulaire(
    documents: list[dict], dossier_pdf: Path, chemin: Path, port: int
) -> ThreadingHTTPServer:
    """Prépare la page où la personne écrit ses questions.

    Args:
        documents: Identifiant, nom et nombre de pages de chaque document.
        dossier_pdf: Dossier des fichiers PDF.
        chemin: Fichier où écrire les questions.
        port: Port à utiliser, ou 0 pour en choisir un libre.
    """
    page = files("ragwright.questions").joinpath("ecrites.html").read_bytes()
    pages = {document["id"]: document["pages"] for document in documents}
    verrou = threading.Lock()

    def ecrire(question: QuestionEcrite) -> None:
        chemin.parent.mkdir(parents=True, exist_ok=True)
        with chemin.open("a", encoding="utf-8", newline="\n") as fichier:
            fichier.write(question.model_dump_json() + "\n")

    def compter() -> int:
        if not chemin.exists():
            return 0
        lignes = chemin.read_text(encoding="utf-8").splitlines()
        return len({json.loads(ligne)["id"] for ligne in lignes})

    class Formulaire(SiteLocal):
        """Répond à la page où l'on écrit des questions."""

        def do_GET(self) -> None:
            """Donne la page, un PDF ou les questions déjà écrites."""
            nom = self.path.removeprefix("/pdf/")
            if not self.est_local():
                self.envoyer({"erreur": "refusé"}, 403)
            elif self.path == "/":
                self.repondre(200, page, "text/html; charset=utf-8")
            elif self.path == "/questions":
                ecrites = [q.model_dump(mode="json") for q in lire_ecrites(chemin)]
                self.envoyer({"documents": documents, "questions": ecrites})
            elif nom in pages:
                contenu = (dossier_pdf / f"{nom}.pdf").read_bytes()
                self.repondre(200, contenu, "application/pdf")
            else:
                self.envoyer({"erreur": "inconnu"}, 404)

        def do_POST(self) -> None:
            """Ajoute ou retire une question, ou arrête le site."""
            corps = self.lire_corps()
            if corps is None:
                return
            if self.path == "/fin":
                self.arreter()
                return
            try:
                recu = json.loads(corps)
                with verrou:
                    if self.path == "/retirer":
                        gardees = {q.id: q for q in lire_ecrites(chemin)}
                        ecrire(gardees[recu["id"]].model_copy(update={"retiree": True}))
                    else:
                        question = QuestionEcrite(
                            id=f"m{compter() + 1:03}",
                            question=recu["question"].strip(),
                            attendu=recu["attendu"].strip(),
                            document=recu["document"],
                            page=recu["page"],
                            date=datetime.now().astimezone(),
                        )
                        if question.page > pages[question.document]:
                            raise ValueError(
                                f"Ce PDF a {pages[question.document]} pages"
                            )
                        ecrire(question)
            except ValidationError:
                self.envoyer({"erreur": "Il manque un champ, ou il est faux"}, 400)
            except ValueError as erreur:
                self.envoyer({"erreur": str(erreur)}, 400)
            except (KeyError, TypeError, AttributeError):
                self.envoyer({"erreur": "Demande incomplète"}, 400)
            else:
                self.envoyer({"ok": True})

    return ThreadingHTTPServer((ADRESSE, port), Formulaire)
