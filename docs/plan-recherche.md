# Plan des essais de recherche

Écrit le 30 décembre 2026, avant de lancer le moindre essai.

## Pourquoi

Avec le meilleur découpage, 201 questions sur 232 sont trouvées : 129 sur 152 pour les notices de médicaments, et 72 sur 80 pour les PDF. Les 31 échecs ont la même cause : la recherche place le bon passage trop loin. Pour 29 d'entre eux, il est pourtant dans les 50 premiers.

## Ce qui ne change pas

- Le découpage : par titres, 512 tokens, avec le nom du document. Pour les PDF, l'en-tête d'un tableau coupé est répété.
- La mesure : une question est trouvée si la réponse est dans les 1 000 premiers tokens lus.
- Les questions. Les questions cachées ne sont pas utilisées.

## Les essais

| Essai | Recherche |
|---|---|
| 1 | BM25 seul |
| 2 | harrier + BM25 |
| 3 | harrier + BM25, avec les mots réduits à leur racine |
| 4 | harrier, puis le reranker Qwen |
| 5 | harrier, puis le reranker BGE |
| 6 | la meilleure fusion (2 ou 3), puis le meilleur reranker (4 ou 5) |

- La fusion utilise les rangs : 1 / (60 + rang harrier) + 1 / (60 + rang BM25).
- Le reranker relit les 50 premiers passages et décide seul de leur ordre.
- Qwen reçoit une seule consigne pour tous les documents, écrite avant les essais : « Given a question about technical or medical documentation, retrieve the passage that contains the answer ».
- Pour l'essai 6, à égalité, le score à 500 tokens décide, puis l'ordre du tableau.

## L'objectif

Trouver au moins **211 questions sur 232**, soit 10 de plus.

Une recherche est retenue si :

1. elle bat harrier seul dans au moins 90 % des tirages au sort des questions ;
2. elle ne fait baisser aucun des deux groupes de documents.

Si la meilleure ne bat pas une recherche plus simple dans 90 % des tirages, la plus simple est gardée. Si aucune n'est retenue, harrier reste seul.

## Pronostic de l'auteur

L'essai 6 gagnera, avec les racines et Qwen.

## Ce qui peut fausser le résultat

- 29 questions sur les PDF reprennent les mots du document, ce qui avantage BM25. Le score des questions formulées autrement sera donné à part.
- Six essais sur les mêmes questions augmentent le risque qu'un bon score vienne du hasard. Le résultat devra être confirmé plus tard sur les questions cachées.

## Ajout après les six essais

Écrit le 30 décembre 2026, après avoir vu les six premiers résultats et avant de lancer le septième.

| Essai | Recherche |
|---|---|
| 7 | harrier et Qwen combinés |

Qwen gagne 20 questions, mais en perd 11 que harrier trouvait. L'essai 7 fusionne donc leurs rangs, au lieu de laisser Qwen décider seul : 1 / (60 + rang harrier) + 1 / (60 + rang Qwen), pour les 50 premiers passages.

Un seul réglage est essayé, avec la même formule que pour BM25. L'objectif et la règle de décision ne changent pas. Comme cet essai a été choisi en regardant les résultats, un bon score vaudra moins que s'il avait été prévu dès le départ.
