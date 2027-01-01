# Rapport de la V5 : répondre, puis juger les réponses

1er janvier 2027. Plan écrit avant les mesures : [plan-reponses.md](plan-reponses.md).

## Réponse courte

**Oui, un LLM répond bien avec les passages trouvés, et on sait maintenant qui se trompe : la recherche ou lui.** Avec 1 000 tokens lus, Claude Sonnet 5.6 atteint les trois objectifs. Ministral 3 8B, qui fonctionne sur l'ordinateur, en rate un de peu : il se trompe surtout dans les tableaux financiers.

| Objectif, écrit avant | Ministral 3 8B | Claude Sonnet 5.6 |
|---|---|---|
| 71 réponses justes sur les 78 questions où la preuve est lue | 70, **raté** | 77, atteint |
| 18 « je ne trouve pas » sur 20 questions sans réponse | 19, atteint | 20, atteint |
| 95 % des réponses justes citent la preuve | 70 sur 70, atteint | 77 sur 77, atteint |

| Autres objectifs | Résultat | |
|---|---|---|
| L'agent juge est d'accord avec une personne sur 36 réponses sur 40 | 39 sur 40 | atteint |
| Il repère 4 mauvaises réponses sur 5 | 12 sur 12 | atteint |
| Document nouveau : 2 erreurs du LLM au maximum quand la preuve est lue | 0 pour les deux modèles | atteint |

## Pourquoi c'est utile

Jusqu'ici, ragwright mesurait seulement si la preuve était trouvée. Mais une personne lit une **réponse**, pas des passages. Une réponse fausse peut avoir deux causes très différentes :

- **la recherche** n'a pas apporté la preuve ;
- **le LLM** avait la preuve devant lui, et l'a mal lue.

On ne corrige pas ces deux erreurs de la même façon. La V5 les sépare.

## Comment ça marche

1. La recherche trouve les passages. Les deux modèles lisent exactement les mêmes.
2. **L'agent répondeur** écrit les numéros de ses sources, puis sa réponse. Il peut aussi dire « je ne trouve pas ».
3. Le code vérifie que les sources citées existent. Sinon, il redemande une fois.
4. **L'agent juge** compare la réponse avec la réponse attendue, puis avec les passages cités.
5. Le code range chaque réponse : juste, erreur du LLM ou erreur de la recherche.

Ces deux agents n'ont aucun outil. Le répondeur est Ministral ou Claude ; le juge est toujours Claude Sonnet 5.6.

## Peut-on croire le juge ?

Une personne a noté 55 réponses sans connaître le modèle ni l'avis du juge : 15 pour régler la consigne du juge, puis 40 pour le vérifier. Parmi ces 40, 10 avaient été abîmées exprès par le code, avec une autre année ou un autre nombre.

| Vérification | D'accord |
|---|---|
| Toutes les réponses | 39 sur 40 |
| Vraies réponses | 30 sur 30 |
| Réponses abîmées | 9 sur 10 |
| Écrites par Ministral | 19 sur 19 |
| Écrites par Claude | 20 sur 21 |

- **Le seul désaccord est une erreur de la personne :** elle n'avait pas vu une année changée. Sa note n'a pas été corrigée.
- **Le juge n'a pas avantagé Claude,** alors qu'il utilise le même modèle.
- **La grille a changé une fois,** après les 15 premières notes : c'est la question qui dit ce qui est essentiel, et non la réponse attendue. Elle n'a plus bougé ensuite.

## Qui se trompe ?

Sur 90 questions, avec 1 000 tokens lus :

| | Ministral | Claude |
|---|---|---|
| **Réponses justes** | **75** | **81** |
| Erreurs du LLM | 8 | 1 |
| Erreurs de la recherche | 7 | 8 |

- **Claude est limité par la recherche.** Quand il a la preuve, il ne se trompe qu'une fois.
- **Ministral se trompe dans les deux cas.** Sur ses 8 erreurs, 7 viennent des rapports financiers : par exemple, il prend la mauvaise colonne d'un tableau ou fait une addition inutile. Pour le besoin en fonds de roulement d'Accor, il répond 175 millions, qui est la variation, au lieu de 167.
- **Ses erreurs ne se voient pas toutes seules.** Dans cet exemple, la source est la bonne et le nombre est bien dans le tableau.

Le pronostic de la personne était 84 pour Ministral et 87 pour Claude. Il dépassait ce que la recherche permettait avec 1 000 tokens.

## Faut-il donner plus de texte au LLM ?

