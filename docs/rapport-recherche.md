# Rapport de la V1.5 : comment mieux retrouver les bons passages ?

30 décembre 2026

## Réponse courte

**Un reranker, Qwen, aide probablement. La recherche par mots exacts, BM25, n'aide pas.** Relire les 50 premiers passages avec Qwen fait passer le score de 201 à 210 questions trouvées sur 232.

**L'objectif était 211 : il n'est pas atteint.** Et le gain n'est pas certain : l'écart réel est entre −2 et +20 questions, avec un intervalle à 95 %. Il vient surtout des notices de médicaments. Sur les PDF techniques, le score ne change pas.

La règle écrite avant les essais garde donc cette recherche :

1. harrier classe tous les passages par le sens ;
2. Qwen relit les 50 premiers et décide de leur ordre.

## Pourquoi ces essais ?

Avec le meilleur découpage, les 31 questions ratées avaient toutes la même cause : la recherche plaçait le bon passage trop loin. Pour 29 d'entre elles, il était pourtant dans les 50 premiers. Le [plan](plan-recherche.md), l'objectif et la règle de décision ont été écrits avant de lancer les essais.

## Les mots utilisés

| Nom | Ce qu'il fait |
|---|---|
| **harrier** | Classe les passages par le sens |
| **BM25** | Classe les passages par les mots en commun avec la question. Un mot rare compte plus |
| **Racines** | Réglage de BM25 : « alimenter » et « alimente » deviennent le même mot |
| **Fusion** | Réunit deux classements d'après les rangs : 1 / (60 + rang 1) + 1 / (60 + rang 2) |
| **Reranker** | Modèle plus lent, qui lit la question et un passage ensemble, puis donne une note |

## Résultats

Le découpage ne change pas : par titres, 512 tokens, avec le nom du document. Une question est trouvée si la réponse est dans les 1 000 premiers tokens lus.

| Recherche | Notices (152) | PDF (80) | Total (232) | Tirages gagnés | Décision |
|---|---|---|---|---|---|
| harrier seul | 129 | 72 | 201 | – | Point de départ |
| BM25 seul | 97 | 64 | 161 | 0 % | Écartée |
| harrier + BM25 | 123 | 71 | 194 | 11 % | Écartée |
| harrier + BM25 (racines) | 126 | 68 | 194 | 11 % | Écartée |
| **harrier → Qwen** | **138** | **72** | **210** | **95 %** | **Gardée** |
| harrier → BGE | 132 | 73 | 205 | 75 % | Écartée |
| harrier + BM25 (racines) → Qwen | 137 | 72 | 209 | 93 % | Retenue, mais pas meilleure |
| harrier et Qwen combinés | 133 | 73 | 206 | 88 % | Écartée |

« Tirages gagnés » : on tire les questions au sort 10 000 fois. C'est la part des tirages où la recherche fait mieux que harrier seul. Une recherche est retenue à partir de 90 %, si aucun des deux groupes ne baisse.

| Comparé à harrier seul | Gagnées | Perdues | Écart, intervalle à 95 % |
|---|---|---|---|
| harrier + BM25 | 13 | 20 | −18 à +4 |
| harrier → BGE | 18 | 14 | −7 à +15 |
| **harrier → Qwen** | **20** | **11** | **−2 à +20** |
| harrier et Qwen combinés | 12 | 7 | −4 à +14 |

### Pourquoi BM25 fait baisser le score

Seul, BM25 trouve 40 questions de moins que harrier. La fusion donne pourtant le même poids aux deux : les erreurs de BM25 font donc descendre de bons passages.

Il aide un peu les questions qui reprennent les mots du document : 29 trouvées sur 29, au lieu de 27. Mais il en perd parmi celles qui utilisent d'autres mots : 82 sur 102, au lieu de 86.

### Pourquoi Qwen gagne et perd

Qwen remonte des passages que harrier plaçait loin. « Méthotrexate chez un patient qui a du liquide dans le ventre ? » : le bon passage, qui parle d'ascite, passe de la 41ᵉ à la 1ʳᵉ place.

Mais il perd 11 questions que harrier trouvait. Il choisit souvent le bon document et le mauvais sujet. « Un verre de vin avec la lercanidipine ? » : il met en premier un passage sur le jus de pamplemousse, et la phrase sur l'alcool descend de la 2ᵉ à la 11ᵉ place.

### La combinaison, ajoutée après coup

Cet essai n'était pas dans le plan de départ. Il devait récupérer les 11 questions perdues. Il en récupère 5, mais perd 8 des 20 questions gagnées par Qwen, plus une autre. Quand harrier place un passage en 15ᵉ position, sa note tire le passage vers le bas, même si Qwen le met en premier.

### Le temps

Sur une carte graphique de 8 Go, le reranker ajoute environ 1 seconde par question avec Qwen, et 0,4 seconde avec BGE.

## Peut-on croire ces chiffres ?

- **Deux calculs différents sont d'accord** sur 1 856 résultats sur 1 856.
- **Le gain n'est pas prouvé.** L'intervalle à 95 % contient zéro. La règle de décision, fixée avant les essais, est moins stricte : elle demande de gagner 90 % des tirages.
- **Sept recherches ont été comparées sur les mêmes questions.** La meilleure a donc pu avoir un peu de chance. Une vérification sur les questions cachées, jamais utilisées, reste à faire.

## Limites

- **Un seul réglage par méthode.** Un poids plus faible pour BM25, un autre nombre de passages relus ou une autre consigne pour Qwen pourraient changer les scores.
- **Deux genres de documents seulement**, l'un en français et l'autre en anglais.
- **La mesure a pu refuser de bonnes réponses.** Chaque question a une liste de phrases acceptées comme réponse. Si un autre passage répond aussi, mais n'est pas dans la liste, la question est comptée comme ratée. Une IA (Claude) a donc relu les passages lus pour les 22 échecs de Qwen. Dans 19 cas, la réponse n'y est pas. Trois cas se discutent : `p003`, `q022` et `q033`. La liste n'a pas été changée : il faudrait d'abord relire de la même façon les échecs de toutes les recherches, sinon Qwen serait avantagé. Aucune personne n'a contrôlé cette relecture.
- **Les réponses attendues des notices** n'ont pas eu de contrôle humain ni médical.

## Refaire ces résultats

```bash
uv run ragwright recherche
uv run ragwright recalculer
uv run ragwright recalculer --corpus pdf
uv run ragwright comparer 34 42
```
