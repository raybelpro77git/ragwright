# Les règles écrites

Écrit le 30 décembre 2026, avant de lancer les règles.

## Pourquoi

Les règles sont un concurrent de l'agent, sans LLM. Si l'agent ne fait pas mieux qu'elles, le LLM ne sert à rien.

## Comment elles choisissent un essai

1. Elles partent de la recette fixe : par titres, 512 tokens, nom du document, en-têtes répétés, harrier puis Qwen.
2. Elles prennent leur meilleur essai et comptent ses échecs par cause.
3. Elles traitent la cause la plus fréquente. À égalité, elles prennent la première du tableau.
4. Elles essaient le premier remède qui n'a pas encore servi. S'il n'y en a plus, elles passent à la cause suivante.

| Cause | Comment le code la reconnaît | Remèdes, dans l'ordre |
|---|---|---|
| Réponse coupée | Aucun passage ne contient toute la réponse | Passages deux fois plus grands |
| Titre perdu | La réponse est entière, mais il manque le titre ou l'en-tête nécessaire | Répéter les titres ; répéter les en-têtes ; passages deux fois plus grands |
| Bon passage absent | La recherche ne le place pas dans les 50 premiers | Ajouter BM25 ; ajouter BM25 avec les racines ; répéter les titres ; passages deux fois plus petits |
| Bon passage mal classé | Il est dans les 50 premiers, mais trop loin | Avec un reranker : combiner ; changer de reranker ; passages deux fois plus petits. Sans reranker : ajouter Qwen ; ajouter BGE ; passages deux fois plus petits |

## Quand elles s'arrêtent

- L'objectif de 54 questions est atteint ;
- ou 5 essais sont faits, sans compter la recette ;
- ou il ne reste aucun remède.

Elles gardent l'essai qui trouve le plus de questions à 1 000 tokens. À égalité, le score à 500 tokens décide, puis l'essai le plus ancien.

Un essai déjà fait par un autre concurrent n'est pas relancé, mais il compte. Les règles ne voient jamais un résultat qu'elles n'ont pas demandé.

## Limites

- **Les règles ont été écrites après les essais de la personne.** Claude connaissait donc déjà cinq résultats sur ces questions. L'ordre des remèdes suit une logique générale, mais il a pu être influencé.
- Les règles ne lisent pas les textes. Elles ne voient pas, par exemple, que les échecs portent surtout sur des tableaux.
- Elles n'essaient jamais les lignes réécrites, ni un autre découpage que celui par titres : aucune cause ne les désigne clairement.
