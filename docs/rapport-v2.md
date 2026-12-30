# Rapport de la V2 : un agent aide-t-il à régler un RAG ?

30 décembre 2026

## Réponse courte

**Oui, mais surtout pour comprendre les échecs.** D'après la règle écrite avant la mesure, l'agent est utile. Il ne trouve pourtant pas nettement plus de réponses que des règles simples, sans LLM.

Quatre concurrents ont réglé le même RAG sur cinq rapports financiers. Voici leurs scores sur 60 questions cachées, écrites après leurs choix :

| Concurrent | Questions trouvées sur 60 |
|---|---|
| Recette fixe | 43 |
| Règles écrites, sans LLM | 49 |
| Personne | 50 |
| **Agent** | **50** |

- **Contre la recette fixe :** l'agent est meilleur.
- **Contre les règles écrites :** une seule question d'écart. C'est trop peu pour conclure.
- **Contre la personne :** égalité.
- **Ses explications :** une personne en a jugé 10, tirées au sort. Les 10 sont justes ; il en fallait 8.

## Pourquoi cet essai ?

La V1.5 comparait des recherches à la main. La V2 pose une autre question : si un LLM lit les échecs et choisit les essais, fait-il mieux que des méthodes plus simples et gratuites ?

## Les quatre concurrents

Tous partent des mêmes documents et des mêmes 60 questions de travail. À part la recette fixe, chacun a droit à 5 essais. Aucun n'a vu les questions cachées.

| Concurrent | Comment il choisit |
|---|---|
| **Recette fixe** | Il ne choisit rien : c'est le meilleur réglage des versions précédentes |
| **Règles écrites** | Du code compte les échecs par cause et applique un remède prévu ([plan](plan-regles.md)) |
| **Personne** | Elle regarde les échecs et dit avec ses mots ce qu'il faut essayer |
| **Agent** | Un LLM, Claude Sonnet 5.6, lit chaque échec, l'explique, puis propose l'essai suivant ([plan](plan-agent.md)) |

L'agent choisit seulement dans une liste fermée de réglages. Il ne peut ni ouvrir un fichier, ni lancer du code, ni changer la mesure.

## Ce que chacun a choisi

Tous coupent à chaque titre et écrivent le nom du document devant chaque passage.

| Concurrent | Taille | Tableaux | Recherche | Reranker | Questions de travail |
|---|---|---|---|---|---|
| Recette fixe | 512 | En-têtes répétés | Sens | Qwen, seul | 48 |
| Règles écrites | 256 | En-têtes répétés | Sens | BGE, combiné | 52 |
| Personne | 256 | Lignes réécrites | Sens | BGE, combiné | 52 |
| Agent | 256 | En-têtes répétés | Sens et mots exacts (BM25) | Qwen, combiné | 54 |

« Combiné » veut dire que l'ordre final réunit celui de la recherche et celui du reranker.

**Le chemin de l'agent :**

1. Combiner la recherche et le reranker : 50 questions.
2. Passer à 256 tokens : 49 questions.
3. Ajouter les mots exacts : 54 questions. L'objectif est atteint.

L'agent est reparti de l'essai 2, qui avait pourtant perdu une question. Il avait vu que cet essai trouvait plus de réponses à 500 et à 2 000 tokens. Les règles écrites, elles, repartent toujours de leur meilleur score.

Il a été lancé trois fois en mode automatique, car un LLM ne répond pas toujours pareil. Les trois lancements ont pris le même chemin. Chacun a demandé environ 1 min 30 au LLM et aurait coûté entre 0,41 et 0,55 dollar avec l'API.

## Résultats sur les questions cachées

| Concurrent | 500 tokens lus | **1 000** | 2 000 |
|---|---|---|---|
| Recette fixe | 35 | **43** | 48 |
| Règles écrites | 42 | **49** | 51 |
| Personne | 48 | **50** | 52 |
| Agent | 45 | **50** | 51 |

Un score dépend des questions posées. On a donc tiré les questions au sort 10 000 fois (*bootstrap*) pour voir si l'agent reste premier :

| Agent contre | Gagnées | Perdues | Premier dans |
|---|---|---|---|
| Recette fixe | 9 | 2 | 98,7 % des tirages |
| Règles écrites | 3 | 2 | 66,4 % |
| Personne | 2 | 2 | 49,2 % |

Il fallait 90 % contre la recette **et** contre les règles pour déclarer l'agent meilleur. **Il n'y a donc pas de gagnant net.**

