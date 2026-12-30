import json
import os

import pytest

from ragwright.agent import boucle, llm
from ragwright.agent.boucle import (
    creer_boucle,
    demander_analyse,
    ouvrir_memoire,
    suivre_boucle,
    verifier_analyse,
)
from ragwright.agent.dossier import Histoire, ecrire_dossier
from ragwright.agent.llm import Reponse, lire_cles
from ragwright.agent.modele import Analyse, Appel, Journal, Reglages
from ragwright.decoupage.modele import Contexte, Strategie
from ragwright.documents.rcp import lire_rcp
from ragwright.essais.atelier import lancer_essai, ouvrir_atelier
from ragwright.essais.corpus import FICHIER_DOCUMENTS, FICHIER_QUESTIONS, RCP
from ragwright.essais.fichiers import enregistrer_objectif, lire_objectif
from ragwright.essais.modele import Configuration, Objectif
from ragwright.questions.fichiers import enregistrer_questions
from ragwright.questions.modele import Preuve, Question, Zone

DEPART = Configuration(strategie=Strategie.TITRES, taille=256, contexte=Contexte.NOM)
REGLAGES = {
    "strategie": "titres",
    "taille": 256,
    "contexte": "nom",
    "tableaux": "tel_quel",
    "recherche": "sens",
    "racines": False,
    "reranker": "aucun",
    "combine": False,
}


def analyser(questions=("q1",), raison_arret=None, **reglages):
    """Réponse du LLM. Sans réglage, il ne propose rien."""
    proposition = {
        "probleme": "titre perdu",
        "reglages": REGLAGES | reglages,
        "raison": "le titre manque",
        "effet_attendu": "q1 trouvée",
        "sens": "hausse",
    }
    return {
        "explications": [
            {"question": q, "origine": "découpage", "explication": "coupée"}
            for q in questions
        ],
        "proposition": proposition if reglages else None,
        "raison_arret": raison_arret,
    }


class FauxLlm:
    """Donne des réponses prévues et garde les messages reçus."""

    def __init__(self, *reponses):
        self.reponses = list(reponses)
        self.messages = []

    def __call__(self, consigne, message, schema):
        self.messages.append(message)
        reponse = self.reponses.pop(0)
        if isinstance(reponse, Exception):
            raise reponse
        appel = Appel(modele="faux", tokens_lus=10, tokens_ecrits=5, secondes=0.1)
        return Reponse(reponse, appel)


@pytest.fixture
def atelier(tmp_path, tokeniseur, monkeypatch):
    """Une question toujours ratée : sa réponse va d'une section à l'autre."""
    section = {
        "code_cis": "1",
        "molecule": "MOLECULE",
        "denomination": "MARQUE",
        "numero": "4.2",
        "titre": "Posologie",
        "texte": "### Enfant\n\nDonner 50 mg par jour.\n\n"
        "### Adulte\n\nDonner 200 mg par jour.",
    }
    chemin = tmp_path / FICHIER_DOCUMENTS
    chemin.parent.mkdir(parents=True)
    chemin.write_text(json.dumps(section), encoding="utf-8")
    (document,) = lire_rcp(chemin)
    preuve = Preuve("1", Zone(document.texte.index("Donner 50"), len(document.texte)))
    question = Question("q1", "posologie", None, "Quelle dose ?", (preuve,))
    enregistrer_questions([question], {"1": document}, tmp_path / FICHIER_QUESTIONS)

    def vectoriser(textes, consigne):
        import numpy as np

        return np.ones((len(textes), 4), dtype=np.float32) / 2

    atelier = ouvrir_atelier(tmp_path, tokeniseur, vectoriser, RCP)
    monkeypatch.setattr(boucle, "RECETTE", DEPART)
    objectif = Objectif(
        trouvees=1,
        essais=2,
        raison="test",
        date="2026-12-30T12:00:00+01:00",
        essais_connus=[],
    )
    enregistrer_objectif(objectif, atelier.essais)
    return atelier


def suivre(atelier, faux, mode="auto", reponses=()):
    """Fait tourner la boucle jusqu'au bout. Donne le journal et les questions."""
    pytest.importorskip("langgraph")
    reponses = list(reponses)
    with ouvrir_memoire(atelier.racine) as memoire:
        etapes = suivre_boucle(creer_boucle(atelier, faux, "t", mode, memoire), "t")
        reponse, posees = None, 0
        while True:
            etape, changement = etapes.send(reponse)
            reponse = None
            if etape == "question":
                posees += 1
                reponse = reponses.pop(0)
            if etape in ("conclure", "fini"):
                return Journal.model_validate(changement["journal"]), posees


def verifier(contenu, faits=(), proposer=True):
    return verifier_analyse(
        Analyse.model_validate(contenu), {"q1"}, set(faits), proposer
    )


def test_analyse_acceptee():
    assert verifier(analyser(taille=512)) == []
    assert verifier(analyser(raison_arret="plus rien à gagner")) == []


