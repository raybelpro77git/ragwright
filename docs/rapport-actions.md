# Rapport de la V4 : essayer depuis l'interface

31 décembre 2026. Plan et objectifs écrits avant le premier essai lancé depuis la page : [plan-actions.md](plan-actions.md).

## Réponse courte

**Les quatre objectifs sont atteints.** Un nouveau PDF est allé du dépôt au premier essai sans ouvrir le terminal, une fois l'interface lancée. Un essai lancé depuis la page donne exactement le même résultat que depuis le terminal.

| Objectif | Résultat |
|---|---|
| 1. Même résultat dans la page et dans le terminal | Fichiers identiques : 30 questions, 122 passages lus |
| 2. L'essai 4 est retrouvé avec le nouveau système de modèles | 30 questions sur 30, avec les mêmes passages et les mêmes scores |
| 3. Un nouveau modèle comparé sans toucher au code | Fait avec Qwen3-Embedding-0.6B |
| 4. Un nouveau PDF, du dépôt au premier essai, sans le terminal | Fait avec un contrat d'assurance auto de 60 pages |

## Changer un réglage

BGE à la place de Qwen pour relire les passages, sur le contrat d'habitation :

| | Qwen | BGE |
|---|---|---|
| Questions trouvées sur 30 | 20 | 20 |
| Temps de relecture | 31 s | **11 s** |

Une question est gagnée et une est perdue. On ne peut pas dire que l'un est meilleur, mais BGE est presque trois fois plus rapide ici.

## Ajouter un modèle

Avant de télécharger un modèle, ragwright lit sa fiche. Voici ce qu'il répond pour quatre modèles réels :

| Modèle | Réponse | Raison |
|---|---|---|
| Qwen3-Embedding-0.6B | Accepté | |
| jina-embeddings-v5-text-small | Refusé | Il demande d'exécuter son propre code |
| BGE-M3 | Refusé | Ses poids ne sont pas au format safetensors |
| Qwen3-Embedding-8B | Refusé | Il pèse 15 Go et la carte en a 8,6 |

Qwen3-Embedding-0.6B a la même architecture et la même taille que harrier, mais un autre entraînement. Sur le contrat d'habitation :

| Tokens lus | harrier | Qwen3-Embedding |
|---|---|---|
| 500 | 18 | 16 |
| 1 000 | 20 | 20 |
| 2 000 | 22 | 20 |

**harrier est gardé :** rien ne montre qu'un changement serait utile.

## Préparer un nouveau PDF

![L'écran Projets, au moment de donner son accord](images/projets.png)

| Étape | Ce qui s'est passé |
|---|---|
| Lecture | 60 pages, 18 tableaux, 4 mots introuvables |
| Écriture | 20 questions, avec 61 appels au modèle Claude Sonnet 5.6 |
| Validation | 20 questions acceptées sans correction, en 12 minutes |
| Premier essai | 8 questions sur 10 |
| Objectif | 9 sur 10, écrit avant l'essai suivant |
| Deuxième essai | **9 sur 10**, en écrivant aussi les titres devant chaque passage |

Le workflow agentique enchaîne trois agents dans un ordre fixe : le rédacteur écrit une question, le chercheur trouve les autres réponses, puis le relecteur répond sans connaître la réponse attendue. Ils n'ont aucun outil, et le code vérifie chaque réponse.

Les deux échecs du premier essai avaient la même cause : le passage était lu, mais il avait perdu son titre. Répéter les titres en a réparé un. Pour l'autre, le bon passage est maintenant complet, mais il est 3e et dépasse la limite de 1 000 tokens.

## Ce que la construction a montré

- **Les niveaux de titres restent le point faible.** Dans ce contrat, ragwright écrit devant la liste des pièces un titre sur la responsabilité civile, sans rapport avec elle.
- **Des tests supposaient un seul projet et un seul modèle.** Le premier nouveau modèle, puis le premier nouveau projet, les ont fait échouer. Ils sont corrigés.
- **La bibliothèque qui fait les appels (Claude Agent SDK) utilise aussi le modèle Haiku** pour de petites tâches de fond. La demande d'accord le dit maintenant.

## Limites

- **La V4 permet d'essayer, pas de conclure.** Chaque comparaison porte sur un seul document, et les écarts peuvent venir du hasard.
- **10 questions, c'est très peu.** Deux d'entre elles viennent de la même liste de pièces et se ressemblent beaucoup. 8 sur 10 reprennent les mots du document, ce qui les rend plus faciles.
- **Les deux contrats viennent du même assureur.** Un PDF mis en page autrement peut être moins bien lu.
- **Les questions cachées du nouveau contrat n'ont pas été utilisées.** Les réglages essayés ici ne sont donc pas confirmés.
- **On ne peut ajouter que des modèles d'embeddings,** pas des modèles de relecture.
- **L'interface a été testée par une seule personne,** qui suit le projet depuis le début.

## La suite

La V5 ajoutera un LLM qui répond à partir des passages trouvés, un autre qui juge ses réponses, et le choix du nombre de tokens lus.