**Tous les scores ont baissé** par rapport aux questions de travail, même celui de la recette fixe. Les nouvelles questions sont donc peut-être un peu plus difficiles. La baisse de l'agent (de 54 à 50) peut aussi venir du fait qu'il avait choisi son réglage avec les premières.

**Le pronostic de la personne** était que l'agent trouverait au moins 53 questions et serait devant. Il n'est pas confirmé.

## Les explications

Sans gagnant net, la règle prévue était de juger les explications. Le code en a tiré 10 au sort. Pour chacune, une personne a vu la place de chaque passage à chaque étape, avec les textes. Elle devait vérifier que la bonne étape est accusée et que les faits sont vrais.

**Les 10 ont été jugées justes. L'agent est donc utile, d'après la règle.**

Trois choses limitent ce résultat :

- **Seulement 7 questions différentes.** Trois sont sorties deux fois, car les trois lancements se ressemblent.
- **La cause n'est pas toujours la même d'un lancement à l'autre.** Pour 5 échecs sur 39, les trois lancements n'accusent pas la même étape. L'un de ces cas est dans le tirage : le bon passage est passé de la 7e à la 11e place, et on peut accuser la recherche ou le reranker.
- **Une seule personne a jugé.**

L'agent a aussi signalé de vrais défauts de lecture, comme des en-têtes de tableaux mélangés dans le rapport de VINCI. Dans le premier lancement guidé, il a fait une fausse alerte : il a cru mal lu un tableau qui était seulement coupé.

## Ce qui échoue encore

Au premier résultat, six questions cachées sont ratées par les quatre concurrents. Deux exemples :

| Question | Pourquoi |
|---|---|
| De combien la hausse des stocks a-t-elle réduit la trésorerie de Legrand ? | La réponse est une ligne d'un grand tableau. Les textes qui parlent de trésorerie passent devant |
| Peut-on deviner les résultats annuels de Schneider Electric à partir du semestre ? | La bonne phrase parle de « résultats intermédiaires » et de « conjoncture économique ». Les passages lus donnent surtout les chiffres du semestre |

Le même problème revient depuis la V1 : la recherche préfère un texte qui parle du sujet au passage qui donne la réponse.

## Une correction après la mesure

Claude a relu tous les échecs des quatre concurrents, comme prévu. Trois bonnes réponses avaient été oubliées. Une personne les a acceptées, puis les quatre réglages ont été mesurés de nouveau :

| Concurrent | Premier résultat | Après correction |
|---|---|---|
| Recette fixe | 43 | 46 |
| Règles écrites | 49 | 49 |
| Personne | 50 | 50 |
| Agent | 50 | 50 |

**Après correction, l'avance de l'agent sur la recette fixe n'est plus sûre :** 87,8 % des tirages, sous le seuil de 90 %. La décision suit le premier résultat, comme prévu. Elle aurait été la même avec le second.

## Quand utiliser l'agent ?

- **Pour seulement trouver un bon réglage,** les règles écrites suffisent peut-être : elles sont gratuites et presque aussi bonnes ici.
- **Pour comprendre ce qui bloque,** l'agent apporte ce que les règles ne donnent pas : une explication par échec, et des défauts de lecture à vérifier.

## Limites

- **60 questions, c'est peu.** Un petit écart entre l'agent et les règles ne peut pas être prouvé.
- **Les réglages ont été choisis et jugés sur les mêmes documents.** Les questions cachées sont nouvelles, mais pas les cinq rapports. On ne sait pas si ces réglages marchent sur d'autres documents.
- **Claude est partout.** Il a écrit les questions, les règles et la consigne de l'agent, et l'agent utilise aussi Claude. Il connaissait déjà des résultats en écrivant les règles et la consigne. L'agent a pu être avantagé.
- **La lecture des PDF n'est pas parfaite.** Une personne a contrôlé 20 pages : 17 étaient correctes. Le lecteur avait aussi été amélioré avec ces rapports, avant l'écriture des questions.
- **L'objectif de 54 était déjà dans la règle d'arrêt.** L'agent s'est arrêté dès qu'il l'a atteint : il n'a utilisé que 3 essais sur 5.

## Refaire ces résultats

```bash
uv run ragwright regles --corpus finance
uv run ragwright agent --corpus finance --mode auto --lancement 4
uv run ragwright finale
uv run ragwright juger
```

Le lancement 4 est un nouveau lancement : les trois premiers comptent seuls dans la comparaison. Les PDF ne sont pas dans ce dépôt : voir le [README](../README.md).
