"""Mesure les réponses une seule fois, sur des documents qui n'ont rien réglé.

Tout est choisi dans docs/plan-reponses.md avant la mesure. Ce qui est affiché ou écrit
dans le bilan ne permet pas de retrouver une question cachée : ce sont des totaux.
"""

from collections.abc import Callable
from datetime import datetime
from pathlib import Path

from ragwright.agent.juge import Jugement, juger
from ragwright.agent.llm import Llm, traiter_ensemble
from ragwright.agent.reponse import ReponseDonnee, repondre
from ragwright.essais.atelier import DOSSIER_CACHE, Atelier, garder_a_jour
from ragwright.essais.corpus import Corpus
from ragwright.essais.finale import cacher
from ragwright.essais.modele import Modele
from ragwright.preparation import Etape
from ragwright.reponses.bilan import Cas, ReponseJugee, resumer
from ragwright.reponses.jury import REPONDEURS, associer, garder_actuelles
from ragwright.reponses.notes import RECHERCHES, reunir_attendues
from ragwright.reponses.passages import (
    Lecture,
    chercher_passages,
    enregistrer_passages,
    lire_passages,
    trouver_fiche,
)

# LLM et tokens lus, dans l'ordre de la mesure
MESURES = (("ministral", 1000), ("claude", 1000), ("claude", 4000))
LIMITE_OBJECTIF = 1000
ERREURS_PERMISES = 2
DOSSIER_FINAL = "finale-reponses"
FICHIER_BILAN = "bilan.json"


class Totaux(Modele):
    """Résultats d'un LLM pour un groupe de questions.

    Attributes:
        groupe: « travail » ou « cachees ».
        modele: Nom court du LLM.
        limite: Nombre maximal de tokens lus.
        lues: Questions dont la preuve est lue.
        justes: Réponses justes.
        fausses: Preuve lue, mais réponse pas juste.
        prudentes: Preuve lue, mais « je ne trouve pas ».
        honnetes: Preuve non lue, et « je ne trouve pas ».
        inventees: Preuve non lue, et réponse pas juste.
        a_verifier: Réponses justes dont aucune preuve connue n'est lue.
        appuyees: Réponses justes dont les sources disent tout.
        secondes: Temps moyen d'une réponse.
    """

    groupe: str
    modele: str
    limite: int
    questions: int
    lues: int
    justes: int
    fausses: int
    prudentes: int
    honnetes: int
    inventees: int
    a_verifier: int
    appuyees: int
    secondes: float


class BilanFinal(Modele):
    """Mesure finale d'un groupe de documents.

    Attributes:
        corpus: Groupe de documents.
        essai: Essai dont la recherche est reprise.
        date: Fin de la mesure.
        totaux: Résultats de chaque mesure, pour chaque groupe de questions.
    """

    corpus: str
    essai: int
    date: str
    totaux: list[Totaux]

    def compter_erreurs(self, modele: str, limite: int) -> int:
        """Compte les erreurs du LLM quand la preuve est lue."""
        return sum(
            t.fausses + t.prudentes
            for t in self.totaux
            if (t.modele, t.limite) == (modele, limite)
        )

    @property
    def atteint(self) -> bool:
        """Dit si au moins un LLM respecte l'objectif écrit dans le plan."""
        return any(
            self.compter_erreurs(modele, limite) <= ERREURS_PERMISES
            for modele, limite in MESURES
            if limite == LIMITE_OBJECTIF
        )


def trouver_dossier_final(racine: Path, corpus: Corpus) -> Path:
    """Donne le dossier de la mesure finale."""
    return racine / corpus.essais / DOSSIER_FINAL


def lire_bilan(racine: Path, corpus: Corpus) -> BilanFinal | None:
    """Relit une mesure finie, ou None s'il n'y en a pas."""
    chemin = trouver_dossier_final(racine, corpus) / FICHIER_BILAN
    if not chemin.exists():
        return None
    return BilanFinal.model_validate_json(chemin.read_text(encoding="utf-8"))


class LigneFinale(Modele):
    """Mesure finale d'un LLM, telle que l'interface la montre.

    Attributes:
        nom: Nom du LLM.
        travail: Réponses justes sur les questions de travail.
        cachees: Réponses justes sur les questions cachées.
        questions: Questions des deux groupes réunis.
        lues: Questions dont la preuve est lue.
        erreurs_llm: Erreurs alors que la preuve est lue.
        erreurs_recherche: Erreurs sans la preuve.
    """

    nom: str
    limite: int
    travail: int
    cachees: int
    questions: int
    lues: int
    erreurs_llm: int
    erreurs_recherche: int


def resumer_final(racine: Path, corpus: Corpus) -> list[LigneFinale]:
    """Donne une ligne par mesure finale, ou aucune si elle n'a pas été faite."""
    bilan = lire_bilan(racine, corpus)
    lignes = []
    for modele, limite in MESURES if bilan else ():
        groupes = {
            t.groupe: t
            for t in bilan.totaux
            if (t.modele, t.limite) == (modele, limite)
        }
        lignes.append(
            LigneFinale(
                nom=REPONDEURS[modele].nom,
                limite=limite,
                travail=groupes["travail"].justes,
                cachees=groupes["cachees"].justes,
                questions=sum(t.questions for t in groupes.values()),
                lues=sum(t.lues for t in groupes.values()),
                erreurs_llm=bilan.compter_erreurs(modele, limite),
                erreurs_recherche=sum(
                    t.honnetes + t.inventees for t in groupes.values()
                ),
            )
        )
    return lignes


