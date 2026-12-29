# Rapport de la V0 : quel découpage pour les RCP ?

29 décembre 2026

## Réponse courte

**Il faut couper le document à chaque titre.** Cette stratégie trouve jusqu'à 129 questions sur 152, contre 97 pour un découpage à taille fixe.

Les autres réglages comptent beaucoup moins : une fois qu'on coupe par titres, on ne peut pas dire lequel est le meilleur. Le choix retenu est l'essai 34 :

- couper à chaque titre ;
- 512 tokens au maximum par passage ;
- écrire seulement le nom du médicament devant chaque passage.

Il garde les 152 réponses entières, et c'est l'un des réglages les plus simples.

## Les mots utilisés

Un RAG découpe les documents en **passages**, puis cherche les passages les plus proches d'une question. Un **token** est un petit morceau de texte lu par le modèle : dans ces documents, un mot fait environ 2 tokens.

Chaque essai combine trois réglages.

**1. La stratégie : où couper ?**

| Nom | Où elle coupe |
|---|---|
| Taille fixe | À intervalles réguliers, entre deux mots, sans regarder le sens |
| Récursif | Entre deux paragraphes si possible, sinon deux lignes, deux phrases ou deux mots |
| Par titres | À chaque titre du document, puis comme le récursif si la partie est trop longue |

**2. La taille maximale d'un passage :** 128, 256 ou 512 tokens.

**3. Le contexte : qu'écrit-on devant chaque passage ?** Une fois séparé du document, un passage ne dit pas toujours de quoi il parle. On ajoute donc une ligne devant.

| Nom | Ligne ajoutée devant « La posologie est de 50 mg/kg/jour » |
|---|---|
| Nom seul (« nom ») | `PYOSTACINE 500 mg` |
| Nom et titres | `PYOSTACINE 500 mg > 4.2 Posologie > Enfants` |

L'exemple est raccourci. Avec « nom seul », le titre « Enfants » peut quand même être dans le passage, s'il n'a pas été coupé de son texte.

Le **repère** est le découpage écrit à la main pour le projet précédent, rag-medicaments.

## Ce qui a été mesuré

- **Documents :** 100 RCP (notices officielles pour les professionnels de santé).
- **Questions :** 152, avec l'endroit exact de la réponse fixé avant tout découpage.
- **Recherche :** `harrier-oss-v1-0.6b`, comparaison exacte dans Qdrant, sans second modèle pour reclasser les passages (*reranker*). Elle ne change jamais.
- **Règle :** une question est trouvée si la réponse entière est dans les 1 000 premiers tokens lus. Pour 24 questions, la réponse serait trompeuse sans un titre ou une phrase d'annonce : il doit alors être dans le même passage.

## Résultats

Questions trouvées sur 152, à 1 000 tokens lus :

| Stratégie | 128, nom | 128, nom et titres | 256, nom | 256, nom et titres | 512, nom | 512, nom et titres |
|---|---|---|---|---|---|---|
| Taille fixe | 69 | 74 | 97 | 100 | 103 | 102 |
| Récursif | 103 | 113 | 105 | 114 | 109 | 102 |
| **Par titres** | 120 | 123 | 127 | **129** | **129** | 127 |

Repère : 132. Il a été écrit pour ces documents, donc il n'est pas compté comme concurrent.

### Où couper ?

| Comparaison | Gagnées | Perdues | Écart, intervalle à 95 % |
|---|---|---|---|
| Taille fixe → par titres (256, nom) | 34 | 4 | +19 à +41 |
| Récursif → par titres (256, nom) | 26 | 4 | +12 à +32 |
| Taille fixe → récursif (256, nom) | 18 | 10 | -2 à +18 |

Un score dépend des questions posées. On a donc tiré les questions au sort 10 000 fois et refait le classement à chaque fois (*bootstrap*). Un essai par titres arrive premier dans plus de 99,9 % des tirages. Le seuil fixé avant les essais était de 90 %.

Couper par titres agit de deux façons :

1. **Moins de réponses abîmées,** c'est-à-dire coupées en deux ou séparées d'un titre nécessaire : 24 avec le découpage simple, 0 avec l'essai 34.
2. **Un meilleur classement :** parmi les réponses restées entières, 85 % sont trouvées, contre 76 %.

### Faut-il répéter les titres ?

Nombre de questions gagnées ou perdues en passant de « nom seul » à « nom et titres » :

| Stratégie | 128 | 256 | 512 |
|---|---|---|---|
| Taille fixe | +5 | +3 | -1 |
| Récursif | **+10** | **+9** | **-7** |
| Par titres | +3 | +2 | -2 |

