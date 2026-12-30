"""Suivi des appels du LLM dans Langfuse, seulement si les clés sont présentes.

Langfuse sert à regarder. La mémoire du projet reste dans le dossier « essais ».
"""

import os
from collections.abc import Iterator
from contextlib import contextmanager

from ragwright.agent.llm import MODELE_LLM, Llm, Reponse

CLES = ("LANGFUSE_PUBLIC_KEY", "LANGFUSE_SECRET_KEY")


def est_actif() -> bool:
    """Dit si les deux clés de Langfuse sont dans l'environnement."""
    return all(os.environ.get(cle) for cle in CLES)


@contextmanager
def suivre(nom: str, llm: Llm) -> Iterator[Llm]:
    """Donne le même LLM, mais chaque appel est aussi envoyé à Langfuse.

    Sans clés, le LLM est rendu sans changement.

    Args:
        nom: Nom du lancement. Il réunit tous ses appels dans Langfuse.
        llm: LLM à suivre.
    """
    if not est_actif():
        yield llm
        return
    from langfuse import get_client, propagate_attributes

    client = get_client()

    def demander(consigne: str, message: str, schema: dict[str, object]) -> Reponse:
        with client.start_as_current_observation(
            as_type="generation",
            name="analyse",
            model=MODELE_LLM,
            input=[
                {"role": "system", "content": consigne},
                {"role": "user", "content": message},
            ],
        ) as appel:
            reponse = llm(consigne, message, schema)
            appel.update(
                output=reponse.contenu,
                usage_details={
                    "input": reponse.appel.tokens_lus,
                    "output": reponse.appel.tokens_ecrits,
                },
            )
        return reponse

    try:
        with (
            client.start_as_current_observation(as_type="agent", name="ragwright"),
            propagate_attributes(session_id=nom),
        ):
            yield demander
    finally:
        # Sans cela, le programme pourrait finir avant l'envoi
        client.flush()