| Tokens lus | 500 | 1 000 | 2 000 | 4 000 |
|---|---|---|---|---|
| Questions dont la preuve est lue, sur 90 | 70 | 78 | 82 | 84 |
| Réponses justes de Ministral | 64 | **75** | 73 | 71 |
| Questions sans réponse évitées par Ministral, sur 20 | 19 | 19 | 19 | 15 |
| Réponses justes de Claude | non mesuré | 81 | non mesuré | **87** |

**Cela dépend du modèle.** Avec plus de texte, la recherche apporte plus souvent la preuve. Claude en profite. Ministral, lui, se perd parmi les passages proches et invente plus souvent.

L'écart de Ministral entre 1 000 et 2 000 tokens peut venir du hasard. La règle écrite d'avance choisit le plus petit nombre : 1 000. La mesure de Claude avec 4 000 tokens est une exploration, ajoutée après les résultats de Ministral.

## Test final sur un document nouveau

Un contrat d'assurance auto n'avait servi à régler ni les réponses, ni le juge, ni le nombre de tokens. Mesure faite une seule fois, avec 20 questions, dont 10 cachées :

| | Preuve lue | Réponses justes | Dont questions cachées | Erreurs du LLM |
|---|---|---|---|---|
| Ministral, 1 000 tokens | 17 | 19 sur 20 | 9 sur 10 | 0 |
| Claude, 1 000 tokens | 17 | 20 sur 20 | 10 sur 10 | 0 |
| Claude, 4 000 tokens | 18 | 20 sur 20 | 10 sur 10 | 0 |

- **Le système marche aussi sur ce document.** La personne avait prévu 17, 20 et 20.
- **Plus de réponses justes que de preuves lues :** notre mesure de la recherche est stricte. Elle demande aussi le titre ou l'en-tête. Dans ces cas, la réponse était lue sans tout son contexte, et le LLM a quand même répondu juste.
- **Ministral cite moins bien :** pour 3 de ses 19 réponses justes, les sources citées ne disent pas tout. Pour Claude, aucune.
- **Ce n'est pas une preuve de perfection.** Avec zéro erreur sur 17, le vrai taux d'erreur peut encore aller jusqu'à environ 1 sur 6.

## Dans l'interface

- **Réponses :** les totaux, la cause de chaque erreur, l'avis du juge et la page du PDF.
- **Poser une question :** une question libre, avec le modèle de son choix. Personne n'a écrit la bonne réponse, et le juge n'a pas été testé sans elle. La page montre donc la source et deux vérifications du code : la source existe, et les nombres de la réponse y sont. Elles attrapent une invention, mais pas une mauvaise colonne.

## Limites

- **Les 90 questions avaient déjà servi à régler la recherche :** les résultats sont un peu trop bons.
- **Une partie des questions et des réponses attendues a été écrite avec Claude,** ce qui peut l'avantager.
- **Une seule personne a vérifié le juge.** Parmi les 12 mauvaises réponses, 9 étaient abîmées exprès, et peut-être plus faciles à voir.
- **Le test final est petit,** et ne contient pas de questions sans réponse. Un contrat est sans doute plus facile à lire que des tableaux financiers.
- **Certains passages n'ont pas le titre de leur tableau.** Claude hésite alors entre deux valeurs.
- **Certaines réponses sont écrites en plusieurs endroits du document.** Le LLM n'en lit parfois qu'un.

## Pour la suite

1. Garder le titre des tableaux dans les passages financiers.
2. Améliorer les consignes avec un agent, et garder des questions à part pour vérifier.
3. Tester un juge qui n'a pas besoin de la réponse attendue. Les 55 notes existent déjà.

## Refaire la mesure

Il faut [Ollama](https://ollama.com/) avec `ollama pull ministral-3:8b`, et l'agent installé.

```bash
uv run ragwright passages --corpus finance --essai 25
uv run ragwright repondre --modele ministral --corpus finance --essai 25
uv run ragwright repondre --modele claude --corpus finance --essai 25
uv run ragwright passages --corpus habitation --essai 8
uv run ragwright repondre --modele ministral --corpus habitation --essai 8
uv run ragwright repondre --modele claude --corpus habitation --essai 8
uv run ragwright bilan-reponses
uv run ragwright finale-reponses --corpus assurance-auto --essai 2
```

Une réponse ou une note déjà enregistrée n'est pas redemandée. La dernière commande ne refait pas le test final : elle montre son résultat. Claude peut écrire une réponse un peu différente d'une fois à l'autre.
