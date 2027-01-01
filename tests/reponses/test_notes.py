import random

from ragwright.agent.llm import Reponse
from ragwright.agent.modele import Appel
from ragwright.agent.reponse import repondre
from ragwright.questions.modele import Question
from ragwright.reponses.notes import (
    LOTS,
    Attendue,
    abimer,
    est_suspecte,
    preparer_note,
    tirer_reponses,
)
from ragwright.reponses.passages import Lecture, PassageLu

APPEL = Appel(modele="faux", tokens_lus=1, tokens_ecrits=1, secondes=1)
TEXTE = "Rapport\n\n| Stocks | 1 631 | 1 548 |\n| Dettes | 2 045 | 1 999 |"


def attendre(nom="f1"):
    passage = PassageLu(document="d", zones=[(0, 9)], texte=TEXTE, preuve=True)
    lecture = Lecture(
        question=nom,
        texte="Quels étaient les stocks en 2026 ?",
        passages={1000: [passage]},
    )
    preuve = "| Stocks | 1 631 | 1 548 |"
    question = Question(nom, "texte", None, lecture.texte, ())
    return Attendue(question, lecture, "1 631 M€", [preuve])


def donner(texte, nom="f1", trouve=True):
    contenu = {"passages_cites": [1], "reponse": texte, "trouve": trouve}
    return repondre(lambda *_: Reponse(contenu, APPEL), attendre(nom).lecture, 1000)


def test_un_nombre_absent_rend_la_reponse_suspecte():
    assert not est_suspecte(donner("En 2026 : 1 631 M€."), attendre())
    assert est_suspecte(donner("En 2026 : 1 548 M€."), attendre())


def test_l_erreur_vient_du_meme_passage():
    bonne = donner("**En 2026** : 1 631 M€.")
    texte, erreur = abimer(bonne, attendre(), "nombre", random.Random(1))
    assert "1 631" not in texte and "**" not in texte
    assert any(nombre in texte for nombre in ("1 548", "2 045", "1 999"))
    assert erreur.startswith("1 631 → ")


def test_l_annee_recule_d_un_an():
    bonne = donner("En 2026 : 1 631 M€.")
    texte, _ = abimer(bonne, attendre(), "année", random.Random(1))
    assert texte == "En 2025 : 1 631 M€."
    double = donner("En 2026 : 1 631 M€, contre 1 548 en 2025.")
    assert abimer(double, attendre(), "année", random.Random(1)) is None


def test_le_tirage_melange_les_modeles_sans_repeter_une_question():
    noms = [f"f{n}" for n in range(80)]
    donnees = [
        ("finance", modele, donner("En 2026 : 1 631 M€.", nom))
        for nom in noms
        for modele in ("ministral", "claude")
    ]
    donnees.append(("finance", "claude", donner("Je ne trouve pas.", "x", False)))
    attendues = {"finance": {nom: attendre(nom) for nom in noms}}
    tirees = tirer_reponses(donnees, attendues)
    assert tirees == tirer_reponses(donnees, attendues)
    assert len({t.question for t in tirees}) == len(tirees) == 55
    for lot, (vraies, abimees) in LOTS.items():
        choisies = [t for t in tirees if t.lot == lot]
        assert sum(not t.erreur for t in choisies) == vraies
        assert sum(bool(t.erreur) for t in choisies) == abimees


def test_la_page_ne_dit_pas_qui_a_repondu():
    donnees = [
        ("finance", modele, donner("En 2026 : 1 631 M€.", f"f{n}"))
        for n in range(80)
        for modele in ("ministral", "claude")
    ]
    attendues = {"finance": {f"f{n}": attendre(f"f{n}") for n in range(80)}}
    tiree = next(t for t in tirer_reponses(donnees, attendues) if t.erreur)
    fiche = preparer_note(tiree, attendues["finance"][tiree.question])
    page = fiche.model_dump_json().lower()
    assert "claude" not in page and "ministral" not in page
    assert tiree.erreur.lower() not in page
    assert fiche.droite[0].marque
