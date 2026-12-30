# Changer la consigne de Qwen aide-t-il ?

30 décembre 2026. Plan écrit avant la mesure : [plan-consignes.md](plan-consignes.md).

## Réponse courte

**Peut-être, mais ce n'est pas prouvé.** La consigne de la personne est la meilleure des trois, avec 55 questions trouvées sur 60 au lieu de 54. Une question d'écart peut venir du hasard. D'après la règle écrite d'avance, la consigne actuelle est donc gardée.

## Résultats

Même réglage pour les trois essais. Seule la consigne change.

| Consigne | Essai | 500 tokens lus | **1 000** | 2 000 | Première dans |
|---|---|---|---|---|---|
| Actuelle | 24 | 48 | **54** | 58 | – |
| **Personne** | 25 | 51 | **55** | 58 | 67,0 % des tirages |
| Agent | 26 | 50 | **54** | 58 | 49,9 % |

Il fallait 90 % pour remplacer la consigne actuelle.

## Qwen réagit pourtant à la consigne

Voici combien de fois il met le bon passage en premier, avant la fusion avec la recherche :

| Consigne | Réponses dans un tableau (30) | Réponses dans un texte (30) | Total |
|---|---|---|---|
| Actuelle | 8 | 22 | 30 |
| Personne | 11 | 26 | **37** |
| Agent | **14** | 20 | 34 |

- **La consigne de la personne aide un peu partout.** Elle dit que la réponse peut être « dans un tableau ou dans le texte ».
- **Celle de l'agent aide surtout les tableaux,** et perd un peu sur les textes. L'agent l'avait lui-même annoncé comme un risque.

Ce compte ne décide de rien. Pour la personne, 11 questions gagnent la première place et 4 la perdent : c'est encourageant, mais pas certain.

**Pourquoi le score bouge si peu ?** L'ordre final réunit Qwen et la recherche. Un passage mieux noté par Qwen peut donc rester loin si la recherche l'a mal classé.

## Ce que chaque consigne change

| Question | Actuelle | Personne | Agent |
|---|---|---|---|
| Effet des prix sur la marge de Schneider Electric (`f005`) | ratée | trouvée | ratée |
| Croissance des Automatismes industriels (`f006`) | ratée | trouvée | ratée |
| Valeur nette des constructions de Legrand (`f022`) | ratée | trouvée | trouvée |
| Résultat de VINCI Airports, en part des ventes (`f010`) | trouvée | ratée | ratée |
| Dettes bancaires d'Accor (`f038`) | trouvée | ratée | trouvée |

Les trois gains de la personne étaient bien la cible : des tableaux qui donnent le chiffre, mais que Qwen faisait descendre.

Trois questions restent ratées avec les trois consignes (`f013`, `f036`, `f042`). L'agent l'avait prévu : leur problème vient surtout du découpage ou de la recherche. Il s'est en revanche trompé sur `f042`, où il soupçonnait une erreur de mesure. La réponse et sa phrase d'annonce sont bien lues, mais dans deux passages différents. Sa consigne ne lui disait pas que c'est un échec.

## Limites

- **Une piste, pas une preuve :** ces 60 questions ont déjà servi à choisir le réglage, et des échecs ont été lus avant d'écrire les consignes.
- **Une seule consigne par auteur.** Une autre phrase aurait pu donner un autre résultat.
- **La consigne de la personne a été corrigée et traduite par Claude.**
- **Seulement des rapports financiers en français.**

## La suite

La consigne de la personne mérite d'être testée sur de nouveaux documents, avec de nouvelles questions cachées. Les trois échecs qui restent demandent autre chose : garder un tableau avec la phrase qui l'annonce.

## Refaire ces résultats

```bash
uv run ragwright consignes
```

Les trois consignes et l'analyse complète de l'agent sont dans `essais/finance/consignes.json`.
