import pytest

from ragwright.agent.llm import Reponse
from ragwright.agent.modele import Appel
from ragwright.agent.preuves import chercher_preuves
from ragwright.decoupage.modele import Passage
from ragwright.documents.modele import Bloc, Document, SorteBloc, Titre
from ragwright.essais.oublis import (
    est_retrouvee,
    lister_autres,
    noter,
    retirer_indices,
    tirer_nouvelles,
)
from ragwright.questions.candidats import choisir_nombres, preparer_candidat
from ragwright.questions.modele import Preuve, Question, Zone

TABLEAU = "| En M€ | 2026 |\n| Stocks | 1 631 |\n| Clients | 12 |"
TEXTE = f"Notes\n\n{TABLEAU}\n\nLes stocks valent 1 631 M€. Ils montent."
FIN_TABLEAU = 7 + len(TABLEAU)
DOCUMENT = Document(
    identifiant="d",
    nom="Rapport",
    texte=TEXTE,
    blocs=(
        Bloc(SorteBloc.TITRE, 0, 5),
        Bloc(SorteBloc.TABLEAU, 7, FIN_TABLEAU, lignes_entete=1),
        Bloc(SorteBloc.PARAGRAPHE, FIN_TABLEAU + 2, len(TEXTE)),
    ),
    titres=(Titre("Notes", 1, 0, len(TEXTE)),),
)


def situer(texte):
    debut = TEXTE.index(texte)
    return Zone(debut, debut + len(texte))


LIGNE = situer("| Stocks | 1 631 |")
PHRASE = situer("Les stocks valent 1 631 M€.")
QUESTION = Question(
    identifiant="q1",
    type="tableau",
    difficulte=None,
    texte="Combien valent les stocks ?",
    preuves=(
        Preuve("d", LIGNE, (situer("| En M€ | 2026 |"),)),
        Preuve("d", LIGNE),
        Preuve("d", PHRASE),
    ),
)
CANDIDAT = preparer_candidat(DOCUMENT, Passage("d", (Zone(0, len(TEXTE)),)))


class FauxLlm:
    """Donne des réponses prévues et garde les messages."""

    def __init__(self, *reponses):
        self.reponses = list(reponses)
        self.messages = []

    def __call__(self, consigne, message, schema):
        self.messages.append(message)
        appel = Appel(modele="faux", tokens_lus=1, tokens_ecrits=1, secondes=1)
        return Reponse({"preuves": self.reponses.pop(0)}, appel)


def chercher(*reponses):
    llm = FauxLlm(*reponses)
    documents = {"d": DOCUMENT}
    resultat = chercher_preuves(llm, QUESTION, "1 631 M€", [CANDIDAT], documents)
    return resultat, llm


def lire_numero(texte):
    _, llm = chercher([])
    ligne = next(x for x in llm.messages[0].splitlines() if x.endswith(texte))
    return int(ligne[1 : ligne.index("]")])


def test_un_passage_est_coupe_en_lignes():
    assert CANDIDAT.lignes == (
        LIGNE,
        situer("| Clients | 12 |"),
        PHRASE,
        situer("Ils montent."),
    )
    assert situer("| En M€ | 2026 |") in CANDIDAT.reperes


def test_une_annee_n_est_pas_cherchee():
    assert choisir_nombres("1 631,5 M€ en 2026, soit 12 %") == {"1631,5"}


def test_l_autre_endroit_est_retrouve():
    numero = lire_numero("Les stocks valent 1 631 M€.")
    proposee = {"ligne": numero, "contextes": [], "pourquoi": "même chiffre"}
    recherche, _ = chercher([proposee])
    bilan = noter([QUESTION], [recherche])
    assert (bilan.connues, bilan.lisibles, bilan.retrouvees) == (1, 1, 1)
    assert bilan.nouvelles == 0


def test_la_meme_reponse_n_est_comptee_qu_une_fois():
    assert lister_autres(QUESTION) == [QUESTION.preuves[2]]


def test_un_titre_ne_peut_pas_etre_une_reponse():
    titre = {"ligne": lire_numero("Notes"), "contextes": [], "pourquoi": "?"}
    recherche, llm = chercher([titre], [])
    assert recherche.proposees == []
    assert "refusée" in llm.messages[1]
    with pytest.raises(ValueError, match="q1"):
        chercher([titre], [titre])


def test_un_indice_est_retire_de_la_reponse():
    assert retirer_indices("160 M€ (159 dans la note 11.1.4)") == "160 M€"
    assert retirer_indices("15 μA (valeur typique)") == "15 μA (valeur typique)"


def test_un_oubli_precis_est_verifie():
    numero = lire_numero("Les stocks valent 1 631 M€.")
    recherche, _ = chercher([{"ligne": numero, "contextes": [], "pourquoi": "?"}])
    assert est_retrouvee(QUESTION, PHRASE.debut, recherche)
    assert not est_retrouvee(QUESTION, LIGNE.debut, recherche)


def test_le_tirage_des_nouveaux_est_fait_une_seule_fois(tmp_path, monkeypatch):
    monkeypatch.setattr("ragwright.essais.oublis.NOMBRE_A_JUGER", 1)
    numero = lire_numero("Ils montent.")
    recherche, _ = chercher([{"ligne": numero, "contextes": [], "pourquoi": "?"}])
    chemin = tmp_path / "jugement.jsonl"
    premier = tirer_nouvelles({"g": ([QUESTION], [recherche])}, chemin)
    assert premier[0]["id"] == "q1-1"
    assert tirer_nouvelles({}, chemin) == premier
