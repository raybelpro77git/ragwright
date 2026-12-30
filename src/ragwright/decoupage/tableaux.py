"""Trois façons d'écrire un tableau, pour qu'une ligne se comprenne seule.

- tel quel : rien ne change ;
- en-têtes répétés : un passage qui commence au milieu d'un tableau reçoit une copie
  des lignes d'en-tête ;
- lignes réécrites : « | 0.8 | V | » devient « Maximum: 0.8; Units: V ».

La réécriture crée un nouveau document. Les stratégies le découpent sans savoir
qu'il a changé, et les preuves des questions sont déplacées avec lui.
"""

from dataclasses import dataclass, replace
from enum import StrEnum

from ragwright.documents.modele import Bloc, Document, SorteBloc
from ragwright.questions.modele import Preuve, Question, Zone


class Tableaux(StrEnum):
    """Façon d'écrire les tableaux."""

    TEL_QUEL = "tel_quel"
    ENTETES = "entetes_repetes"
    LIGNES = "lignes_reecrites"


class SorteSegment(StrEnum):
    """Ce qu'est devenue une partie du document d'origine."""

    COPIE = "copie"
    LIGNE = "ligne"
    ENTETE = "entete"  # retiré : les noms des colonnes sont dans chaque ligne


@dataclass(frozen=True)
class Segment:
    """Partie du document d'origine, avec sa nouvelle place."""

    sorte: SorteSegment
    ancien: Zone
    nouveau: Zone | None


def lister_lignes(document: Document, bloc: Bloc) -> list[Zone]:
    """Donne la zone de chaque ligne d'un tableau."""
    zones = []
    debut = bloc.debut
    for ligne in document.texte[bloc.debut : bloc.fin].split("\n"):
        zones.append(Zone(debut, debut + len(ligne)))
        debut += len(ligne) + 1
    return zones


def trouver_entete(document: Document, bloc: Bloc) -> Zone | None:
    """Donne les lignes d'en-tête d'un tableau, ou None s'il n'en a pas."""
    if bloc.sorte is not SorteBloc.TABLEAU or not bloc.lignes_entete:
        return None
    return Zone(bloc.debut, lister_lignes(document, bloc)[bloc.lignes_entete - 1].fin)


def lire_cellules(ligne: str) -> list[str]:
    """Sépare les cellules d'une ligne : "| a | b |" donne ["a", "b"]."""
    return ligne[2:-2].split(" | ")


def nommer_colonnes(entetes: list[list[str]]) -> list[str]:
    """Donne un nom à chaque colonne à partir des lignes d'en-tête.

    Une case vide d'une ligne haute fait partie de la case à sa gauche :
    « Average | | » au-dessus de « −25 | 25 » donne « Average −25 » et « Average 25 ».
    """
    completes = []
    for rang, entete in enumerate(entetes):
        ligne = list(entete)
        if rang < len(entetes) - 1:
            for i in range(1, len(ligne)):
                ligne[i] = ligne[i] or ligne[i - 1]
        completes.append(ligne)
    return [" ".join(filter(None, colonne)) for colonne in zip(*completes, strict=True)]


def _reecrire_ligne(noms: list[str], cellules: list[str]) -> str:
    """Écrit le nom de la colonne devant chaque valeur."""
    return "; ".join(
        f"{nom}: {cellule}" if nom else cellule
        for nom, cellule in zip(noms, cellules, strict=True)
        if cellule
    )


def _reecrire_tableau(document: Document, bloc: Bloc) -> list[str] | None:
    """Réécrit les lignes d'un tableau, ou renvoie None s'il faut le garder."""
    lignes = document.texte[bloc.debut : bloc.fin].split("\n")
    n = bloc.lignes_entete
    if bloc.sorte is not SorteBloc.TABLEAU or not 0 < n < len(lignes):
        return None
    cellules = [lire_cellules(ligne) for ligne in lignes]
    if len({len(rangee) for rangee in cellules}) > 1:
        return None  # une cellule contient « | » : les colonnes ne sont pas sûres
    noms = nommer_colonnes(cellules[:n])
    return [_reecrire_ligne(noms, rangee) for rangee in cellules[n:]]


