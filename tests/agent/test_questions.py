from test_preuves import CANDIDAT, DOCUMENT, LIGNE, PHRASE, QUESTION

from ragwright.agent.llm import Reponse
from ragwright.agent.modele import Appel
from ragwright.agent.preuves import Recherche
from ragwright.agent.questions import (
    EndroitTire,
    ecrire_question,
    lister_doutes,
    relire_question,
    tirer_endroits,
)
from ragwright.essais.projets import Projet

APPEL = Appel(modele="faux", tokens_lus=1, tokens_ecrits=1, secondes=1)
PROJET = Projet(nom="essai", langue="french", tableaux=1, textes=1)
ENDROIT = EndroitTire(
    id="q001",
    lot="travail",
    type="tableau",
    formulation="autres mots",
    document="d",
    zone=(LIGNE.debut, LIGNE.fin),
    page=1,
)


def creer_llm(*reponses):
    liste = list(reponses)
    messages = []

    def llm(consigne, message, schema):
        messages.append(message)
        return Reponse(liste.pop(0), APPEL)

    return llm, messages


def lire_numero(texte):
    llm, messages = creer_llm({"possible": False, "raison": "non"})
    ecrire_question(llm, DOCUMENT, ENDROIT)
    ligne = next(x for x in messages[0].splitlines() if x.endswith(texte))
    return int(ligne.split("[")[1].split("]")[0].removeprefix("T"))


def ecrire(**changements):
    base = {
        "possible": True,
        "raison": "utile",
        "question": "Combien valent les stocks ?",
        "attendu": "1 631 M€",
        "ligne": lire_numero("| Stocks | 1 631 |"),
        "contextes": [],
    }
    return base | changements


def test_le_tirage_est_toujours_le_meme():
    documents = {"d": DOCUMENT}
    premier = tirer_endroits(documents, PROJET)
    assert premier == tirer_endroits(documents, PROJET)
    assert len({e.id for e in premier}) == len(premier)


def test_une_bonne_question_est_gardee():
    llm, messages = creer_llm(ecrire())
    brouillon = ecrire_question(llm, DOCUMENT, ENDROIT)
    assert brouillon.reponse == (LIGNE.debut, LIGNE.fin)
    assert ">>> [" in messages[0]


def test_un_nombre_absent_de_la_preuve_est_refuse():
    llm, messages = creer_llm(ecrire(attendu="1 700 M€"), ecrire())
    brouillon = ecrire_question(llm, DOCUMENT, ENDROIT)
    assert brouillon.attendu == "1 631 M€"
    assert "1700" in messages[1]


def test_une_reponse_prise_ailleurs_est_refusee():
    ailleurs = ecrire(ligne=lire_numero("Les stocks valent 1 631 M€."))
    llm, _ = creer_llm(ailleurs, ailleurs)
    brouillon = ecrire_question(llm, DOCUMENT, ENDROIT)
    assert brouillon.question is None
    assert "Refusée par le code" in brouillon.raison


def relire(numero, **changements):
    reponse = {"reponse": "1 631 M€", "lignes": [numero]} | changements
    llm, messages = creer_llm(reponse)
    relecture = relire_question(llm, QUESTION, [CANDIDAT], {"d": DOCUMENT})
    return relecture, messages[0]


def test_le_relecteur_ne_connait_pas_la_reponse():
    _, message = relire(1)
    assert "attendue" not in message
    assert "déjà connu" not in message


def test_un_desaccord_donne_un_doute():
    vide = Recherche(question="q1", lus=[], proposees=[], appels=[])
    numeros = {}
    _, message = relire(1)
    for ligne in message.splitlines():
        if ligne.startswith("["):
            numero, texte = ligne[1:].split("] ", 1)
            numeros[texte] = int(numero)
    bonne = numeros["Les stocks valent 1 631 M€."]
    assert PHRASE.debut > 0
    assert lister_doutes(QUESTION, vide, relire(bonne)[0]) == []
    autre = numeros["Ils montent."]
    assert "autre chose" in lister_doutes(QUESTION, vide, relire(autre)[0])[0]
    flou = relire(bonne, precision_manquante="La formule")[0]
    assert "imprécise" in lister_doutes(QUESTION, vide, flou)[0]
