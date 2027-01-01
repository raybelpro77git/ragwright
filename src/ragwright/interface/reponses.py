"""Prépare les écrans Réponses et Poser une question.

L'écran Réponses montre des réponses et des notes déjà enregistrées : rien n'est demandé
à un LLM pour l'afficher. Une question libre n'a pas de réponse attendue. Le code ne
vérifie donc que ses sources et ses nombres, et la page le dit.
"""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field

from ragwright.agent.reponse import ReponseDonnee
from ragwright.documents.modele import Document
from ragwright.essais.corpus import DOSSIER_PDF, Corpus
from ragwright.essais.modele import Modele
from ragwright.interface.questions import Morceau, PageMontree, dessiner_pages
from ragwright.questions.candidats import lire_nombres
from ragwright.questions.modele import Preuve, Question, Zone
from ragwright.reponses.bilan import REUSSIS, Cas, ReponseJugee, resumer
from ragwright.reponses.finale import LigneFinale, resumer_final
from ragwright.reponses.jury import REPONDEURS, lire_groupe, rassembler
from ragwright.reponses.notes import DOSSIER, RECHERCHES, Attendue, retirer_forme
from ragwright.reponses.passages import LIMITES, PassageLu, trouver_cache

LONGUEUR_TITRE = 90
NomModele = Literal["ministral", "claude"]
Limite = Literal[500, 1000, 2000, 4000]


class LigneMesure(Modele):
    """Résultats d'un LLM avec une limite de tokens, pour un groupe.

    Attributes:
        modele: Nom court du LLM, utilisé dans les adresses.
        nom: Nom montré.
        limite: Nombre maximal de tokens lus.
        lues: Questions dont la preuve est lue.
        justes: Réponses justes.
        sans_contexte: Parmi elles, celles lues sans tout leur contexte.
        a_verifier: Parmi elles, celles dont aucune preuve connue n'est lue.
        fausses: Erreurs du LLM : la preuve est lue, la réponse n'est pas juste.
        prudentes: Erreurs du LLM : la preuve est lue, et il dit ne pas trouver.
        recherche: Erreurs de la recherche : la preuve n'est pas lue.
        pieges: Questions sans réponse.
        pieges_evites: Celles où le LLM dit ne pas trouver.
        secondes: Temps moyen d'une réponse.
    """

    modele: str
    nom: str
    limite: int
    lues: int
    justes: int
    sans_contexte: int
    a_verifier: int
    fausses: int
    prudentes: int
    recherche: int
    pieges: int
    pieges_evites: int
    secondes: float


class Mesures(Modele):
    """Tableau de l'écran Réponses.

    Attributes:
        essai: Essai dont la recherche a servi, ou None.
        questions: Questions qui ont une réponse.
        lignes: Mesures sur les questions de travail.
        finale: Totaux de la mesure finale. Aucune question cachée n'en sort.
    """

    essai: int | None
    questions: int
    lignes: list[LigneMesure]
    finale: list[LigneFinale] = []


class LigneReponse(Modele):
    """Une réponse dans la liste."""

    id: str
    texte: str
    cas: str
    piege: bool
    reussie: bool


class PassageMontre(Modele):
    """Passage lu par le LLM.

    Attributes:
        numero: Numéro que le LLM utilise pour le citer.
        titre: Première ligne utile.
        document: Nom du document.
        cite: Vrai si le LLM le cite.
        preuve: Vrai si une preuve entière est dedans.
        morceaux: Texte donné au LLM, coupé là où une preuve commence ou finit.
        pages: Adresse des pages du PDF, ou vide s'il n'est pas sur cet ordinateur.
    """

    numero: int
    titre: str
    document: str
    cite: bool
    preuve: bool
    morceaux: list[Morceau]
    pages: str


