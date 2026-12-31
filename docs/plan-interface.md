# Voir et comprendre les résultats dans une interface

Écrit le 31 décembre 2026, après la validation de la maquette et avant de coder.

## Pourquoi

Les résultats sont dans plus de 300 fichiers, des rapports et des pages séparées. Pour comprendre un échec, il faut ouvrir plusieurs fichiers. L'interface réunit tout au même endroit, sur l'ordinateur de la personne.

## Les trois étapes

| Étape | Ce qu'on construit |
|---|---|
| V3.1 | Le serveur local et l'écran **Résultats** : les essais, l'objectif et la mesure finale |
| V3.2 | L'écran **Questions** : les passages lus, la page du PDF surlignée et l'explication de l'agent |
| V3.3 | L'écran **Architecture** : le schéma du RAG, où l'on suit une question étape par étape |

## Les règles

- **Lecture seule.** L'interface montre ce qui est enregistré. Elle ne lance aucun essai et ne recalcule aucun score.
- **Les questions cachées restent cachées.** Seuls les totaux sont montrés, jamais les questions ni leurs identifiants.
- **Tout reste sur l'ordinateur.** Le serveur répond seulement à l'adresse locale.
- **Seuls les essais comparables sont montrés.** Les autres sont comptés, avec la raison.

## Les outils

- **Serveur :** FastAPI. Il saura aussi recevoir un document ou lancer un essai dans une prochaine version.
- **Page :** React, TypeScript et MUI, puis React Flow pour le schéma.

## Les objectifs

- **Chiffres :** 100 % des chiffres affichés sont identiques aux fichiers.
- **Compréhension :** sur 10 échecs, la personne trouve la bonne cause d'au moins 8, en moins d'une minute chacun, sans ouvrir de fichier. L'explication de l'agent est cachée pendant ce test.

## Ce qui vient après

La V4 ajoutera les actions : déposer un document, ajouter ou changer un modèle, et lancer un essai depuis la page. Le serveur MCP viendra ensuite, en V5. Les deux utiliseront les mêmes fonctions.

## La limite connue d'avance

La personne qui fera le test connaît déjà plusieurs de ces échecs. Le résultat sera donc un peu optimiste.

## Le test de compréhension

Écrit le 31 décembre 2026, après la construction des trois écrans et avant le test.

La personne donne une cause pour chaque échec, parmi trois :

| Cause | Règle qui décide de la bonne réponse |
|---|---|
| **Découpage** | Aucun passage ne contient la réponse et tout ce qu'il faut pour la comprendre |
| **Recherche** | Avant la relecture, le bon passage est après la 10e place |
| **Relecture** | Avant la relecture, il est dans les 5 premiers. Elle le fait descendre au moins deux fois plus bas |

- Les autres échecs sont écartés, car deux causes peuvent se défendre.
- Les 10 échecs sont tirés au sort : 3 de découpage, 3 de recherche et 4 de relecture. `q001` et `q087` sont exclus, car ils ont déjà été expliqués.
- La règle utilise seulement les places enregistrées, jamais l'avis de l'agent.

| Documents | Essai | Questions |
|---|---|---|
| Assurance habitation | 4 | `q090`, `q097`, `q099` |
| PDF techniques | 36 | `p016`, `p036` |
| Notices de médicaments | 45 | `r013`, `r032`, `r061`, `r087`, `r094` |

**La limite :** l'interface marque un titre perdu en rouge sur le découpage. Ces 3 échecs sont donc faciles. Les 7 autres demandent de lire les places.
