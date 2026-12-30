# La comparaison finale

Écrit le 30 décembre 2026, avant de mesurer le moindre réglage sur les questions cachées.

## Ce qui est comparé

| Concurrent | Réglage choisi | Questions de travail |
|---|---|---|
| Recette fixe | titres, 512, en-têtes répétés, harrier puis Qwen | 48 sur 60 |
| Règles écrites | titres, 256, en-têtes répétés, harrier et BGE combinés | 52 sur 60 |
| Personne | titres, 256, lignes réécrites, harrier et BGE combinés | 52 sur 60 |
| Agent, trois lancements | titres, 256, en-têtes répétés, harrier et BM25 (racines), Qwen combiné | 54 sur 60 |

Les trois lancements de l'agent ont choisi le même réglage. Tous les choix sont enregistrés dans `essais/finance/` avant l'écriture des questions cachées. La commande `finale` les lit dans ces fichiers.

## La mesure

- Les 60 questions cachées de `data/questions/cachees/finance.jsonl`, toutes acceptées par une personne.
- La même règle que pour les autres essais : la réponse et son contexte doivent être dans les 1 000 premiers tokens lus.
- Les tirages au sort des questions (*bootstrap*) comparent l'agent à chaque concurrent. Une égalité compte pour moitié.

## La décision

1. **L'agent est utile** s'il est premier dans au moins 90 % des tirages, contre la recette fixe et contre les règles écrites.
2. **L'agent n'est pas utile** si la recette fixe ou les règles écrites le battent dans au moins 90 % des tirages.
3. **Sinon, il n'y a pas de gagnant net.** L'agent est alors utile seulement si ses explications sont justes : une personne juge 10 explications tirées au sort (graine 2026) parmi celles des trois lancements automatiques. Il en faut au moins 8 qui désignent la vraie cause.

La comparaison avec la personne est montrée, mais ne décide de rien.

## Si une preuve est fausse

Six des 60 questions de travail avaient une preuve oubliée ou trop stricte. Cela peut arriver aussi ici.

- Claude relira tous les échecs de tous les concurrents, pas seulement ceux de l'agent.
- Une correction sera acceptée par une personne, puis appliquée à tous les concurrents.
- Le rapport donnera les deux résultats, avant et après correction. **La décision suit le premier résultat.** Si la correction la change, le rapport le dira.

## Ce qui est attendu

Avec 60 questions, seul un grand écart peut être prouvé. L'absence de gagnant net est donc le résultat le plus probable. Le score de l'agent pourrait aussi baisser : son réglage a été choisi avec les questions de travail.

## Comment juger une explication

Écrit le 30 décembre 2026, après le résultat final (pas de gagnant net), mais avant de tirer les explications au sort.

La commande `juger` tire 10 explications parmi toutes celles des trois lancements automatiques. Le tirage est enregistré une seule fois dans `essais/finance/agent/jugement.json`. La même question peut sortir plusieurs fois, car les trois lancements se ressemblent.

Une personne voit l'explication, la place de chaque passage à chaque étape et les passages lus. L'explication est **juste** si :

1. L'étape accusée est celle qui a le plus pesé, avec les définitions données à l'agent.
2. Ce que l'agent dit des passages est vrai. Un petit détail faux ne compte pas s'il ne change pas la cause.

Claude ne donne pas son avis avant celui de la personne.
