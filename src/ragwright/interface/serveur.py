"""Serveur de l'interface, ouvert seulement sur l'ordinateur de la personne.

Il lit les fichiers et ne modifie rien. Les adresses commencent toutes par « /api » :
les actions d'une prochaine version pourront s'ajouter à côté, sans changer celles-ci.
"""

from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.staticfiles import StaticFiles

from ragwright.essais.corpus import CORPUS
from ragwright.essais.projets import charger_projets
from ragwright.interface.resultats import (
    Groupe,
    Resultats,
    lister_groupes,
    preparer_resultats,
)

DOSSIER_PAGE = Path("interface/dist")


def creer_application(racine: Path) -> FastAPI:
    """Crée le serveur.

    Args:
        racine: Dossier du projet, avec les essais et la page construite.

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
    # Un site ouvert dans le même navigateur ne peut pas lire les résultats
    application.add_middleware(
        TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"]
    )

    @application.get("/api/groupes")
    def donner_groupes() -> list[Groupe]:
        charger_projets(racine)
        return lister_groupes(racine)

    @application.get("/api/groupes/{nom}/resultats")
    def donner_resultats(nom: str) -> Resultats:
        charger_projets(racine)
        if nom not in CORPUS:
            raise HTTPException(404, f"Groupe inconnu : {nom}")
        return preparer_resultats(racine, CORPUS[nom])

    application.mount("/", StaticFiles(directory=page, html=True))
    return application