Les écarts en gras sont nets : leur intervalle à 95 % ne contient pas zéro. Avec autant de comparaisons, l'un d'eux peut quand même venir du hasard.

Répéter les titres aide surtout un découpage qui les a séparés de leur texte. Quand on coupe déjà par titres, aucun gain n'est visible.

### Quelle taille ?

Avec le découpage par titres, 256 et 512 donnent des scores trop proches pour choisir. 128 semble moins bon, mais l'écart n'est pas certain.

## Ce qui échoue encore

14 questions échouent dans les cinq meilleurs essais (22, 25, 34, 37 et 38). Avec l'essai 34, toutes les réponses sont entières : les 23 échecs viennent uniquement du classement. Changer encore le découpage n'aiderait donc probablement pas beaucoup. Il faudrait plutôt améliorer la recherche.

## L'objectif était trop facile

L'objectif de l'agent, fixé après le premier essai, était de trouver 115 questions en 8 essais. Les six essais par titres le dépassent.

L'erreur venait du calcul : il supposait que la recherche resterait aussi bonne qu'avant, alors que couper par titres améliore aussi le classement.

Un agent qui choisirait 8 configurations au hasard parmi les 18 aurait :

- 99 % de chances d'atteindre 115 ;
- 71 % de chances d'atteindre 129, le meilleur score hors repère.

Sur les RCP, atteindre cet objectif ne prouverait donc pas que l'agent est utile. L'objectif n'a pas été modifié. **La suite commence par des documents plus difficiles, des PDF techniques, et l'agent viendra après.**

## Peut-on croire ces chiffres ?

- **Un score connu est retrouvé :** 36 questions sur 40, avec les 4 mêmes questions ratées que dans rag-medicaments.
- **Les résultats ont été calculés de deux façons différentes, et elles sont d'accord.** La première compare des positions : la réponse va du caractère 992 au caractère 1 087, et ce passage contient-il toute cette zone ? La seconde recolle les textes lus et y cherche la phrase mot pour mot. Elles donnent la même réponse, trouvée ou ratée, pour les 152 questions des 19 essais, soit 2 888 cas.
- **Chaque défaut volontaire est repéré :** texte supprimé, phrase coupée, titre retiré, passages mélangés.

### Une erreur trouvée et corrigée

Les 19 découpages ont d'abord été mesurés dans les essais 1 à 19. Les deux façons de calculer n'étaient pas d'accord pour deux résultats.

Dans les fichiers, les signes `##` marquent un titre ou un sous-titre. Ils faisaient partie de la réponse attendue :

| | Texte |
|---|---|
| Réponse attendue | `## Aucun effet du latanoprost sur la fertilité…` |
| Passage trouvé | `Aucun effet du latanoprost sur la fertilité…` |

Aucun mot ne manque, mais la mesure comptait la réponse comme coupée. C'était une erreur de la mesure, pas du découpage.

Les signes `##` ne comptent plus, et les 19 découpages ont été mesurés à nouveau, dans les essais 20 à 38. Deux scores ont gagné une question :

| Découpage | Avant | Après |
|---|---|---|
| Taille fixe, 128 tokens, nom seul | 68 | 69 |
| Repère | 131 | 132 |

Les conclusions ne changent pas. Les fiches des essais 1 à 19 sont conservées, et ce rapport utilise uniquement les essais 20 à 38.

## Limites

- **Ces résultats valent pour les RCP et pour harrier.** Les RCP ont des titres clairs, ce qui avantage le découpage par titres.
- **Les réponses attendues ont été relues par une IA,** sans contrôle humain ni médical.
- **Le découpage retenu a été choisi sur ces mêmes 152 questions.** Son score est donc peut-être un peu optimiste. Les 119 questions cachées n'ont pas été utilisées.
- **Les tableaux ne sont presque pas testés :** seulement 10 des 176 questions relues ont leur réponse dans un tableau.
- **Les titres nécessaires comptent peu :** ils sont exigés pour 24 questions sur 152.
- **Aucun outil extérieur n'a confirmé ces chiffres.** Les deux calculs font partie du même projet : ils peuvent partager une même erreur de départ, par exemple une réponse attendue mal placée. Une comparaison avec [chunklab](https://github.com/Ludovico-Chieffallo/chunklab), un autre projet qui compare des découpages, était prévue mais n'a pas été faite.

## Refaire ces résultats

```bash
uv run ragwright verifier
uv run ragwright recalculer
uv run ragwright grille
uv run ragwright comparer 20 22
uv run ragwright carte
```

La commande `grille` ne relance que les configurations sans résultat. Les textes des RCP ne sont pas dans ce dépôt : voir le [README](../README.md).
