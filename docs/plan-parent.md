# Lire ce qui entoure le passage trouvé

Écrit le 31 décembre 2026, avant de coder.

## Pourquoi

Plusieurs échecs sur l'assurance ont la même cause : la réponse est trouvée, mais une phrase nécessaire est restée à côté. Le découpage sépare des phrases qui vont ensemble.

## L'idée

On cherche avec un petit passage, car son vecteur est plus précis. Puis on lit aussi le texte juste avant et juste après. Cette méthode s'appelle la récupération du passage parent (*parent document retrieval*, ou *small-to-big*).

- Le passage trouvé est agrandi des deux côtés, sans couper une phrase ni une ligne de tableau.
- Un texte déjà lu n'est pas compté deux fois. Deux lectures qui se touchent n'en font plus qu'une.
- La limite reste de 1 000 tokens lus. Un passage plus grand prend donc la place d'un autre.

## Les six essais

Seules ces deux tailles changent. Tout le reste vient du réglage que l'agent a choisi sur chaque document :

- **assurance :** par titres, 512 tokens, nom et titres, harrier et Qwen combinés ;
- **finance :** par titres, 256 tokens, nom seul, harrier et BM25, puis Qwen combiné.

Le « réglage actuel » est donc celui de l'agent, avec sa propre taille et sans lecture autour.

| | Lire 512 | Lire 768 | Lire 1 000 |
|---|---|---|---|
| Chercher avec 256 tokens au maximum | essai | essai | essai |
| Chercher avec 512 tokens au maximum | essai | essai | essai |

L'idée d'essayer aussi des passages plus petits vient d'une remarque de la personne.

## Le choix

On prend le réglage qui trouve le plus de questions de travail, assurance et finance ensemble (90). En cas d'égalité, on prend la lecture la plus courte, puis la recherche avec 512 tokens.

| Questions de travail | Réglage actuel | Objectif |
|---|---|---|
| Assurance (30) | 20 | au moins 23 |
| Finance (60) | 54 | au moins 53 |

## La décision

Le réglage choisi est comparé au réglage actuel, une seule fois, sur 90 questions cachées : 60 sur la finance et 30 sur l'assurance. Il devient le nouveau réglage conseillé s'il est premier dans au moins 90 % des tirages au sort.

Si aucun essai n'atteint les deux objectifs, la comparaison est faite quand même, mais elle ne peut pas changer le réglage conseillé.

## Les limites connues d'avance

- Ces questions cachées ont déjà servi à une autre comparaison, mais jamais à choisir un réglage.
- Les 19 questions écrites par la personne ne décident de rien : leurs échecs ont donné l'idée.
- Avec six essais, l'un d'eux peut sembler bon par hasard. Les questions cachées servent à le voir.
- Notre règle demande que toute la preuve soit dans une seule lecture. Sur 11 titres perdus de l'assurance, 4 avaient pourtant tout le nécessaire, dans plusieurs passages lus. La règle ne change pas.
- La limite de 1 000 tokens est un choix. Le résultat à 2 000 sera montré, mais il ne décide pas.

## Changement du plan

Écrit le 31 décembre 2026, après les six essais et avant toute mesure sur les questions cachées.

| Questions de travail | Réglage actuel | Chercher 512, lire 512 | Objectif |
|---|---|---|---|
| Assurance (30) | 20 | 23 | atteint |
| Finance (60) | 54 | 50 | **raté** |
| Total (90) | 74 | 73 | |

Le meilleur des six essais rate donc un objectif. Il ne peut plus être adopté. Le plan disait de faire quand même la comparaison finale. **On ne la fait pas,** pour ne pas utiliser les questions cachées sans raison.

**Ce que les essais montrent :** sur la finance, 6 questions sont perdues. Leur bon passage était classé de la 2e à la 5e place. On lisait 6 passages en moyenne, et seulement 2 après l'agrandissement.

**Deux essais sont ajoutés :** seul le premier passage est agrandi, jusqu'à 512 ou 768 tokens. Les autres restent petits. La taille cherchée est celle que l'agent a choisie sur chaque document.

- Les objectifs et la règle de choix ne changent pas. Le choix se fait maintenant parmi les huit essais.
- **Le risque :** cette idée vient des résultats déjà vus. Les questions de travail peuvent donc être trop optimistes.
- S'il existe un essai qui atteint les deux objectifs, le réglage choisi est comparé une seule fois sur les 90 questions cachées. Sinon, la méthode s'arrête là, sans les utiliser.
