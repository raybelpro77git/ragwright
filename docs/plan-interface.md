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
