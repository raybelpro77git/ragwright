"""Petit site ouvert seulement sur l'ordinateur de la personne."""

import json
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ADRESSE = "127.0.0.1"
PORT = 8765
TAILLE_MAXIMUM = 100_000


class SiteLocal(BaseHTTPRequestHandler):
    """Répond à une page locale, et refuse les autres sites."""

    def repondre(self, code: int, contenu: bytes, sorte: str) -> None:
        """Envoie un contenu, sans qu'il reste dans le navigateur."""
        self.send_response(code)
        self.send_header("Content-Type", sorte)
        self.send_header("Content-Length", str(len(contenu)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(contenu)

    def envoyer(self, objet: object, code: int = 200) -> None:
        """Envoie des données à la page."""
        texte = json.dumps(objet, ensure_ascii=False)
        self.repondre(code, texte.encode(), "application/json; charset=utf-8")

    def est_local(self) -> bool:
        """Refuse un autre site ouvert dans le même navigateur."""
        hote = self.headers.get("Host", "")
        origine = self.headers.get("Origin")
        port = self.server.server_port
        permis = {f"{ADRESSE}:{port}", f"localhost:{port}"}
        return hote in permis and (
            origine is None or origine.removeprefix("http://") in permis
        )

    def lire_corps(self) -> bytes | None:
        """Lit ce que la page envoie, ou refuse la demande et donne None."""
        taille = int(self.headers.get("Content-Length") or 0)
        sorte = self.headers.get("Content-Type", "")
        if (
            not self.est_local()
            or sorte != "application/json"
            or taille > TAILLE_MAXIMUM
        ):
            self.envoyer({"erreur": "refusé"}, 403)
            return None
        return self.rfile.read(taille)

    def arreter(self) -> None:
        """Arrête le site après avoir répondu."""
        self.envoyer({"ok": True})
        threading.Thread(target=self.server.shutdown).start()

    def log_message(self, *_: object) -> None:
        """N'écrit rien dans le terminal à chaque clic."""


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