def lister_groupes(corpus: Corpus) -> dict[str, Corpus]:
    """Donne les deux groupes de questions.

    Raises:
        ValueError: Si ces documents ont déjà servi à régler les réponses.
    """
    if corpus.nom in RECHERCHES:
        raise ValueError(f"« {corpus.nom} » a servi à régler les réponses")
    return {"travail": corpus, "cachees": cacher(corpus)}


def _trouver_lectures(racine: Path, corpus: Corpus, essai: int, groupe: str) -> Path:
    """Donne le fichier des passages d'un groupe. Il reste hors de Git."""
    dossier = racine / DOSSIER_CACHE / "reponses" / f"{corpus.nom}-finale"
    return dossier / f"{groupe}-{essai:04d}.jsonl"


def preparer_lectures_finales(
    racine: Path, corpus: Corpus, essai: int, ouvrir: Callable[[Corpus], Atelier]
) -> None:
    """Cherche les passages des deux groupes, avec le réglage d'un essai.

    Une recherche déjà faite est gardée : après un arrêt, rien ne change.

    Raises:
        ValueError: Si les documents ont changé depuis l'essai.
    """
    fiche = trouver_fiche(racine / corpus.essais, essai)
    for groupe, questions in lister_groupes(corpus).items():
        chemin = _trouver_lectures(racine, corpus, essai, groupe)
        if chemin.exists():
            continue
        atelier = ouvrir(questions)
        if groupe == "travail" and not garder_a_jour(atelier, [fiche]):
            raise ValueError(f"Les documents ont changé depuis l'essai {essai}")
        enregistrer_passages(chercher_passages(atelier, fiche), chemin)


def _taire[T](faire: Callable[[], T]) -> T:
    """Cache le détail d'une réponse illisible : il peut citer une question cachée."""
    try:
        return faire()
    except ValueError as erreur:
        if "illisible" not in str(erreur):
            raise
    raise ValueError("Un LLM a donné une réponse illisible")


def _repondre_a_tout(
    chemin: Path,
    lectures: list[Lecture],
    modele: str,
    limite: int,
    creer: Callable[[str], Llm],
) -> dict[str, ReponseDonnee]:
    """Demande les réponses qui manquent, et les donne toutes."""
    etape = Etape(chemin, ReponseDonnee)
    faites = garder_actuelles(etape.faits, lectures, limite)
    reste = [lecture for lecture in lectures if lecture.question not in faites]
    if reste:
        llm = creer(modele)
        for donnee in traiter_ensemble(
            lambda lecture: _taire(lambda: repondre(llm, lecture, limite)),
            reste,
            REPONDEURS[modele].ensemble,
        ):
            etape.ajouter(donnee)
    return garder_actuelles(etape.faits, lectures, limite)


def _resumer(
    groupe: str, modele: str, limite: int, jugees: list[ReponseJugee]
) -> Totaux:
    """Garde seulement les totaux d'une mesure."""
    bilan = resumer(jugees)
    return Totaux(
        groupe=groupe,
        modele=modele,
        limite=limite,
        questions=bilan.questions,
        lues=bilan.lues,
        justes=bilan.justes,
        fausses=bilan.cas[Cas.ERREUR_LLM],
        prudentes=bilan.cas[Cas.TROP_PRUDENT],
        honnetes=bilan.cas[Cas.HONNETE],
        inventees=bilan.cas[Cas.INVENTEE],
        a_verifier=bilan.cas[Cas.A_VERIFIER],
        appuyees=bilan.appuyees,
        secondes=round(bilan.secondes, 1),
    )


def mesurer_final(
    racine: Path,
    corpus: Corpus,
    essai: int,
    creer: Callable[[str], Llm],
    creer_juge: Callable[[], Llm],
    dire: Callable[[str], None],
) -> BilanFinal:
    """Fait toutes les réponses et toutes les notes, puis enregistre les totaux.

    Une mesure finie n'est jamais refaite. Une mesure arrêtée reprend où elle en était.

    Args:
        racine: Dossier du projet.
        corpus: Groupe de documents.
        essai: Essai dont les passages ont été préparés.
        creer: Prépare un LLM qui répond, à partir de son nom court.
        creer_juge: Prépare l'agent juge.
        dire: Montre l'avancement, sans aucun texte de question.
    """
    if fini := lire_bilan(racine, corpus):
        return fini
    dossier = trouver_dossier_final(racine, corpus)
    documents = {d.identifiant: d for d in corpus.lire_documents(racine)}
    notes = Etape(dossier / "jugements.jsonl", Jugement)
    attendues = {
        groupe: reunir_attendues(
            racine,
            questions,
            documents,
            lire_passages(_trouver_lectures(racine, corpus, essai, groupe)),
            [],
        )
        for groupe, questions in lister_groupes(corpus).items()
    }
    totaux = []
    for modele, limite in MESURES:
        for groupe, liste in attendues.items():
            donnees = _repondre_a_tout(
                dossier / f"{groupe}-{modele}.jsonl",
                [a.lecture for a in liste.values()],
                modele,
                limite,
                creer,
            )
            jugees, reste = associer(groupe, liste, donnees, notes.faits)
            if reste:
                juge = creer_juge()
                for jugement in traiter_ensemble(
                    lambda a, juge=juge: _taire(lambda: juger(juge, a.nom, a.message)),
                    reste,
                ):
                    notes.ajouter(jugement)
                jugees, _ = associer(groupe, liste, donnees, notes.faits)
            totaux.append(_resumer(groupe, modele, limite, jugees))
            dire(f"  {REPONDEURS[modele].nom}, {limite} tokens, {groupe} : fini")
    bilan = BilanFinal(
        corpus=corpus.nom,
        essai=essai,
        date=datetime.now().astimezone().isoformat(),
        totaux=totaux,
    )
    chemin = dossier / FICHIER_BILAN
    chemin.write_text(
        bilan.model_dump_json(indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    return bilan
