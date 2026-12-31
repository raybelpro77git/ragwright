"""Lit aussi ce qui entoure les passages trouvés.

La recherche se fait avec de petits passages, plus précis. Chacun est ensuite agrandi
des deux côtés, sans couper une phrase ni une ligne de tableau. C'est la récupération du
passage parent (« small-to-big »).
"""

from bisect import bisect_left, bisect_right
from collections.abc import Callable
from dataclasses import dataclass

from ragwright.decoupage.jetons import Jetons
from ragwright.decoupage.modele import Passage, ecrire_passage
from ragwright.documents.modele import Document, SorteBloc
from ragwright.mesure.mesurer import PassageIndexe
from ragwright.questions.modele import Zone
from ragwright.questions.proposer import lire_lignes, lire_phrases

# Au-delà, les lectures ne sont plus réunies : la réponse est déjà bien trop loin
TOKENS_REUNIS = 5000


@dataclass(frozen=True)
class Unite:
    """Partie d'un document que l'on ne coupe pas.

    Attributes:
        zone: Position dans le document.
        titre: Vrai pour un titre. Une lecture ne finit pas par un titre seul.
    """

    zone: Zone
    titre: bool


def lister_unites(document: Document) -> list[Unite]:
    """Coupe un document en phrases, en lignes et en titres."""
    unites = []
    for bloc in document.blocs:
        if bloc.sorte is SorteBloc.PARAGRAPHE:
            zones = lire_phrases(document, bloc)
        elif bloc.sorte is SorteBloc.TITRE:
            zones = [Zone(bloc.debut, bloc.fin)]
        else:
            zones = lire_lignes(document, bloc)
        unites += [Unite(zone, bloc.sorte is SorteBloc.TITRE) for zone in zones]
    return unites


def agrandir(zone: Zone, unites: list[Unite], jetons: Jetons, taille: int) -> Zone:
    """Agrandit une zone des deux côtés, jusqu'à une taille en tokens.

    Le côté qui a reçu le moins de texte passe en premier. La zone de départ reste ainsi
    au milieu.
    """
    avant = bisect_right(unites, zone.debut, key=lambda u: u.zone.fin) - 1
    apres = bisect_left(unites, zone.fin, key=lambda u: u.zone.debut)
    debut, fin = zone.debut, zone.fin
    while True:
        choix = []
        if avant >= 0:
            choix.append((jetons.compter(Zone(debut, zone.fin)), "avant"))
        if apres < len(unites):
            choix.append((jetons.compter(Zone(zone.debut, fin)), "apres"))
        for _, cote in sorted(choix, key=lambda c: c[0]):
            nouveau = (
                Zone(unites[avant].zone.debut, fin)
                if cote == "avant"
                else Zone(debut, unites[apres].zone.fin)
            )
            if jetons.compter(nouveau) <= taille:
                debut, fin = nouveau.debut, nouveau.fin
                avant -= cote == "avant"
                apres += cote == "apres"
                break
        else:
            break
    # Un titre à la fin annonce un texte qui n'est pas lu
    while fin > zone.fin and unites[apres - 1].titre:
        apres -= 1
        fin = max(zone.fin, unites[apres - 1].zone.fin)
    return Zone(debut, fin)


class Lecteur:
    """Transforme un classement de petits passages en lectures plus grandes."""

    def __init__(
        self,
        documents: dict[str, Document],
        jetons: dict[str, Jetons],
        passages: list[PassageIndexe],
        habiller: Callable[[str, Zone], Passage],
        tokeniseur: Callable[[str], list[int]],
        taille: int,
        premiers: int = 0,
    ) -> None:
        """Agrandit chaque passage une seule fois.

        Args:
            documents: Documents, rangés par identifiant.
            jetons: Tokens de chaque document.
            passages: Passages de la recherche.
            habiller: Ajoute ses titres et ses en-têtes à une zone d'un document.
            tokeniseur: Donne le début de chaque token d'un texte.
            taille: Nombre maximal de tokens d'une lecture, sans ses titres.
            premiers: Nombre de passages à agrandir pour chaque question, en partant du
                premier. 0 pour tous.
        """
        self.documents = documents
        self.passages = passages
        self.habiller = habiller
        self.tokeniseur = tokeniseur
        self.premiers = premiers
        unites = {nom: lister_unites(d) for nom, d in documents.items()}
        self.lectures = []
        for indexe in passages:
            [zone] = indexe.passage.zones
            nom = indexe.passage.document
            grande = agrandir(zone, unites[nom], jetons[nom], taille)
            self.lectures.append(self._ecrire(nom, grande))

    def _ecrire(
        self, nom: str, zone: Zone, nouveaux: int | None = None
    ) -> PassageIndexe:
        passage = self.habiller(nom, zone)
        ecrit = ecrire_passage(self.documents[nom], passage)
        return PassageIndexe(passage, ecrit, self.tokeniseur(ecrit.texte), nouveaux)

    def _se_touchent(self, nom: str, a: Zone, b: Zone) -> bool:
        premier, second = sorted((a, b))
        entre = self.documents[nom].texte[premier.fin : second.debut]
        return second.debut <= premier.fin or not entre.strip()

    def lire(
        self, classement: list[tuple[int, float]]
    ) -> list[tuple[PassageIndexe, int]]:
        """Compte ce qui est lu pour une question, sans relire deux fois le même texte.

        Un passage déjà contenu dans une lecture est sauté. Deux lectures qui se
        touchent sont réunies : seul le texte en plus est compté.

        Returns:
            Les lectures, dans l'ordre, avec le rang du passage qui les a déclenchées.
        """
        lectures: list[tuple[PassageIndexe, int]] = []
        faites: list[tuple[str, Zone, int]] = []
        total = 0
        for rang, (numero, _) in enumerate(classement):
            petit = self.premiers and rang >= self.premiers
            lecture = (self.passages if petit else self.lectures)[numero]
            if total >= TOKENS_REUNIS:
                lectures.append((lecture, rang))
                continue
            nom = lecture.passage.document
            [trouvee] = self.passages[numero].passage.zones
            if any(
                n == nom and z.debut <= trouvee.debut and trouvee.fin <= z.fin
                for n, z, _ in faites
            ):
                continue
            [zone] = lecture.passage.zones
            voisines = [
                f for f in faites if f[0] == nom and self._se_touchent(nom, f[1], zone)
            ]
            if voisines:
                zones = [zone, *(z for _, z, _ in voisines)]
                zone = Zone(min(z.debut for z in zones), max(z.fin for z in zones))
                deja = sum(tokens for _, _, tokens in voisines)
                faites = [f for f in faites if f not in voisines]
                reunie = self._ecrire(nom, zone)
                nouveaux = max(0, len(reunie.debuts) - deja)
                lecture = PassageIndexe(
                    reunie.passage, reunie.ecrit, reunie.debuts, nouveaux
                )
            faites.append((nom, zone, len(lecture.debuts)))
            total += lecture.cout
            lectures.append((lecture, rang))
        return lectures
