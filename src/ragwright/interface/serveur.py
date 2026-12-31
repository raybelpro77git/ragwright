"""Serveur de l'interface, ouvert seulement sur l'ordinateur de la personne.

Les adresses commencent toutes par « /api ». Lire ne modifie rien. Une action demande un
envoi de la page elle-même : un autre site ouvert dans le navigateur est refusé.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.base import RequestResponseEndpoint
from starlette.responses import Response

from ragwright.essais.corpus import CORPUS, Corpus
from ragwright.essais.modele import Modele
from ragwright.essais.projets import charger_projets
from ragwright.interface.questions import (
    DetailQuestion,
    LigneQuestion,
    PageMontree,
    lister_questions,
    montrer_pages,
    ouvrir_documents,
    preparer_question,
    trouver_fiche,
)
from ragwright.interface.resultats import (
    Groupe,
    Resultats,
    lister_groupes,
    preparer_resultats,
)
from ragwright.interface.travaux import (
    Demande,
    DemandeModele,
    Lanceur,
    Outils,
    Travail,
)
from ragwright.mesure.catalogue import Carte, Examen
from ragwright.mesure.modeles import ModeleEmbeddings, lire_modeles

DOSSIER_PAGE = Path("interface/dist")


@contextmanager
def _expliquer_refus() -> Iterator[None]:
    """Change une erreur du code en réponse que la page peut montrer."""
    try:
        yield
    except KeyError as erreur:
        raise HTTPException(404, "Cet essai ou cette question n'existe pas") from erreur
    except FileNotFoundError as erreur:
        raise HTTPException(
            409, "Les documents de cet essai ne sont pas sur cet ordinateur"
        ) from erreur
    except ValueError as erreur:
        raise HTTPException(409, str(erreur)) from erreur


class Modeles(Modele):
    """Écran Modèles : la carte graphique et les modèles disponibles."""

    carte: Carte | None
    modeles: list[ModeleEmbeddings]


async def _refuser_autres_sites(
    demande: Request, suite: RequestResponseEndpoint
) -> Response:
    """Accepte une action seulement si elle vient de la page.

    Un autre site peut envoyer une demande à cet ordinateur. Le navigateur dit alors
    d'où elle vient, et n'envoie pas de JSON sans demander avant.
    """
    if demande.method not in ("GET", "HEAD"):
        page = f"http://{demande.headers.get('host', '')}"
        sorte = demande.headers.get("content-type", "").split(";")[0]
        if demande.headers.get("origin") != page or sorte != "application/json":
            return JSONResponse({"detail": "Action refusée"}, 403)
    return await suite(demande)


def creer_application(racine: Path, outils: Outils | None = None) -> FastAPI:
    """Crée le serveur.

    Args:
        racine: Dossier du projet, avec les essais et la page construite.
        outils: Modèles à utiliser, ou None pour les vrais.

    Raises:
        FileNotFoundError: Si la page n'a pas encore été construite.
    """
    page = racine / DOSSIER_PAGE
    if not (page / "index.html").exists():
        raise FileNotFoundError(
            "La page n'est pas construite. Dans le dossier « interface », lance "
            "« npm install », puis « npm run build »"
        )
    application = FastAPI(title="ragwright", docs_url=None, redoc_url=None)
    lanceur = Lanceur(racine, outils or Outils())
    application.middleware("http")(_refuser_autres_sites)
    # Un site ouvert dans le même navigateur ne peut pas lire les résultats
    application.add_middleware(
        TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"]
    )

    def trouver_corpus(nom: str) -> Corpus:
        charger_projets(racine)
        if nom not in CORPUS:
            raise HTTPException(404, f"Groupe inconnu : {nom}")
        return CORPUS[nom]

    @application.get("/api/groupes")
    def donner_groupes() -> list[Groupe]:
        charger_projets(racine)
        return lister_groupes(racine)

    @application.get("/api/groupes/{nom}/resultats")
    def donner_resultats(nom: str) -> Resultats:
        return preparer_resultats(racine, trouver_corpus(nom))

    @application.get("/api/groupes/{nom}/essais/{numero}/questions")
    def donner_questions(nom: str, numero: int) -> list[LigneQuestion]:
        corpus = trouver_corpus(nom)
        with _expliquer_refus():
            atelier = ouvrir_documents(racine, corpus)
            return lister_questions(atelier, trouver_fiche(atelier, numero))

    @application.get("/api/groupes/{nom}/essais/{numero}/questions/{question}")
    def donner_question(nom: str, numero: int, question: str) -> DetailQuestion:
        corpus = trouver_corpus(nom)
        with _expliquer_refus():
            atelier = ouvrir_documents(racine, corpus)
            fiche = trouver_fiche(atelier, numero)
            return preparer_question(atelier, fiche, question)

    @application.get("/api/groupes/{nom}/questions/{question}/preuves/{rang}/pages")
    def donner_pages(nom: str, question: str, rang: int) -> list[PageMontree]:
        corpus = trouver_corpus(nom)
        with _expliquer_refus():
            return montrer_pages(ouvrir_documents(racine, corpus), question, rang)

    @application.post("/api/groupes/{nom}/essais")
    def lancer(nom: str, demande: Demande) -> Travail:
        corpus = trouver_corpus(nom)
        with _expliquer_refus():
            return lanceur.lancer(corpus, demande)

    @application.get("/api/modeles")
    def donner_modeles() -> Modeles:
        return Modeles(carte=lanceur.outils.lire_carte(), modeles=lire_modeles(racine))

    @application.get("/api/modeles/examen")
    def examiner(nom: str) -> Examen:
        with _expliquer_refus():
            return lanceur.examiner(nom)

    @application.post("/api/modeles")
    def ajouter(demande: DemandeModele) -> Travail:
        with _expliquer_refus():
            return lanceur.ajouter(demande)

    @application.get("/api/travail")
    def donner_travail() -> Travail | None:
        return lanceur.lire()

    @application.post("/api/travail/arret")
    def arreter() -> Travail | None:
        lanceur.arreter()
        return lanceur.lire()

    application.mount("/", StaticFiles(directory=page, html=True))
    return application
