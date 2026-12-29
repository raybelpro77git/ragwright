# Règles de relecture des preuves

Une **preuve** est l'endroit d'un document qui suffit pour répondre à une question : une réponse, et les contextes sans lesquels elle serait trompeuse. Une seule preuve suffit pour répondre.

## Qui a fait quoi

1. Le code a proposé 254 preuves pour 176 questions (`src/ragwright/questions/proposer.py`).
2. Claude, une IA, a relu toutes les questions avec les règles ci-dessous, et a gardé ou corrigé chaque preuve. Il en reste 229.
3. Rayan a validé cette organisation, mais n'a pas contrôlé les preuves.

**Limite :** aucune personne, et aucun professionnel de santé, n'a vérifié ces preuves. Elles servent à comparer des découpages, pas à donner un conseil médical.

## Les règles

Elles ont été fixées le 29 décembre 2026, avant le premier découpage.

1. **La réponse répond à la question.** Citer le bon médicament ne suffit pas. Si la recommandation est dans la phrase suivante, c'est elle que l'on garde.
2. **Un contexte est nécessaire** si, sans lui, on ne sait plus de quoi ou de qui parle la réponse. Le nom du document est toujours connu.
3. **Un titre que la question ne demande pas n'est pas nécessaire.** « Combien de comprimés au maximum ? » ne précise pas de maladie : le titre de la maladie n'est pas exigé.
4. **Deux avis qui se nuancent vont ensemble.** Si le document dit « pas d'effet », puis « cependant, des cas ont été signalés », il faut les deux.
5. **Une liste a besoin de son annonce.** « - lithiase calcique » exige « contre-indiqué dans les cas suivants : » ou, s'il n'y a pas d'annonce, le titre « 4.3 Contre-indications ».
6. **Le conseil final passe avant les données.** Si des études sont rassurantes mais que le document conseille d'éviter, la réponse est le conseil.
7. **Toutes les bonnes réponses repérées sont acceptées**, même dans une autre section ou un autre document.

## Les fichiers

| Fichier | Contenu |
|---|---|
| `sources/` | Questions du projet rag-medicaments, avec leurs extraits d'origine |
| `travail.jsonl` | 152 questions pour comparer les découpages |
| `autre_marque.jsonl` | 24 questions qui citent une autre marque que celle du document : leur échec ne vient pas du découpage |

Chaque preuve garde l'empreinte de son document. Si le texte change, le chargement est refusé.
