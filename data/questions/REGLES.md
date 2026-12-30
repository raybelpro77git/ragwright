# Règles de relecture des preuves

Une **preuve** est l'endroit d'un document qui suffit pour répondre à une question : une réponse, et les contextes sans lesquels elle serait trompeuse. Une seule preuve suffit pour répondre.

## Qui a fait quoi, pour les questions sur les médicaments

1. Le code a proposé des preuves pour chaque question (`src/ragwright/questions/proposer.py`).
2. Claude, une IA, a relu toutes les questions avec les règles ci-dessous, et a gardé ou corrigé chaque preuve : 229 preuves pour les 176 questions de `travail.jsonl` et `autre_marque.jsonl`, et 126 pour les 119 questions cachées.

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

## Les questions sur les PDF (V1)

Le fichier `pdf/propositions.jsonl` contient les questions écrites par Claude à partir des PDF. Elles sont en anglais, comme les documents, avec leur traduction et la réponse attendue. L'auteur accepte, corrige ou refuse chaque question avec `uv run ragwright valider-questions` : aucune ne sert à mesurer un découpage avant sa validation. Une question acceptée porte `"avis": "acceptée"` ; une question corrigée repasse devant lui.

Les règles 1 à 7 restent valables, et trois règles s'ajoutent. Elles ont été fixées le 29 décembre 2026, avant le premier découpage de ces PDF.

8. **L'en-tête d'un tableau est nécessaire** si, sans lui, on ne sait pas ce que veut dire la valeur demandée. « | 3 | 10 | μs | » ne dit pas que 10 est le maximum. « Raspberry Pi Pico WH … US$7.00 » se comprend seul.
9. **La question nomme toujours la carte ou la puce**, car plusieurs documents se ressemblent.
10. **Aucune question ne porte sur un schéma, une image ou une formule**, car l'extraction ne les lit pas ou les abîme.

### Correction faite après les premiers résultats

Le 30 décembre 2026, après les essais 1 à 14 sur les PDF, Claude a trouvé deux preuves oubliées, pour `p048` et `p060` : un passage lu donnait la bonne réponse, mais n'était pas accepté.

- Pour ne pas favoriser un essai, toutes les questions ratées des 14 essais ont été vérifiées, pas seulement celles du meilleur.
- L'auteur a dû accepter de nouveau ces deux questions.
- Les 14 essais ont été refaits avec les nouvelles preuves. Les fiches des anciens essais sont gardées.

## Les questions sur les rapports financiers (V2)

Le fichier `finance/propositions.jsonl` contient les questions de travail sur cinq rapports semestriels de 2026. Elles sont en français, comme les documents. Claude les écrit, et l'auteur les accepte, les corrige ou les refuse avec `uv run ragwright valider-questions --groupe finance`.

**Le hasard choisit l'endroit, puis Claude écrit la question** (échantillonnage stratifié) :

- Le code tire des tableaux et des textes dans chaque rapport (`src/ragwright/questions/tirer.py`, graine 2026). Sans tirage, on choisirait surtout des passages faciles.
- Chaque rapport donne autant de questions de travail que de questions cachées, avec autant de tableaux que de textes. Un même bloc ne sert pas aux deux lots.
- Si un endroit ne permet aucune question utile, le suivant le remplace. Il est noté ci-dessous.
- **Les 60 questions cachées seront écrites à la fin**, quand les quatre concurrents auront choisi leur réglage. Claude code aussi les règles et l'agent : s'il connaissait déjà ces questions, il pourrait les avantager sans le vouloir. Le tirage de leurs endroits, lui, ne changera pas.

Les règles 1 à 8 et 10 restent valables, et deux règles s'ajoutent. Elles ont été fixées le 30 décembre 2026, avant le premier découpage de ces rapports.

11. **La question nomme toujours l'entreprise et, si la réponse en dépend, la période.** Les cinq rapports ont les mêmes tableaux.
12. **Une réponse arrondie est acceptée si elle répond à la question.** « +11 % » et « +11,0 % » sont la même réponse.

Endroits remplacés :

| Rapport | Page | Raison |
|---|---|---|
| Legrand | 8 | Phrase qui annonce seulement un tableau |
| VINCI | 76 | Phrase type du rapport des commissaires aux comptes |
| Fnac Darty | 22 | Phrase type sur de nouvelles normes sans effet |

### Correction faite après le premier essai

Le 30 décembre 2026, après l'essai 1 sur ces rapports, Claude a relu les passages lus pour les 14 questions ratées. Deux d'entre elles avaient des preuves oubliées, `f026` et `f035` : un passage lu donnait déjà une bonne réponse.

- Trois preuves ont été ajoutées. Les questions n'ont pas changé.
- L'auteur a dû accepter de nouveau ces deux questions.
- L'essai a été refait avec les nouvelles preuves. La fiche de l'essai 1 est gardée.
- Cette correction a été faite avant d'écrire l'objectif et avant tout autre réglage.

### Correction faite après les cinq essais de la personne

