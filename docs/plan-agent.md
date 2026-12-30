# L'agent

Écrit le 30 décembre 2026, avant de lancer l'agent.

## Pourquoi

Une personne et des règles écrites, sans LLM, trouvent toutes les deux 52 questions sur 60. L'agent est utile s'il fait mieux, ou s'il fait aussi bien en expliquant correctement les échecs.

## Ce qu'il fait

1. Il part de la recette fixe, comme les règles.
2. Il lit les échecs du dernier essai : la question, la réponse attendue, les passages lus et le bon passage.
3. Il explique chaque échec, puis propose l'essai suivant avec sa raison et l'effet attendu.
4. Le code vérifie la proposition. En mode guidé, une personne l'accepte ou écrit une remarque.
5. Le code lance l'essai, le mesure et recommence.

Il s'arrête à 54 questions trouvées, après 5 essais, ou s'il pense qu'il n'y a plus rien à gagner. Le code garde ensuite le meilleur essai, avec la même règle que pour les règles écrites. L'agent explique enfin les échecs de cet essai.

## Ce qu'il peut voir et changer

| | Autorisé | Interdit |
|---|---|---|
| **Voir** | Les 60 questions de travail, la forme des documents, ses propres essais | Les questions cachées, les essais des autres concurrents |
| **Changer** | Le découpage et la recherche, dans une liste fermée | La mesure, l'objectif, la lecture des documents |
| **Machine** | Rien : il répond seulement par un texte vérifié | Ouvrir un fichier, écrire ou lancer du code |

## Les outils

- **Claude Sonnet 5.6** réfléchit, avec le Claude Agent SDK, sans aucun outil. Sa consigne complète est dans `src/ragwright/agent/consigne.md`.
- **Pydantic** vérifie sa réponse. Une réponse refusée est redemandée deux fois au maximum.
- **LangGraph** enchaîne les étapes, attend l'accord d'une personne et reprend après un arrêt.
- **Langfuse** montre chaque appel du LLM, si les clés sont dans le fichier `.env`.
- Un journal est écrit pour chaque lancement dans `essais/finance/agent/`.

## Comment il sera comparé

- Le mode guidé sert à vérifier que la boucle fonctionne. Il ne compte pas dans la comparaison.
- Le mode automatique est lancé trois fois, avec la même consigne, car un LLM ne répond pas toujours pareil.
- La consigne ne change plus après le premier lancement automatique.

## Limites

- **La consigne a été écrite par Claude, qui connaissait déjà les résultats de la personne et des règles.** Elle décrit chaque réglage sans dire lequel a bien marché.
- Les questions sont écrites par Claude, et l'agent utilise aussi Claude. Il pourrait être avantagé.
- Le mode guidé peut montrer un défaut de la consigne. Si elle est corrigée, la correction est notée ici.

## Après l'essai guidé

Écrit le 30 décembre 2026, après le lancement `guide-1` et avant tout lancement automatique.

La boucle a fonctionné : trois essais proposés, tous acceptés sans remarque, puis un arrêt à 54 questions. Claude a comparé les explications de l'agent avec les passages. Les rangs contrôlés étaient justes, mais deux défauts viennent de la consigne :

- Les origines d'un échec n'étaient pas définies. L'agent a écrit « découpage » pour un passage que le reranker avait fait descendre. Chaque origine a maintenant une définition.
- L'agent a pris un tableau coupé par le découpage pour un tableau mal lu. La consigne explique maintenant la différence.

Aucun conseil sur les réglages n'a été ajouté. Mais Claude connaissait le résultat de cet essai en corrigeant la consigne.
