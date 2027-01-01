import re

import numpy as np
import pytest

from ragwright.agent.llm import Reponse
from ragwright.agent.modele import Appel
from ragwright.agent.pieges import CONSIGNE_PIEGES, tirer_sujets
from ragwright.documents.rcp import construire_document
from ragwright.essais.atelier import Atelier
from ragwright.essais.corpus import RCP
from ragwright.reponses.pieges import proposer_pieges, trouver_dossier

APPEL = Appel(modele="faux", tokens_lus=1, tokens_ecrits=1, secondes=1)


@pytest.fixture
def document():
    """Document assez long pour que le tirage y trouve des sujets."""
    phrase = (
        "Prendre ce médicament le soir avec un grand verre d'eau, sans le croquer. "
    )
    texte = "\n\n".join(f"Conseil {n}. {phrase * 5}" for n in range(4))
    commun = {"code_cis": "1", "molecule": "MOLECULE", "denomination": "MARQUE"}
    return construire_document(
        [{**commun, "numero": "4.2", "titre": "Posologie", "texte": texte}]
    )


def vectoriser(textes, consigne):
    vecteurs = np.full((len(textes), 64), 0.01, dtype=np.float32)
    for ligne, texte in zip(vecteurs, textes, strict=True):
        for mot in texte.lower().split():
            ligne[sum(map(ord, mot)) % 64] += 1
    return vecteurs / np.linalg.norm(vecteurs, axis=1, keepdims=True)


def ouvrir(racine, document, tokeniseur):
    return Atelier(
        racine=racine,
        corpus=RCP,
        documents={document.identifiant: document},
        questions=[],
        empreinte_questions="",
        tokeniseur=tokeniseur,
        vectoriseur=vectoriser,
    )


def test_le_tirage_ne_change_pas(document):
    documents = {document.identifiant: document}
    sujets = tirer_sujets(documents, "rcp")
    assert sujets
    assert sujets == tirer_sujets(documents, "rcp")


def test_une_question_qui_a_une_reponse_est_retiree(tmp_path, document, tokeniseur):
    """La première question écrite a une réponse : une autre prend sa place."""
    atelier = ouvrir(tmp_path, document, tokeniseur)
    ecrites = []

    def llm(consigne, message, schema):
        if consigne == CONSIGNE_PIEGES:
            ecrites.append(message)
            question = f"Question {len(ecrites)} ?"
            return Reponse(
                {"possible": True, "question": question, "manque": "Rien."}, APPEL
            )
        if "Question 1 ?" in message:
            # Les repères viennent avant : on cite une vraie ligne
            lignes = message.split("Lignes :")[1]
            numero = int(re.search(r"\[(\d+)\]", lignes)[1])
            return Reponse({"reponse": "50 mg", "lignes": [numero]}, APPEL)
        return Reponse({"reponse": "Introuvable.", "lignes": []}, APPEL)

    gardes = proposer_pieges(atelier, llm, 1, lambda _: None)
    assert [p.question for p in gardes] == ["Question 2 ?"]
    assert (trouver_dossier(tmp_path, RCP) / "ecrites.jsonl").exists()
    # Tout est enregistré : rien n'est redemandé
    assert proposer_pieges(atelier, llm, 1, lambda _: None) == gardes
    assert len(ecrites) == 2
