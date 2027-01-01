"""Agent répondeur : il répond à une question avec les passages trouvés.

Il n'a aucun outil. Le code lui donne les passages, puis vérifie que ceux qu'il cite
existent.
"""

import hashlib
import json
from importlib.resources import files

from pydantic import ValidationError

from ragwright.agent.llm import Llm
from ragwright.agent.modele import Appel
from ragwright.agent.preuves import ESSAIS_LLM
from ragwright.essais.modele import Modele
from ragwright.reponses.passages import Lecture, PassageLu

CONSIGNE = (
    files("ragwright.agent").joinpath("consigne_reponse.md").read_text(encoding="utf-8")
)


class ReponseCitee(Modele):
    """Forme demandée au LLM. Il cherche ses sources avant d'écrire sa réponse."""

    passages_cites: list[int]
    reponse: str
    trouve: bool


class PassageDonne(Modele):
    """Passage lu par le LLM, sans son texte."""

    document: str
    zones: list[tuple[int, int]]
    preuve: bool


class ReponseDonnee(Modele):
    """Réponse à une question, avec tout ce qu'il faut pour la vérifier.

    Attributes:
        question: Identifiant de la question.
        reponse: Texte écrit par le LLM.
        trouve: Faux s'il dit ne pas trouver la réponse.
        cites: Numéros des passages cités, à partir de 1.
        passages: Passages lus, dans l'ordre.
        limite: Nombre maximal de tokens lus.
        demande: Empreinte de la consigne et du message, pour savoir s'ils ont changé.
        appels: Appels du LLM.
        probleme: Ce que le code refuse encore après le dernier appel, ou rien.
    """

    question: str
    reponse: str
    trouve: bool
    cites: list[int]
    passages: list[PassageDonne]
    limite: int
    demande: str
    appels: list[Appel]
    probleme: str = ""

    @property
    def preuve_lue(self) -> bool:
        """Dit si la preuve était dans les passages lus."""
        return any(p.preuve for p in self.passages)

    @property
    def preuve_citee(self) -> bool:
        """Dit si un passage cité contient la preuve."""
        return any(self.passages[numero - 1].preuve for numero in self.cites)


def ecrire_demande(question: str, passages: list[PassageLu]) -> str:
    """Écrit le message : les passages numérotés, puis la question."""
    textes = [f"[{i}] {p.texte}" for i, p in enumerate(passages, start=1)]
    lus = "\n\n".join(textes) or "aucun"
    return f"# Passages\n\n{lus}\n\n# Question\n\n{question}"


def calculer_demande(lecture: Lecture, limite: int) -> str:
    """Résume tout ce que le LLM reçoit en 16 caractères."""
    schema = json.dumps(ReponseCitee.model_json_schema(), sort_keys=True)
    message = ecrire_demande(lecture.texte, lecture.passages[limite])
    texte = "\n".join((CONSIGNE, schema, message))
    return hashlib.sha256(texte.encode()).hexdigest()[:16]


def _trouver_probleme(reponse: ReponseCitee, nombre: int) -> str:
    """Dit ce qui ne va pas dans la forme d'une réponse, ou rien."""
    if not reponse.reponse.strip():
        return "Il manque la réponse."
    if faux := sorted(n for n in set(reponse.passages_cites) if not 1 <= n <= nombre):
        return f"Ces passages n'existent pas : {faux}"
    if reponse.trouve and not reponse.passages_cites:
        return "Tu dis avoir trouvé la réponse, mais tu ne cites aucun passage."
    return ""


def repondre(llm: Llm, lecture: Lecture, limite: int) -> ReponseDonnee:
    """Demande une réponse, et la redemande une fois si sa forme est fausse.

    Une réponse encore fausse est gardée, avec son problème : c'est aussi un résultat.

    Raises:
        ValueError: Si le LLM n'a jamais respecté la forme demandée.
    """
    passages = lecture.passages[limite]
    message = ecrire_demande(lecture.texte, passages)
    demande = message
    appels = []
    donnee = None
    probleme = ""
    for _ in range(ESSAIS_LLM):
        brute = llm(CONSIGNE, demande, ReponseCitee.model_json_schema())
        appels.append(brute.appel)
        try:
            donnee = ReponseCitee.model_validate(brute.contenu)
        except ValidationError as erreur:
            probleme = str(erreur)
        else:
            probleme = _trouver_probleme(donnee, len(passages))
            if not probleme:
                break
        demande = f"{message}\n\n# Ta réponse a été refusée\n\n{probleme}"
    if donnee is None:
        raise ValueError(f"{lecture.question} : réponse illisible. {probleme}")
    cites = [n for n in dict.fromkeys(donnee.passages_cites) if 1 <= n <= len(passages)]
    return ReponseDonnee(
        question=lecture.question,
        reponse=donnee.reponse.strip(),
        trouve=donnee.trouve,
        # Une réponse « je ne trouve pas » n'a pas de source
        cites=cites if donnee.trouve else [],
        passages=[
            PassageDonne(document=p.document, zones=p.zones, preuve=p.preuve)
            for p in passages
        ],
        limite=limite,
        demande=calculer_demande(lecture, limite),
        appels=appels,
        probleme=probleme,
    )