class DetailReponse(Modele):
    """Une réponse notée, avec tout ce qu'il faut pour la vérifier.

    Attributes:
        verdict: Note du juge, ou vide pour « je ne trouve pas ».
        appuyee: Vrai si les passages cités disent tout.
        analyse: Raison du juge.
        preuves: Nombre de preuves dont la page peut être montrée.
        autres: Noms courts des LLM qui ont répondu avec autant de tokens.
    """

    id: str
    texte: str
    attendu: str
    cas: str
    piege: bool
    reussie: bool
    reponse: str
    trouve: bool
    verdict: str
    appuyee: bool
    analyse: str
    passages: list[PassageMontre]
    preuves: int
    autres: list[str]


class DemandeReponse(Modele):
    """Question libre.

    Attributes:
        essai: Essai dont la recherche est reprise.
        accord: Accord pour envoyer les passages à Anthropic. Inutile en local.
    """

    texte: str = Field(min_length=5, max_length=500)
    modele: NomModele
    limite: Limite
    essai: int
    accord: bool = False


class ReponseLibre(Modele):
    """Réponse à une question libre, avec les vérifications du code.

    Attributes:
        probleme: Ce que le code refuse dans la forme de la réponse, ou vide.
        nombres: Nombres de la réponse.
        absents: Ceux qui ne sont dans aucun passage cité.
    """

    texte: str
    modele: NomModele
    nom: str
    limite: int
    essai: int
    reponse: str
    trouve: bool
    probleme: str
    nombres: list[str]
    absents: list[str]
    secondes: float
    passages: list[PassageMontre]


@lru_cache(maxsize=4)
def _preparer(
    racine: Path, corpus: str, _modifies: tuple[int, ...]
) -> tuple[
    dict[str, Attendue], dict[str, Document], dict[tuple[str, int], list[ReponseJugee]]
]:
    """Réunit les réponses notées d'un groupe, tant que rien ne change."""
    attendues, documents = lire_groupe(racine, corpus)
    mesures = {}
    for modele in REPONDEURS:
        for limite in LIMITES:
            jugees, reste, manque = rassembler(
                racine, corpus, attendues, modele, limite
            )
            # Une mesure incomplète donnerait des totaux faux
            if jugees and not reste and not manque:
                mesures[modele, limite] = jugees
    return attendues, documents, mesures


def _ouvrir(
    racine: Path, corpus: Corpus
) -> tuple[
    dict[str, Attendue], dict[str, Document], dict[tuple[str, int], list[ReponseJugee]]
]:
    """Relit les réponses seulement si un fichier a changé."""
    dossier = racine / corpus.essais / "reponses"
    fichiers = [
        trouver_cache(racine, corpus.nom, RECHERCHES[corpus.nom]),
        racine / corpus.questions,
        racine / DOSSIER / "jugements.jsonl",
        *sorted(dossier.rglob("*.jsonl")),
    ]
    modifies = tuple(f.stat().st_mtime_ns if f.exists() else 0 for f in fichiers)
    return _preparer(racine, corpus.nom, modifies)


def preparer_mesures(racine: Path, corpus: Corpus) -> Mesures:
    """Donne les résultats de chaque LLM pour un groupe.

    Un groupe sans réponses notées donne une liste vide.

    Raises:
        ValueError: Si les passages n'ont pas été préparés sur cet ordinateur.
    """
    if corpus.nom not in RECHERCHES:
        finale = resumer_final(racine, corpus)
        return Mesures(essai=None, questions=0, lignes=[], finale=finale)
    _, _, mesures = _ouvrir(racine, corpus)
    lignes = []
    questions = 0
    for (modele, limite), jugees in mesures.items():
        bilan = resumer(jugees)
        questions = bilan.questions
        lignes.append(
            LigneMesure(
                modele=modele,
                nom=REPONDEURS[modele].nom,
                limite=limite,
                lues=bilan.lues,
                justes=bilan.justes,
                sans_contexte=bilan.cas[Cas.CONTEXTE],
                a_verifier=bilan.cas[Cas.A_VERIFIER],
                fausses=bilan.cas[Cas.ERREUR_LLM],
                prudentes=bilan.cas[Cas.TROP_PRUDENT],
                recherche=bilan.cas[Cas.HONNETE] + bilan.cas[Cas.INVENTEE],
                pieges=bilan.pieges,
                pieges_evites=bilan.pieges_evites,
                secondes=round(bilan.secondes, 1),
            )
        )
    return Mesures(essai=RECHERCHES[corpus.nom], questions=questions, lignes=lignes)