Le même jour, Claude a relu toutes les questions ratées de ces cinq essais. Deux preuves étaient trop strictes, `f049` et `f057` : elles exigeaient le titre de la section, alors qu'une autre ligne du même tableau dit de quoi il s'agit.

- Pour `f057`, la ligne de total « Excédent Brut d'Exploitation Courant » suffit. Pour `f049`, la ligne « Goodwill constatés au cours de la période » suffit.
- L'auteur a dû accepter de nouveau ces deux questions.
- Tous les essais ont été refaits avec `uv run ragwright refaire --corpus finance`. Les anciennes fiches sont gardées.
- La personne avait déjà choisi son réglage, noté dans `essais/finance/choix.json`.
- Les échecs des autres concurrents seront relus de la même façon.

### Correction faite après les cinq essais des règles

Le même jour, Claude a relu toutes les questions ratées des deux essais ajoutés par les règles. Deux preuves étaient encore trop strictes, `f026` et `f027`.

- Pour `f026`, la preuve demandait une phrase très longue. La partie qui donne la perte de change suffit.
- Pour `f027`, elle demandait le titre « AiDASH ». La phrase suivante, qui nomme AiDASH, suffit.
- Seul l'essai avec des passages de 128 tokens change : 50 questions trouvées au lieu de 48. Le choix des règles reste le même.
- L'auteur a dû accepter de nouveau ces deux questions, et tous les essais ont été refaits.

## Les questions cachées

Le dossier `cachees/` sert une seule fois, à la fin de la V1, pour juger l'agent.

- L'agent ne doit jamais lire ce dossier.
- Aucun réglage ne doit être fait à partir de ses questions ou de ses résultats.
- `questions.jsonl` porte sur 190 autres RCP, sans aucun médicament commun avec le jeu de travail.
- `pdf.jsonl` contient 40 questions sur 5 autres PDF Raspberry Pi. Ces PDF ont été ouverts le 30 décembre 2026, une fois le code des tableaux terminé.
- Les règles ont été appliquées telles quelles, sans être modifiées après lecture de ces questions.

### Les questions cachées sur les rapports financiers

Le fichier `finance.jsonl` contient 60 questions sur les cinq mêmes rapports. Claude les a écrites le 30 décembre 2026, une fois les choix des quatre concurrents enregistrés.

- Les endroits viennent du même tirage que les questions de travail (graine 2026), avec le même nombre de tableaux et de textes par rapport.
- **Le hasard a aussi choisi la formulation**, avant que Claude lise les passages : 31 questions reprennent les mots du document et 29 utilisent d'autres mots, comme dans les questions de travail. L'agent a choisi BM25, qui aime les mots exacts : Claude ne devait pas pouvoir l'avantager ni le pénaliser.
- Claude a cherché les autres endroits qui donnent la même réponse, et les a ajoutés comme preuves.

Endroits remplacés :

| Rapport | Page | Raison |
|---|---|---|
| Schneider Electric | 28 | Tableau des signatures des commissaires aux comptes |
| VINCI | 13 | Phrase déjà utilisée comme preuve d'une question de travail |
| Fnac Darty | 55 | Phrase type du rapport des commissaires aux comptes |

Correction faite après la mesure finale :

Claude a relu tous les échecs des quatre concurrents. Trois preuves avaient été oubliées : `fc013`, `fc019` et `fc025`. Dans les trois cas, seule la recette fixe avait lu le bon passage. L'auteur a dû accepter de nouveau ces questions. La décision suit le premier résultat, comme prévu dans `docs/plan-comparaison.md`.

**Limites :**

- Les documents sont les mêmes que pour les questions de travail. Le résultat ne dit rien d'autres rapports.
- Claude a lu ces questions pour placer leurs preuves, et il aide aussi à écrire le projet. Elles sont cachées à l'agent, pas à ceux qui l'ont construit.
- Les PDF cachés ressemblent aux PDF de travail : même éditeur, mêmes gabarits, et parfois les mêmes phrases. Un bon résultat ne prouve rien pour des documents très différents.

## Les fichiers

| Fichier | Contenu |
|---|---|
| `sources/` | Questions du projet rag-medicaments, avec leurs extraits d'origine |
| `travail.jsonl` | 152 questions pour comparer les découpages |
| `autre_marque.jsonl` | 24 questions qui citent une autre marque que celle du document : leur échec ne vient pas du découpage |
| `cachees/source.jsonl` | Questions de lecture du projet rag-medicaments, avec leurs extraits d'origine |
| `cachees/questions.jsonl` | Les 119 questions cachées sur les RCP, avec leurs preuves |
| `cachees/pdf.jsonl` | Les 40 questions cachées sur les PDF, avec leurs preuves |
| `cachees/finance.jsonl` | Les 60 questions cachées sur les rapports financiers, avec leurs preuves |
| `pdf/propositions.jsonl` | 80 questions sur les PDF de travail, toutes acceptées par l'auteur |
| `finance/propositions.jsonl` | 60 questions de travail sur les rapports financiers, toutes acceptées par l'auteur |

Chaque preuve garde l'empreinte de son document. Si le texte change, le chargement est refusé.
