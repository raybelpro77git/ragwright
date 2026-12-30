import pytest
from pydantic import ValidationError

from ragwright.agent.consignes import FICHIER, demander_consigne
from ragwright.agent.llm import Reponse
from ragwright.agent.modele import Appel
from ragwright.decoupage.modele import Contexte, Strategie
from ragwright.essais.modele import Configuration
from ragwright.mesure.methodes import Reranker

BASE = {"strategie": Strategie.TITRES, "taille": 256, "contexte": Contexte.NOM}
PERSONNE = (
    '{"essai": 1, "personne": {"texte": "secret", "traduction": "secret", '
    '"date": "2026-12-30T21:42:00+01:00", "raison": "r"}, "agent": null}'
)


def test_seul_qwen_lit_une_consigne():
    with pytest.raises(ValidationError, match="Seul Qwen"):
        Configuration(**BASE, reranker=Reranker.BGE, consigne="x")
    qwen = Configuration(**BASE, reranker=Reranker.QWEN, consigne="x")
    assert qwen != Configuration(**BASE, reranker=Reranker.QWEN)
    assert "autre consigne" in qwen.nom


def test_la_consigne_de_l_agent_est_ecrite_une_seule_fois(tmp_path, monkeypatch):
    class FauxAtelier:
        essais = tmp_path

    (tmp_path / FICHIER).write_text(PERSONNE, encoding="utf-8")
    monkeypatch.setattr("ragwright.agent.consignes._trouver_fiche", lambda *_: None)
    monkeypatch.setattr("ragwright.agent.consignes.ecrire_message", lambda *_: "échecs")
    appels = []

    def llm(consigne, message, schema):
        appels.append(consigne + message)
        contenu = {"analyse": "a", "consigne": "c", "traduction": "t", "raison": "r"}
        appel = Appel(modele="faux", tokens_lus=1, tokens_ecrits=1, secondes=1)
        return Reponse(contenu, appel)

    premiere = demander_consigne(FauxAtelier, llm)
    assert premiere.agent.texte == "c"
    assert demander_consigne(FauxAtelier, llm) == premiere
    assert len(appels) == 1
    assert "secret" not in appels[0]