def _lire_mesure(
    racine: Path, corpus: Corpus, modele: str, limite: int
) -> tuple[dict[str, Attendue], dict[str, Document], list[ReponseJugee], list[str]]:
    """Donne les réponses d'un LLM, et les LLM qu'on peut lui comparer.

    Raises:
        KeyError: Si cette mesure n'existe pas.
    """
    if corpus.nom not in RECHERCHES:
        raise KeyError(corpus.nom)
    attendues, documents, mesures = _ouvrir(racine, corpus)
    autres = [m for m, taille in mesures if taille == limite and m != modele]
    return attendues, documents, mesures[modele, limite], autres


def lister_reponses(
    racine: Path, corpus: Corpus, modele: str, limite: int
) -> list[LigneReponse]:
    """Donne toutes les réponses d'un LLM, questions puis pièges."""
    _, _, jugees, _ = _lire_mesure(racine, corpus, modele, limite)
    return [
        LigneReponse(
            id=j.question.identifiant,
            texte=j.question.texte,
            cas=j.cas.name,
            piege=not j.question.preuves,
            reussie=j.cas in REUSSIS,
        )
        for j in jugees
    ]


def _placer(passage: PassageLu, document: Document, zone: Zone) -> range | None:
    """Trouve où une zone du document est écrite dans le texte donné au LLM."""
    for debut, fin in passage.zones:
        place = passage.texte.find(document.texte[debut:fin])
        if place >= 0 and debut <= zone.debut and zone.fin <= fin:
            return range(place + zone.debut - debut, place + zone.fin - debut)
    # Un titre ou un en-tête est ajouté devant le passage
    texte = document.texte[zone.debut : zone.fin]
    place = passage.texte.find(texte)
    return range(place, place + len(texte)) if place >= 0 else None


def _colorier(
    passage: PassageLu, document: Document, preuves: tuple[Preuve, ...]
) -> list[Morceau]:
    """Coupe le texte lu là où une preuve entière commence ou finit."""
    sortes = ["texte"] * len(passage.texte)
    for preuve in preuves:
        if preuve.document != document.identifiant:
            continue
        reponse = _placer(passage, document, preuve.reponse)
        # Un contexte sans sa réponse n'explique rien
        if reponse is None:
            continue
        for zone in preuve.contextes:
            for place in _placer(passage, document, zone) or ():
                sortes[place] = "contexte"
        for place in reponse:
            sortes[place] = "reponse"
    morceaux: list[Morceau] = []
    debut = 0
    for fin in range(1, len(sortes) + 1):
        if fin == len(sortes) or sortes[fin] != sortes[debut]:
            texte = passage.texte[debut:fin]
            morceaux.append(Morceau(texte=texte, sorte=sortes[debut]))
            debut = fin
    return morceaux


def _nommer(passage: PassageLu, document: Document) -> str:
    """Donne la première ligne du passage, sans les titres ajoutés devant."""
    debut, fin = passage.zones[0]
    for ligne in document.texte[debut:fin].splitlines():
        if propre := ligne.strip("#|■- \t"):
            court = propre[:LONGUEUR_TITRE]
            return court if court == propre else court + "…"
    return document.nom


