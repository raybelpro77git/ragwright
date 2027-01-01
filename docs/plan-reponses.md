# Répondre et juger

Écrit le 1er janvier 2027, avant la première réponse.

## Pourquoi

Jusqu'ici, ragwright mesure si la recherche trouve la preuve. La V5 ajoute la fin du RAG : un LLM répond avec les passages trouvés et cite sa source, puis un autre note sa réponse. Elle doit dire si une mauvaise réponse vient de la recherche ou du LLM, et combien de tokens il faut lui donner à lire.

## Deux nouveaux agents

Ils n'ont aucun outil et ne choisissent pas l'étape suivante : le code les enchaîne.

| | Agent répondeur | Agent juge |
|---|---|---|
| **Ce qu'il reçoit** | La question et les passages numérotés | La question, la réponse attendue, la réponse à noter et les passages cités |
| **Ce qu'il renvoie** | Sa réponse, les passages cités, ou « je ne trouve pas » | Un verdict, et si la réponse est appuyée par ses sources |
| **Modèle** | Ministral 3 8B sur l'ordinateur, comparé à Claude Sonnet 5.6 | Claude Sonnet 5.6 |
| **Ce qu'il ne voit jamais** | La réponse attendue | Le nom du modèle qui a répondu |

Le verdict est « juste », « incomplète », « fausse » ou « ne trouve pas ». Seule une réponse juste compte comme réussie.

## Les étapes

| Étape | Ce qu'on construit |
|---|---|
| V5.1 | **Répondre :** les deux modèles répondent avec 1 000 tokens lus |
| V5.2 | **Juger :** une personne note des réponses, puis on vérifie que le juge note comme elle |
| V5.3 | **Le nombre de tokens lus :** 500, 1 000, 2 000 ou 4 000, avec Ministral |
| V5.4 | **Montrer :** la réponse, sa source, sa note et l'origine de l'erreur dans l'interface, et une page pour poser sa question. Une question libre n'a pas de réponse attendue, et le juge n'a pas été testé sans elle : la page montre donc seulement la source et ce que le code vérifie |

## Les questions

| Jeu | Questions | Recherche | Preuve trouvée à 1 000 tokens |
|---|---|---|---|
| Contrat d'habitation | 30 | Essai 8 | 23 |
| Rapports financiers | 60 | Essai 25 | 55 |
| Questions sans réponse, à créer | 20 | Les mêmes | Aucune |

Les questions sans réponse sont plausibles, mais le document n'y répond pas. Elles montrent si le modèle invente. Une personne les valide.

## Les objectifs

1. **Réponses :** au moins 71 justes sur les 78 questions où la preuve est lue, pour l'un des deux modèles.
2. **Inventions :** « je ne trouve pas » pour au moins 18 des 20 questions sans réponse, pour ce même modèle.
3. **Citations :** parmi ses réponses justes avec la preuve lue, 95 % citent un passage qui contient la preuve.
4. **Juge :** d'accord avec une personne sur au moins 36 réponses sur 40, et il repère au moins 4 mauvaises réponses sur 5.
5. **Tokens lus :** on garde le plus petit nombre qui perd au maximum 2 réponses justes sur 90 par rapport au meilleur.

**Pronostic avant la mesure :** Claude répondra mieux que Ministral, parce que son modèle est plus puissant. Avant les notes du juge sur toutes les réponses : 87 réponses justes sur 90 pour Claude, 84 pour Ministral. Pour le nombre de tokens lus : 2 000 sera le meilleur choix.

**Ajouté le 1er janvier 2027, après les résultats de Ministral :** la même mesure avec Claude et 4 000 tokens. Presque tous ses échecs viennent de la recherche, donc plus de texte pourrait l'aider. Cet essai est une exploration : il ne change ni les objectifs ni leur résultat.

## Vérifier le juge

Une personne note 55 réponses avec la même grille, sans voir la note du juge ni le nom du modèle : 15 pour régler la consigne du juge, puis 40 pour le vérifier, sans plus rien changer.

Le code tire ces réponses au sort, avec autant de réponses de chaque modèle que possible. Une question n'apparaît qu'une fois.

**Changé le 1er janvier 2027, après les réponses et avant la première note.** Le plan prévoyait de prendre la moitié des réponses parmi les questions sans preuve lue. Mais les deux modèles y disent presque toujours « je ne trouve pas », et le code sait déjà vérifier cela : le juge n'aurait rien eu à juger. Ils se trompent aussi trop rarement pour trouver 10 mauvaises réponses sur 40. Le tirage change donc :

