"""Serveur de l'interface, ouvert seulement sur l'ordinateur de la personne.

Les adresses commencent toutes par « /api ». Lire ne modifie rien. Une action demande un
envoi de la page elle-même : un autre site ouvert dans le navigateur est refusé.
"""

import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Annotated

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool
from starlette.middleware.base import RequestResponseEndpoint
from starlette.responses import Response

from ragwright.essais.corpus import CORPUS, Corpus
from ragwright.essais.modele import Modele
from ragwright.essais.projets import Projet, charger_projets, lire_projet
from ragwright.interface.projets import (
    TAILLE_MAXIMUM,
    DemandeAccord,
    DemandeObjectif,
    EtatProjet,
    NouveauProjet,
    creer,
    decrire_projet,
    donner_accord,
    ecrire_objectif,
    finir_validation,
    preparer_validation,
    verifier_ecriture,
)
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
from ragwright.interface.reponses import (
    DemandeReponse,
    DetailReponse,
    LigneReponse,
    Mesures,
    lister_reponses,
    montrer_pages_passage,
    preparer_mesures,
    preparer_reponse,
)
from ragwright.interface.resultats import (
    TITRES,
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
from ragwright.preparation import A_VALIDER
from ragwright.questions.avis import Validation
from ragwright.questions.modele import Zone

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
        # Un PDF déposé est envoyé tel quel. Le navigateur demande aussi avant
        permis = {"application/json", "application/pdf"}
        if demande.headers.get("origin") != page or sorte not in permis:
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

    @application.get("/api/groupes/{nom}/reponses")
    def donner_mesures(nom: str) -> Mesures:
        corpus = trouver_corpus(nom)
        with _expliquer_refus():
            return preparer_mesures(racine, corpus)

    @application.get("/api/groupes/{nom}/reponses/{modele}/{limite}")
    def donner_reponses(nom: str, modele: str, limite: int) -> list[LigneReponse]:
        corpus = trouver_corpus(nom)
        with _expliquer_refus():
            return lister_reponses(racine, corpus, modele, limite)

    @application.get("/api/groupes/{nom}/reponses/{modele}/{limite}/{question}")
    def donner_reponse(
        nom: str, modele: str, limite: int, question: str
    ) -> DetailReponse:
        corpus = trouver_corpus(nom)
        with _expliquer_refus():
            return preparer_reponse(racine, corpus, modele, limite, question)

    @application.get("/api/groupes/{nom}/passages/{document}/{debut}/{fin}/pages")
    def donner_pages_passage(
        nom: str, document: str, debut: int, fin: int
    ) -> list[PageMontree]:
        corpus = trouver_corpus(nom)
        with _expliquer_refus():
            documents = ouvrir_documents(racine, corpus).documents
            return montrer_pages_passage(racine, documents, document, Zone(debut, fin))

    @application.post("/api/groupes/{nom}/question")
    def repondre(nom: str, demande: DemandeReponse) -> Travail:
        corpus = trouver_corpus(nom)
        with _expliquer_refus():
            return lanceur.repondre(corpus, demande)

    @application.post("/api/groupes/{nom}/essais")
    def lancer(nom: str, demande: Demande) -> Travail:
        corpus = trouver_corpus(nom)
        with _expliquer_refus():
            return lanceur.lancer(corpus, demande)

    @application.post("/api/projets")
    async def deposer(
        demande: Request, choix: Annotated[NouveauProjet, Query()]
    ) -> Travail:
        if demande.headers.get("content-type") != "application/pdf":
            raise HTTPException(422, "Envoie un PDF")
        with tempfile.TemporaryDirectory() as dossier:
            pdf = Path(dossier) / "depot.pdf"
            taille = 0
            with pdf.open("wb") as fichier:
                async for morceau in demande.stream():
                    taille += len(morceau)
                    if taille > TAILLE_MAXIMUM:
                        raise HTTPException(413, "Ce PDF dépasse 100 Mo")
                    fichier.write(morceau)
            return await run_in_threadpool(commencer_projet, choix, pdf)

    def commencer_projet(choix: NouveauProjet, pdf: Path) -> Travail:
        charger_projets(racine)
        with _expliquer_refus():
            lanceur.verifier_libre()
            return lanceur.lire_projet(creer(racine, choix, pdf))

    def trouver_projet(nom: str) -> Projet:
        trouver_corpus(nom)
        with _expliquer_refus():
            return lire_projet(racine, nom)

    @application.get("/api/projets/{nom}")
    def donner_projet(nom: str) -> EtatProjet | None:
        """Donne None pour un groupe fourni avec ragwright, qui n'est pas un projet."""
        trouver_corpus(nom)
        if nom in TITRES:
            return None
        return decrire_projet(racine, nom)

    @application.post("/api/projets/{nom}/lecture")
    def relire(nom: str) -> Travail:
        projet = trouver_projet(nom)
        with _expliquer_refus():
            return lanceur.lire_projet(projet)

    @application.post("/api/projets/{nom}/accord")
    def accepter(nom: str, _: DemandeAccord) -> None:
        donner_accord(racine, trouver_projet(nom))

    @application.post("/api/projets/{nom}/questions")
    def ecrire(nom: str) -> Travail:
        projet = trouver_projet(nom)
        with _expliquer_refus():
            verifier_ecriture(racine, projet)
            return lanceur.ecrire_questions(projet)

    @application.post("/api/projets/{nom}/essai")
    def essayer_projet(nom: str) -> Travail:
        trouver_projet(nom)
        with _expliquer_refus():
            return lanceur.lancer_premier(trouver_corpus(nom))

    @application.post("/api/projets/{nom}/objectif")
    def viser(nom: str, demande: DemandeObjectif) -> None:
        trouver_projet(nom)
        with _expliquer_refus():
            ecrire_objectif(racine, nom, demande)

    validations: dict[tuple[str, int], Validation] = {}

    def valider(nom: str) -> Validation:
        """Garde une validation ouverte : les pages du PDF sont longues à dessiner."""
        projet = trouver_projet(nom)
        with _expliquer_refus():
            chemin = racine / projet.dossier / A_VALIDER
            cle = (nom, chemin.stat().st_mtime_ns if chemin.exists() else 0)
            if cle not in validations:
                validations[cle] = preparer_validation(racine, nom)
            return validations[cle]

    @application.get("/valider/{nom}/", response_class=HTMLResponse)
    def ouvrir_validation(nom: str) -> bytes:
        return valider(nom).page

    @application.get("/valider/{nom}/questions")
    def lister_validation(nom: str) -> list[dict]:
        return valider(nom).lister()

    @application.get("/valider/{nom}/question/{question}")
    def lire_validation(nom: str, question: str) -> dict:
        with _expliquer_refus():
            return valider(nom).lire(question)

    @application.post("/valider/{nom}/avis")
    def juger(nom: str, avis: dict) -> None:
        with _expliquer_refus():
            valider(nom).juger(avis)

    @application.post("/valider/{nom}/fin")
    def finir(nom: str) -> dict[str, int]:
        trouver_projet(nom)
        with _expliquer_refus():
            return finir_validation(racine, nom)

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
