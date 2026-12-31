"""Commande « interface » : ouvre les résultats dans le navigateur."""

import argparse
import threading
import webbrowser
from pathlib import Path

import uvicorn

from ragwright.interface.serveur import creer_application
from ragwright.questions.site import ADRESSE

# Différent du port des pages de validation : les deux peuvent être ouvertes
PORT = 8766


def commande_interface(arguments: argparse.Namespace) -> None:
    """Lance le serveur, puis ouvre la page."""
    application = creer_application(Path.cwd())
    adresse = f"http://{ADRESSE}:{arguments.port}/"
    print(f"Interface ouverte : {adresse}")
    print("Garde cette fenêtre ouverte. Pour arrêter : Ctrl+C.", flush=True)
    if not arguments.sans_navigateur:
        # Un peu après le démarrage, pour que la page réponde tout de suite
        threading.Timer(1, webbrowser.open, [adresse]).start()
    uvicorn.run(application, host=ADRESSE, port=arguments.port, log_level="warning")


def ajouter_commande(commandes: argparse._SubParsersAction) -> None:
    """Ajoute la commande à celles du terminal."""
    interface = commandes.add_parser(
        "interface", help="voir les résultats dans le navigateur"
    )
    interface.add_argument("--port", type=int, default=PORT)
    interface.add_argument("--sans-navigateur", action="store_true")
    interface.set_defaults(fonction=commande_interface)