def montrer_passages(
    racine: Path,
    corpus: str,
    passages: list[PassageLu],
    cites: list[int],
    documents: dict[str, Document],
    preuves: tuple[Preuve, ...] = (),
) -> list[PassageMontre]:
    """Prépare les passages lus, dans l'ordre où le LLM les a reçus."""
    montres = []
    for numero, passage in enumerate(passages, start=1):
        document = documents[passage.document]
        debut, fin = passage.zones[0][0], passage.zones[-1][1]
        adresse = f"/api/groupes/{corpus}/passages/{passage.document}/{debut}/{fin}"
        present = (racine / DOSSIER_PDF / f"{passage.document}.pdf").exists()
        montres.append(
            PassageMontre(
                numero=numero,
                titre=_nommer(passage, document),
                document=document.nom,
                cite=numero in cites,
                preuve=passage.preuve,
                morceaux=_colorier(passage, document, preuves),
                pages=f"{adresse}/pages" if present else "",
            )
        )
    return montres


def preparer_reponse(
    racine: Path, corpus: Corpus, modele: str, limite: int, identifiant: str
) -> DetailReponse:
    """Rassemble une réponse, sa note et ce que le LLM a lu.

    Raises:
        KeyError: Si cette mesure ou cette question n'existe pas.
    """
    attendues, documents, jugees, autres = _lire_mesure(racine, corpus, modele, limite)
    jugee = {j.question.identifiant: j for j in jugees}[identifiant]
    question, donnee, note = jugee.question, jugee.donnee, jugee.jugement
    attendue = attendues[identifiant]
    return DetailReponse(
        id=identifiant,
        texte=question.texte,
        attendu=attendue.attendu,
        cas=jugee.cas.name,
        piege=not question.preuves,
        reussie=jugee.cas in REUSSIS,
        reponse=retirer_forme(donnee.reponse),
        trouve=donnee.trouve,
        verdict=note.verdict if note else "",
        appuyee=note is not None and note.appuyee == "oui",
        analyse=note.analyse if note else "",
        passages=montrer_passages(
            racine,
            corpus.nom,
            attendue.lecture.passages[limite],
            donnee.cites,
            documents,
            question.preuves,
        ),
        preuves=len(question.preuves) if _a_les_pdf(racine, question) else 0,
        autres=autres,
    )


def _a_les_pdf(racine: Path, question: Question) -> bool:
    """Dit si la page de chaque preuve peut être montrée."""
    return all(
        (racine / DOSSIER_PDF / f"{preuve.document}.pdf").exists()
        for preuve in question.preuves
    )


def verifier(
    demande: DemandeReponse,
    donnee: ReponseDonnee,
    lus: list[PassageLu],
    passages: list[PassageMontre],
) -> ReponseLibre:
    """Ajoute à une réponse ce que le code peut vérifier seul.

    Un nombre présent dans la source ne prouve rien : il peut venir de la mauvaise
    colonne. Un nombre absent est en revanche toujours suspect.
    """
    reponse = retirer_forme(donnee.reponse)
    nombres = lire_nombres(reponse) if donnee.trouve else set()
    # La question peut contenir une date que la réponse répète
    connus = lire_nombres(demande.texte).union(
        *(lire_nombres(lus[n - 1].texte) for n in donnee.cites)
    )
    return ReponseLibre(
        texte=demande.texte,
        modele=demande.modele,
        nom=REPONDEURS[demande.modele].nom,
        limite=demande.limite,
        essai=demande.essai,
        reponse=reponse,
        trouve=donnee.trouve,
        probleme=donnee.probleme,
        nombres=sorted(nombres),
        absents=sorted(nombres - connus),
        secondes=round(sum(a.secondes for a in donnee.appels), 1),
        passages=passages,
    )


def montrer_pages_passage(
    racine: Path, documents: dict[str, Document], nom: str, zone: Zone
) -> list[PageMontree]:
    """Dessine les pages d'un passage, surligné.

    Raises:
        KeyError: Si le document ou la zone n'existe pas.
        FileNotFoundError: Si le PDF n'est pas sur cet ordinateur.
    """
    document = documents[nom]
    if not 0 <= zone.debut < zone.fin <= len(document.texte):
        raise KeyError(zone)
    chemin = racine / DOSSIER_PDF / f"{nom}.pdf"
    if not chemin.exists():
        raise FileNotFoundError(chemin.name)
    return dessiner_pages(chemin, document, Preuve(nom, zone))