- une réponse « je ne trouve pas » est classée par le code, pas par le juge ;
- les réponses que le code trouve suspectes sont prises d'abord : un nombre attendu manque, ou aucune source citée ne contient la preuve ;
- 4 réponses sur 15, puis 10 sur 40, sont **abîmées exprès** par le code : une autre année, ou un autre nombre du même passage. La personne sait qu'il y en a, mais pas lesquelles.

Être « d'accord » veut dire que les deux trouvent la réponse juste, ou que les deux ne la trouvent pas juste, car seule une réponse juste compte comme réussie. Le même verdict exact est donné à part.

**Après le lot de réglage :** le juge et la personne étaient d'accord sur 14 réponses sur 15. Le seul désaccord venait de la grille, qui ne disait pas quoi faire quand la réponse attendue contient plus que la question. La personne a choisi la règle : c'est la question qui dit ce qui est essentiel. La grille et la consigne ne changent plus ensuite.

**Résultat de la vérification :** 39 accords sur 40, et 12 mauvaises réponses repérées sur 12. L'objectif est atteint. Dans le seul désaccord, une réponse abîmée, c'est la personne qui n'avait pas vu l'année changée.

Les objectifs du juge ne changent pas. Ses erreurs sur les vraies réponses et sur les réponses abîmées seront données séparément : une erreur fabriquée peut être plus facile à voir. Si le juge rate son objectif, ses notes ne servent pas à comparer.

## Le test final

**Écrit le 1er janvier 2027, avant la mesure.** Le contrat d'assurance auto n'a servi à régler ni les réponses, ni le juge, ni le nombre de tokens. On mesure une seule fois si le système marche sur ce document nouveau.

| | Choix |
|---|---|
| Questions | 10 de travail et 10 cachées, données séparément |
| Recherche | Essai 2, le meilleur du projet : 9 preuves trouvées sur 10 |
| Mesures | Ministral avec 1 000 tokens, Claude avec 1 000 tokens, Claude avec 4 000 tokens |
| Notes | Le même juge, avec la même grille |

**Objectif :** avec 1 000 tokens, au moins un des deux modèles fait au maximum 2 erreurs quand la preuve est lue.

**Pronostic :** 17 réponses justes sur 20 pour Ministral, et 20 sur 20 pour Claude avec 1 000 et 4 000 tokens, si la recherche trouve les preuves.

**Résultat :** l'objectif est atteint. Ministral donne 19 réponses justes sur 20, et Claude 20 sur 20 avec 1 000 et 4 000 tokens. Aucun des deux ne se trompe quand la preuve est lue.

- Seuls les totaux sont affichés et enregistrés dans le bilan. L'agent n'a jamais accès aux questions cachées.
- Le résultat est gardé, même mauvais. Rien n'est réglé ensuite avec ces questions.
- 20 questions, c'est peu : une seule change le résultat de 5 points. Ce test peut montrer un gros problème, pas départager deux réglages proches.
- Il ne mesure pas les inventions : ce contrat n'a pas de questions sans réponse.
- Les 10 questions de travail sont un peu moins neutres : elles ont servi à choisir l'essai 2.

## Les règles

- **Un seul réglage change à la fois.** Les deux modèles lisent les mêmes passages.
- **Ministral reste sur l'ordinateur.** Claude reçoit des passages : l'accord est demandé à chaque fois.
- **Un passage trop long est coupé à la fin d'une ligne ou d'une phrase,** jamais au milieu d'un nombre.
- **Une réponse déjà obtenue est gardée,** tant que la consigne et les passages ne changent pas.
- **Les questions cachées du contrat auto servent une seule fois,** à la fin.

## Les limites connues d'avance

- Les questions ont déjà servi à régler la recherche : les résultats seront un peu trop bons.
- Une partie des questions et des réponses attendues a été écrite avec Claude, ce qui peut l'avantager.
- Le juge est le même modèle qu'un des répondeurs. Son accord avec la personne est donc donné séparément pour chacun.
- 40 notes par une seule personne donnent une idée du juge, pas une preuve.
- On ne peut pas prouver à 100 % qu'un long document ne répond pas à une question.