@pytest.mark.parametrize(
    ("contenu", "faits", "proposer", "probleme"),
    [
        (analyser(questions=(), taille=512), (), True, "manque une explication"),
        (analyser(questions=("q1", "q2"), taille=512), (), True, "pas ratées"),
        (analyser(questions=("q1", "q1"), taille=512), (), True, "deux fois"),
        (analyser(), (), True, "raison d'arrêt"),
        (analyser(raison_arret="fin", taille=512), (), True, "pas les deux"),
        (analyser(racines=True), (), True, "Les racines"),
        (analyser(taille=256), (DEPART,), True, "déjà fait"),
        (analyser(taille=512), (), False, "bilan"),
    ],
)
def test_analyse_refusee(contenu, faits, proposer, probleme):
    (trouve,) = verifier(contenu, faits, proposer)
    assert probleme in trouve


def test_reglage_hors_de_la_liste():
    with pytest.raises(ValueError, match="taille"):
        Reglages.model_validate(REGLAGES | {"taille": 300})
    with pytest.raises(ValueError, match="strategie"):
        Reglages.model_validate(REGLAGES | {"strategie": "repere"})


def test_une_reponse_refusee_est_redemandee():
    faux = FauxLlm({"explications": "?"}, analyser(taille=256), analyser(taille=512))
    analyse, appels = demander_analyse(faux, "dossier", {"q1"}, {DEPART})
    assert analyse.proposition.reglages.taille == 512
    assert len(appels) == 3
    assert "déjà fait" in faux.messages[2]
    with pytest.raises(ValueError, match="refusées"):
        demander_analyse(FauxLlm(*[analyser()] * 3), "dossier", {"q1"}, set())


def test_le_dossier_montre_l_echec(atelier):
    fiche = lancer_essai(atelier, DEPART, "test", None)
    histoire = Histoire([fiche], [], lire_objectif(atelier.essais))
    texte = ecrire_dossier(atelier, histoire, fiche, proposer=True)
    assert "## q1 : Quelle dose ?" in texte
    assert "aucun passage ne contient toute la réponse" in texte
    assert "Donner 50 mg par jour." in texte


def test_mode_automatique(atelier):
    faux = FauxLlm(
        analyser(taille=512), analyser(taille=128), analyser(raison_arret="bilan")
    )
    journal, posees = suivre(atelier, faux)
    assert posees == 0
    assert journal.arret == "2 essais faits"
    assert [tour.essai for tour in journal.tours] == [2, 3, None]
    # Le bilan porte sur l'essai gardé
    assert journal.essai_choisi == journal.tours[-1].essai_lu == 1


def test_l_agent_ne_voit_pas_les_essais_des_autres(atelier):
    autre = Configuration(**(REGLAGES | {"strategie": "fixe"}))
    lancer_essai(atelier, DEPART, "autre", None)
    lancer_essai(atelier, autre, "autre concurrent", 1)
    faux = FauxLlm(analyser(raison_arret="fin"))
    suivre(atelier, faux)
    assert "strategie=fixe" not in faux.messages[0]


def test_mode_guide_avec_une_remarque(atelier):
    faux = FauxLlm(
        analyser(taille=1024),
        analyser(taille=512),
        analyser(raison_arret="fin"),
        analyser(raison_arret="bilan"),
    )
    journal, posees = suivre(atelier, faux, "guide", ["trop grand", ""])
    assert posees == 2
    # Refus, essai accepté, arrêt demandé par l'agent, puis bilan de l'essai gardé
    assert [(tour.remarque, tour.essai) for tour in journal.tours] == [
        ("trop grand", None),
        ("", 2),
        ("", None),
        ("", None),
    ]
    assert "trop grand" in faux.messages[1]


def test_trois_refus_arretent_l_agent(atelier):
    propositions = [analyser(taille=taille) for taille in (512, 1024, 128)]
    journal, _ = suivre(
        atelier,
        FauxLlm(*propositions, analyser(raison_arret="b")),
        "guide",
        ["non"] * 3,
    )
    assert "refusées" in journal.arret


def test_reprise_apres_un_arret(atelier):
    with pytest.raises(ValueError, match="limite"):
        suivre(atelier, FauxLlm(analyser(taille=512), ValueError("limite atteinte")))
    faux = FauxLlm(analyser(taille=128), analyser(raison_arret="bilan"))
    journal, _ = suivre(atelier, faux)
    assert [tour.essai for tour in journal.tours] == [2, 3, None]
    # Un lancement fini n'appelle plus le LLM
    assert suivre(atelier, FauxLlm())[0] == journal


def test_cles_lues_sans_remplacer(tmp_path, monkeypatch):
    monkeypatch.setenv("CLE_A", "déjà là")
    monkeypatch.setenv("CLE_B", "x")
    monkeypatch.delenv("CLE_B")
    chemin = tmp_path / ".env"
    chemin.write_text('# note\nCLE_A=autre\nCLE_B = "b=1"\n', encoding="utf-8")
    lire_cles(chemin)
    assert (os.environ["CLE_A"], os.environ["CLE_B"]) == ("déjà là", "b=1")


def test_la_cle_d_api_ne_sert_que_sur_demande(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "cle")
    assert llm._preparer_environnement(False)["ANTHROPIC_API_KEY"] == ""
    assert "ANTHROPIC_API_KEY" not in llm._preparer_environnement(True)
    monkeypatch.delenv("ANTHROPIC_API_KEY")
    with pytest.raises(ValueError, match="ANTHROPIC_API_KEY"):
        llm._preparer_environnement(True)