class Reecriture:
    """Document dont les tableaux ont été réécrits, avec ses nouvelles positions."""

    def __init__(self, ancien: Document) -> None:
        """Réécrit tous les tableaux qui ont un en-tête.

        Args:
            ancien: Document d'origine.
        """
        self.segments: list[Segment] = []
        self._morceaux: list[str] = []
        self._longueur = 0
        blocs = []
        lu = 0
        for bloc in ancien.blocs:
            lignes = _reecrire_tableau(ancien, bloc)
            if lignes is None:
                continue
            self._copier(ancien, lu, bloc.debut)
            debut = self._longueur
            self._ajouter_tableau(ancien, bloc, lignes)
            blocs.append((bloc, Zone(debut, self._longueur)))
            lu = bloc.fin
        self._copier(ancien, lu, len(ancien.texte))

        reecrits = dict(blocs)
        self.document = Document(
            identifiant=ancien.identifiant,
            nom=ancien.nom,
            texte="".join(self._morceaux),
            blocs=tuple(self._deplacer_bloc(b, reecrits.get(b)) for b in ancien.blocs),
            titres=tuple(
                replace(t, debut=self._placer(t.debut), fin=self._placer(t.fin))
                for t in ancien.titres
            ),
        )

    def _ecrire(self, sorte: SorteSegment, ancien: Zone, texte: str) -> None:
        """Ajoute un texte au nouveau document et note d'où il vient."""
        nouveau = Zone(self._longueur, self._longueur + len(texte))
        self._morceaux.append(texte)
        self._longueur = nouveau.fin
        self.segments.append(Segment(sorte, ancien, nouveau))

    def _copier(self, ancien: Document, debut: int, fin: int) -> None:
        """Recopie une partie du document sans rien changer."""
        if debut < fin:
            zone = Zone(debut, fin)
            self._ecrire(SorteSegment.COPIE, zone, ancien.texte[debut:fin])

    def _ajouter_tableau(self, ancien: Document, bloc: Bloc, lignes: list[str]) -> None:
        """Ajoute les lignes réécrites d'un tableau."""
        n = bloc.lignes_entete
        for rang, zone in enumerate(lister_lignes(ancien, bloc)):
            if rang < n:
                self.segments.append(Segment(SorteSegment.ENTETE, zone, None))
                continue
            if rang > n:
                self._morceaux.append("\n")
                self._longueur += 1
            self._ecrire(SorteSegment.LIGNE, zone, lignes[rang - n])

    def _placer(self, position: int) -> int:
        """Donne la nouvelle place d'une position prise hors d'un tableau réécrit."""
        for segment in self.segments:
            ancien = segment.ancien
            if segment.sorte is SorteSegment.COPIE and (
                ancien.debut <= position <= ancien.fin
            ):
                return segment.nouveau.debut + position - ancien.debut
        if position >= self.segments[-1].ancien.fin:
            return self._longueur
        raise ValueError(f"Position introuvable après réécriture : {position}")

    def _deplacer_bloc(self, bloc: Bloc, reecrit: Zone | None) -> Bloc:
        """Donne la nouvelle place d'un bloc."""
        if reecrit:
            return replace(bloc, debut=reecrit.debut, fin=reecrit.fin, lignes_entete=0)
        debut = self._placer(bloc.debut)
        return replace(bloc, debut=debut, fin=debut + bloc.fin - bloc.debut)

    def _deplacer_zone(self, zone: Zone) -> Zone | None:
        """Donne la nouvelle place d'une zone, ou None pour une ligne d'en-tête.

        Raises:
            ValueError: Si la zone est à cheval sur plusieurs lignes d'un tableau.
        """
        touches = [
            s
            for s in self.segments
            if s.ancien.debut < zone.fin and zone.debut < s.ancien.fin
        ]
        if all(s.sorte is SorteSegment.ENTETE for s in touches):
            return None
        if len(touches) > 1:
            raise ValueError(f"Zone à cheval sur plusieurs lignes : {zone}")
        (segment,) = touches
        if segment.sorte is SorteSegment.LIGNE:
            return segment.nouveau  # la ligne entière, pour ne rien accepter de trop
        debut = segment.nouveau.debut + zone.debut - segment.ancien.debut
        return Zone(debut, debut + zone.fin - zone.debut)

    def deplacer_preuve(self, preuve: Preuve, ancien: Document) -> Preuve:
        """Donne la preuve avec ses nouvelles positions.

        Un en-tête n'est plus un contexte à part : ses noms sont écrits dans la
        ligne qui répond.

        Args:
            preuve: Preuve dans le document d'origine.
            ancien: Document d'origine.

        Raises:
            ValueError: Si l'en-tête vient d'un autre tableau que la réponse.
        """
        contextes = []
        for zone in preuve.contextes:
            nouvelle = self._deplacer_zone(zone)
            if nouvelle:
                contextes.append(nouvelle)
            elif not any(
                b.debut <= zone.debut and preuve.reponse.fin <= b.fin
                for b in ancien.blocs
            ):
                raise ValueError(f"En-tête d'un autre tableau : {preuve}")
        return Preuve(
            preuve.document,
            self._deplacer_zone(preuve.reponse) or preuve.reponse,
            tuple(contextes),
        )


def deplacer_question(
    question: Question,
    reecritures: dict[str, Reecriture],
    documents: dict[str, Document],
) -> Question:
    """Donne une question dont les preuves suivent les documents réécrits.

    Args:
        question: Question avec ses preuves d'origine.
        reecritures: Documents réécrits, rangés par identifiant.
        documents: Documents d'origine, rangés par identifiant.
    """
    return replace(
        question,
        preuves=tuple(
            reecritures[p.document].deplacer_preuve(p, documents[p.document])
            for p in question.preuves
        ),
    )
