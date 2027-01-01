# ragwright

Aide un ingénieur IA à construire un RAG (un système qui cherche dans des documents avant de répondre), étape par étape, avec des choix mesurés.

> **ragwright fonctionne maintenant sur ton propre PDF.** Il t'aide à créer des questions, compare des découpages et des recherches, puis un agent explique chaque échec et propose l'essai suivant. Un LLM répond ensuite avec les passages trouvés, et un agent juge dit si l'erreur vient de la recherche ou du LLM. Testé sur des notices de médicaments, des PDF techniques, des rapports financiers et deux contrats d'assurance.

## L'interface

Elle sert à comprendre un résultat, puis à essayer autre chose, sans ouvrir le terminal.

Les trois premiers écrans montrent où chaque question réussit ou échoue, et le quatrième juge les réponses. Les écrans 2 et 3 suivent la même question sur un contrat d'assurance, raccourcie ici :

> « Je loue l'appartement où j'habite : quelle formule dois-je prendre pour que les blessures physiques soient couvertes ? »

### 1. Résultats : quel essai est le meilleur ?

![Écran Résultats : six essais comparés, avec le nombre de questions trouvées et les causes d'échec](docs/images/resultats.png)

Chaque ligne est un essai, avec ce qui a changé. L'agent garde l'essai 4 : il trouve 20 questions sur 30, mais l'objectif était 23. Les colonnes de droite disent pourquoi les autres échouent. Le plus souvent, le passage a perdu son titre.

### 2. Questions : que s'est-il passé ?

![Écran Questions : les passages lus, le bon passage non lu, et la page du PDF surlignée](docs/images/questions.png)

La réponse est en jaune, et ce qu'il faut pour la comprendre est en bleu. Le bon passage est complet, mais il est 5e : il faudrait lire 1 085 tokens, et la limite est 1 000.

### 3. Architecture : à quelle étape ?

![Écran Architecture : le schéma du RAG, avec la place du bon passage à chaque étape](docs/images/architecture.png)

Le découpage a bien marché. harrier, qui cherche par le sens, place le bon passage 13e. Qwen le relit et le remonte 5e, mais cela ne suffit pas. **C'est donc la recherche qu'il faut améliorer pour cette question.**

Le schéma change selon les réglages de l'essai, et le mode pas à pas explique chaque étape.

Avec cette interface, une personne a trouvé la bonne cause de 8 échecs sur 10, en 4 minutes au plus. C'est un petit test, fait par quelqu'un qui connaît le projet : voir le [rapport](docs/rapport-interface.md).

*Dans l'image du deuxième écran, la page du contrat est floutée, sauf autour de la réponse. L'interface la montre en entier.*

### 4. Réponses : qui s'est trompé, la recherche ou le LLM ?

![Écran Réponses : les modèles comparés selon le texte lu, la cause des erreurs, et une réponse fausse avec l'avis du juge](docs/images/reponses.png)

Ministral 3 8B répond 175 millions au lieu de 167 : il a lu la bonne ligne du tableau, mais la colonne « Variation ». La preuve était devant lui, donc l'erreur vient du LLM, pas de la recherche.

L'écran **Poser une question** répond à une question libre, avec Ministral sur ton ordinateur ou avec Claude. Il montre la source et deux vérifications du code, mais prévient que personne n'a vérifié la réponse. Voir le [rapport](docs/rapport-reponses.md).

### 5. Projets : préparer ton propre PDF

![Écran Projets : les six étapes d'un nouveau document, arrêtées à la demande d'accord](docs/images/projets.png)

Dépose un PDF et suis six étapes, jusqu'au premier essai. Le PDF est lu sur ton ordinateur. Ensuite, un workflow agentique crée les questions avec le modèle Claude Sonnet 5.6. ragwright n'envoie aucun passage avant ton accord, demandé pour chaque document.

### 6. Nouvel essai : changer un réglage

![Écran Nouvel essai : tous les réglages, et le résultat comparé à l'essai de départ](docs/images/nouvel-essai.png)

Pars d'un essai, change un réglage et lance. La page montre les questions gagnées et perdues, et dit si l'écart peut venir du hasard. Ici, écrire les titres devant chaque passage répare une question.

### 7. Modèles : en essayer un autre

![Écran Modèles : la licence, la taille et la place sur la carte graphique, avant le téléchargement](docs/images/modeles.png)

Colle le nom d'un modèle de Hugging Face qui cherche par le sens. Tu vois sa licence et sa taille avant de le télécharger. ragwright refuse un modèle qui demande d'exécuter son propre code.

Ces actions passent par le même code que le terminal : un même essai a donné exactement le même résultat des deux façons. Voir le [rapport](docs/rapport-actions.md).

## Le workflow agentique

**Trois agents spécialisés créent les questions de test.** Le code les enchaîne dans un ordre fixe, vérifie chaque réponse, puis une personne décide. Un quatrième agent se sert ensuite de ces questions pour améliorer les réglages. Deux autres répondent aux questions et jugent les réponses. Chacun est un appel à un modèle, avec sa propre consigne. C'est Claude Sonnet 5.6, sauf pour le répondeur, qui peut aussi être Ministral 3 8B :

| Agent | Ce qu'il reçoit | Ce qu'il renvoie | Ce que fait le code |
|---|---|---|---|
| **Agent rédacteur** | Un extrait et un endroit tiré au sort | Une question, sa réponse et la ligne qui répond | Vérifie que la réponse est bien à cet endroit |
| **Agent chercheur** | La question et des passages proches | Les autres lignes qui répondent | Les ajoute à la question |
| **Agent relecteur** | La question, sans la réponse | Sa propre réponse | Affiche un doute s'il n'est pas d'accord |
| **Agent de réglage** | Les échecs d'un essai | Une explication et l'essai suivant | Vérifie la proposition, puis lance l'essai |
| **Agent répondeur** | La question et les passages trouvés | Ses sources, puis sa réponse ou « je ne trouve pas » | Vérifie que les sources existent |
| **Agent juge** | La réponse, la réponse attendue et les sources | Juste, incomplète ou fausse, et si les sources le disent | Range l'erreur : recherche ou LLM |

Seul l'agent de réglage a une part d'autonomie : il choisit l'essai suivant et peut s'arrêter. Les autres ne choisissent pas l'étape suivante. Dans la suite, « l'agent » désigne l'agent de réglage.

Ces agents n'ont **aucun outil** : ils ne peuvent ni ouvrir un fichier, ni lancer une commande. Pour les questions, ils indiquent les numéros des lignes qui répondent, et le code retrouve le texte exact. Leur réponse a toujours une forme imposée, vérifiée avec Pydantic. Les appels à Claude passent par le [Claude Agent SDK](https://github.com/anthropics/claude-agent-sdk-python), la bibliothèque de Claude Code, avec ses outils désactivés. Ceux à Ministral passent par [Ollama](https://ollama.com/), sur l'ordinateur.

## Résultats

**Sur deux types de documents très différents, couper à chaque titre donne le meilleur résultat.**

| Stratégie, meilleur réglage | 100 notices de médicaments (152 questions) | 7 PDF techniques (80 questions) |
|---|---|---|
| Taille fixe | 103 trouvées | 42 trouvées |
| Récursif | 114 | 56 |
| **Par titres** | **129** | **72** |

Sur les PDF, la stratégie par titres a eu plus d'essais que les autres. Avec les mêmes réglages, à 512 tokens, elle reste loin devant : 66, contre 52 pour le récursif et 37 pour la taille fixe.

Deux autres leçons :

- **Les tableaux :** recopier leur en-tête quand ils sont coupés garde toutes les réponses compréhensibles, mais le gain de score peut venir du hasard.
- **La limite du découpage :** avec le réglage retenu, toutes les réponses sont entières. Quand une question échoue encore, c'est à cause de la recherche : elle place d'autres passages avant le bon, qui n'est donc pas lu à temps.

**Pour la recherche, un reranker aide probablement, mais pas la recherche par mots exacts.**

| Recherche, avec le même découpage | Questions trouvées sur 232 |
|---|---|
| Par le sens (harrier) | 201 |
| Par le sens et par les mots (BM25) | 194 |
| **Par le sens, puis 50 passages relus par Qwen** | **210** |

L'objectif était 211, et le gain n'est pas encore certain : il reste à le vérifier sur des questions jamais utilisées.

**L'agent explique bien les échecs, mais ne bat pas nettement des règles simples.**

Quatre concurrents ont réglé le même RAG sur cinq rapports financiers. Ils ont ensuite été comparés sur 60 questions cachées, écrites après leurs choix :

| Concurrent | Questions trouvées sur 60 |
|---|---|
| Recette fixe, sans aucun choix | 43 |
| Règles écrites, sans LLM | 49 |
| Personne | 50 |
| **Agent** | **50** |

Une question d'écart avec les règles, c'est trop peu pour conclure. Une personne a aussi jugé 10 explications de l'agent, tirées au sort : les 10 sont justes. Il en fallait 8 pour dire que l'agent est utile.

**Sur un document jamais vu, tout le parcours fonctionne, mais l'agent ne fait pas mieux que la recette fixe.**

Le document est un contrat d'assurance de 64 pages. Le workflow agentique a créé 60 questions, et une personne en a accepté 55 sans correction. Sur les 30 questions cachées, la recette et l'agent en trouvent 24 chacun. Les 6 échecs de la recette ont la même cause : le passage a perdu son titre.

Une question fausse avait pourtant passé tous les contrôles, à cause d'un tableau mal lu. Il faut donc toujours comparer avec l'image de la page.

**Un bon LLM est surtout limité par la recherche. Un petit LLM se trompe aussi dans les tableaux.**

Deux modèles ont répondu à 90 questions et à 20 questions sans réponse possible, avec les mêmes passages :

| Avec 1 000 tokens lus | Ministral 3 8B | Claude Sonnet 5.6 |
|---|---|---|
| **Réponses justes sur 90** | **75** | **81** |
| Erreurs du LLM | 8 | 1 |
| Erreurs de la recherche | 7 | 8 |
| « Je ne trouve pas » sur les 20 questions sans réponse | 19 | 20 |

- **Plus de texte n'aide pas tout le monde.** Avec 4 000 tokens, Claude passe à 87, mais Ministral descend à 71 et invente plus souvent.
- **L'agent juge est fiable sur ces questions :** il est d'accord avec une personne sur 39 réponses sur 40.
- **Sur un contrat qui n'avait rien réglé,** mesuré une seule fois, Ministral donne 19 réponses justes sur 20 et Claude 20. C'est un petit test.

Tous les essais, les limites et les erreurs corrigées sont dans les rapports : [V0](docs/rapport-v0.md) (notices), [V1](docs/rapport-v1.md) (PDF), [V1.5](docs/rapport-recherche.md) (recherche), [V2](docs/rapport-v2.md) (agent) et [V2.1](docs/rapport-questions.md) (questions d'un nouveau document). La [V2.2](docs/rapport-titres.md) retrouve les niveaux de titres d'un PDF : utile pour comprendre les échecs, mais sans gain net sur des questions neuves. La [V2.3](docs/rapport-parent.md) lit aussi ce qui entoure le passage trouvé : elle répare des réponses coupées, mais n'en trouve pas plus au total avec 1 000 tokens lus. La [V3](docs/rapport-interface.md) est l'interface, et la [V4](docs/rapport-actions.md) permet d'essayer depuis la page. La [V5](docs/rapport-reponses.md) fait répondre un LLM et juge ses réponses. Un essai plus court compare [trois consignes pour le reranker](docs/rapport-consignes.md).

## Premier bloc : le chunking

Avant de chercher dans un document, un RAG le découpe en passages : c'est le *chunking*. Un mauvais découpage peut couper une réponse en deux, ou séparer une valeur de l'en-tête qui dit si c'est un minimum ou un maximum.

ragwright doit aider à choisir ce découpage :

1. essayer plusieurs découpages sur les documents de l'utilisateur ;
2. mesurer chacun avec des questions dont la réponse est connue ;
3. expliquer pourquoi chaque question réussit ou échoue ;
4. proposer l'essai suivant, que l'utilisateur accepte ou refuse.

Les quatre points fonctionnent. L'agent peut demander un accord avant chaque essai, ou avancer seul avec un nombre d'essais limité.

## Versions prévues

- [x] **V0 :** lire, découper, contrôler et mesurer, sans agent
- [x] **V1 :** les PDF techniques avec des tableaux
- [x] **Avant la V2 :** lire d'autres mises en page avec [Docling](https://github.com/docling-project/docling), en réparant ses tableaux et ses titres
- [x] **V1.5 :** la recherche par mots exacts (BM25) et le reclassement des passages
- [x] **V2 :** un agent qui comprend les échecs et propose les essais
- [x] **V2.1 :** un workflow agentique pour créer les questions d'un nouveau document
- [x] **V2.2 :** retrouver les niveaux de titres d'un PDF, et ajouter ses propres questions
- [x] **V2.3 :** lire aussi ce qui entoure le passage trouvé
- [x] **V3 :** une interface pour suivre les résultats
  - [x] **V3.1 :** comparer les essais
  - [x] **V3.2 :** comprendre l'échec d'une question, avec la page du PDF
  - [x] **V3.3 :** suivre une question étape par étape dans le schéma du RAG
- [x] **V4 :** agir depuis l'interface
  - [x] **V4.1 :** changer un réglage et lancer un essai
  - [x] **V4.2 :** ajouter un modèle d'embeddings de Hugging Face et le comparer
  - [x] **V4.3 :** déposer un PDF, créer ses questions et lancer un premier essai
- [x] **Avant la V5 :** le MRR et la place de la preuve dans les résultats
- [x] **V5 :** un LLM qui répond, et un autre qui juge
  - [x] **V5.1 :** répondre avec les passages trouvés, en citant ses sources
  - [x] **V5.2 :** juger les réponses, et vérifier le juge avec une personne
  - [x] **V5.3 :** choisir le nombre de tokens lus
  - [x] **V5.4 :** voir les réponses et poser une question dans l'interface
- [ ] **V6 :** un agent qui essaie de nouvelles stratégies, comme améliorer les consignes des modèles ou reformuler la question, avec des questions gardées à part contre le surapprentissage
- [ ] **V7 :** un serveur MCP, pour utiliser ragwright depuis un assistant

En V2, quatre concurrents ont cherché le meilleur réglage, sur les mêmes documents et en 5 essais au maximum :

- une recette fixe, en un seul essai ;
- des règles écrites, sans LLM ;
- une personne, qui dit avec ses mots ce qu'il faut essayer ;
- l'agent, qui lit les échecs, propose un essai et explique pourquoi.

L'agent devait faire mieux que la recette et les règles, ou aussi bien en expliquant correctement les échecs. Comme la personne, il a lu les questions de travail, mais jamais les questions cachées.

## Comment un essai est mesuré

1. **Contrôler :** l'essai s'arrête si du texte est perdu ou si un passage est trop long.
2. **Chercher :** le modèle `harrier-oss-v1-0.6b` classe tous les passages pour chaque question. Un essai peut y ajouter BM25 ou un reranker.
3. **Mesurer :** une question est trouvée si la réponse, avec les titres ou l'en-tête nécessaires pour la comprendre, est dans les 1 000 premiers tokens lus.
4. **Expliquer :** sinon, la réponse a été coupée, a perdu son titre ou est classée trop loin.
5. **Enregistrer :** réglages, versions et résultats vont dans `essais/`, et une fiche n'est jamais modifiée.

La mesure principale est le nombre de questions trouvées avec 1 000 tokens lus, appelé aussi *hit rate*. L'interface montre deux mesures en plus :

| Mesure | Ce qu'elle dit |
|---|---|
| **MRR** | La place de la preuve : 1 pour le premier passage, 0,5 pour le deuxième, 0 si elle est absente |
| **1, 3 et 5 premiers passages** | Combien de questions ont leur preuve dans ces passages |

Le MRR départage deux essais à égalité. Mais il monte aussi quand les passages sont plus longs : sur l'assurance habitation, l'essai 10 a un meilleur MRR que l'essai 8 (0,86 contre 0,74), et trouve pourtant une question de moins. Il sert donc seulement à comparer des textes lus de même taille.

Une stratégie n'est déclarée meilleure que si elle arrive première dans au moins 90 % des tirages au sort des questions (*bootstrap*).

| Commande | Rôle |
|---|---|
| `uv run ragwright extraire` | Lire les PDF : textes, titres et tableaux |
| `uv run ragwright lire mon-document.pdf` | Lire ton propre PDF avec Docling et comparer 20 pages avec leur texte |
| `uv run ragwright controler-extraction` | Comparer 20 pages de PDF avec leur texte |
| `uv run ragwright valider-questions` | Accepter, corriger ou refuser les nouvelles questions sur les PDF |
| `uv run ragwright verifier` | Refaire un score connu, 36 sur 40, pour vérifier la mesure |
| `uv run ragwright essai titres --raison "..."` | Lancer un essai |
| `uv run ragwright grille` | Lancer les essais du plan qui manquent |
| `uv run ragwright recherche` | Comparer les recherches sur tous les documents, puis appliquer la règle de décision |
| `uv run ragwright recalculer` | Refaire les résultats d'une autre façon et montrer les désaccords |
| `uv run ragwright comparer 20 22` | Comparer deux essais, question par question |
| `uv run ragwright interface` | Comparer les essais, comprendre chaque question, la suivre dans le schéma du RAG, lancer un nouvel essai, ajouter un modèle et préparer un nouveau PDF |
| `uv run ragwright carte` | Voir chaque question, dans chaque essai |
| `uv run ragwright objectif ...` | Écrire l'objectif, une seule fois, avant de voir d'autres résultats |
| `uv run ragwright agent --corpus finance` | Laisser l'agent proposer des essais, avec ton accord à chaque fois |
| `uv run ragwright regles --corpus finance` | Laisser les règles écrites choisir des essais |
| `uv run ragwright finale` | Comparer les concurrents sur les questions cachées |
| `uv run ragwright juger` | Juger 10 explications de l'agent, tirées au sort |
| `uv run ragwright oublis --groupe finance` | Tester la recherche de preuves oubliées |
| `uv run ragwright niveaux --corpus habitation` | Comparer deux façons de trouver les niveaux de titres |
| `uv run ragwright parent --corpus finance habitation` | Essayer de lire aussi ce qui entoure les passages trouvés |
| `uv run ragwright juger-oublis` | Juger 10 nouveaux endroits, tirés au sort |
| `uv run ragwright consignes` | Comparer trois consignes pour le reranker Qwen |
| `uv run ragwright passages --corpus finance --essai 25` | Préparer ce que le LLM lira, avec la recherche d'un essai |
| `uv run ragwright repondre --modele ministral --corpus finance --essai 25` | Faire répondre Ministral ou Claude |
| `uv run ragwright pieges --corpus finance` | Écrire des questions sans réponse, à valider avec `valider-pieges` |
| `uv run ragwright noter --lot verification` | Noter des réponses sans savoir qui les a écrites |
| `uv run ragwright juger-reponses --lot verification` | Comparer l'agent juge avec tes notes |
| `uv run ragwright bilan-reponses` | Noter toutes les réponses et dire qui s'est trompé |
| `uv run ragwright finale-reponses --corpus assurance-auto --essai 2` | Mesurer les réponses une seule fois, avec les questions cachées |

Les commandes `essai`, `grille`, `recalculer`, `comparer` et `carte` utilisent les notices de médicaments. Ajoute `--corpus pdf` pour utiliser les PDF techniques, `--corpus finance` pour les rapports financiers, ou le nom de ton projet.

## L'utiliser sur ton propre PDF

Il faut installer Docling et l'agent (voir [Installation](#installation)). Des passages du document sont envoyés au modèle Claude Sonnet 5.6, chez Anthropic : n'utilise pas de document confidentiel.

**Dans l'interface :** ouvre l'onglet « Projets », dépose un PDF et suis les étapes, jusqu'au premier essai et à l'objectif. Aucun passage n'est envoyé au modèle avant ton accord, demandé pour chaque document. Compte environ une minute par question à valider.

**Dans le terminal :**

1. **Lire le PDF :** `uv run ragwright creer-projet contrat --pdf contrat.pdf --titre "Mon contrat"`
2. **Écrire les questions :** `uv run ragwright proposer --projet contrat`
3. **Les valider dans le navigateur :** `uv run ragwright valider --projet contrat`. Compte environ une heure pour 60 questions.
4. **Mesurer un premier réglage :** `uv run ragwright essai titres --taille 512 --tableaux entetes_repetes --reranker qwen --corpus contrat --raison "Recette fixe"`
5. **Écrire l'objectif :** `uv run ragwright objectif --corpus contrat --trouvees 23 --essais 5 --raison "..."`. Choisis le nombre d'après ton premier résultat.
6. **Lancer l'agent :** `uv run ragwright agent --corpus contrat --mode auto`
7. **Comparer sur les questions cachées, une seule fois :** `uv run ragwright finale --corpus contrat`

Tu peux aussi écrire tes propres questions, avec le PDF à côté : `uv run ragwright ajouter --projet contrat`, puis `uv run ragwright valider --projet contrat --miennes`.

Tout est enregistré dans `projets/contrat/`.

## Limites

- **Les réponses attendues des notices** ont été relues par une IA, sans contrôle humain ni médical.
- **Les questions sur les PDF** ont été écrites par une IA, puis relues une par une par une personne.
- **Le lecteur des essais** a été réglé pour des fiches techniques Raspberry Pi.
- **Le lecteur général** (`lire`) a été testé sur 5 articles scientifiques et 3 rapports. Il ne lit ni les schémas ni les images, et abîme les formules. Dans un document mis en page comme un magazine, il se trompe encore sur des titres.
- **Sur un nouveau PDF,** les niveaux de titres sont souvent perdus, et des colonnes de tableau peuvent être fusionnées. La comparaison de l'agent avec la recette, sur des questions cachées, n'a été faite que sur un seul nouveau document.
- **Une réponse à une question libre** n'est jugée par personne : compare-la toujours avec sa source.

## Projets proches

Comparer des découpages automatiquement n'est pas une idée nouvelle. Ces projets le font déjà :

- [chunklab](https://github.com/Ludovico-Chieffallo/chunklab) dit si l'écart entre deux découpages est réel ou peut venir du hasard. ragwright reprend son seuil de 90 %.
- [Adaptive Chunking](https://github.com/ekimetrics/adaptive-chunking) choisit un découpage par document, sans utiliser de questions. Trois contrôles de ragwright viennent de ses idées.
- [AutoChunks](https://github.com/s8ilabs/AutoChunks) compare une quinzaine de découpages et garde le mieux noté.
- [Agentic AutoRAG](https://github.com/Agentic-Systems-Lab/Agentic-AutoRAG) confie à des agents l'analyse des échecs et le choix du réglage suivant, pour le découpage, la recherche et la réponse. C'est le projet le plus proche de la V2.

ragwright vise autre chose : expliquer chaque échec, laisser la décision à l'utilisateur et garder la mémoire de ce qui a été appris.

## Installation

Il faut [uv](https://docs.astral.sh/uv/), qui installe Python 3.12 si besoin.

```bash
git clone https://github.com/raybelpro77git/ragwright.git
cd ragwright
uv sync
uv run pytest
```

Pour lire tes propres PDF avec la commande `lire`, ajoute Docling :

```bash
uv sync --extra docling
```

La première lecture télécharge environ 500 Mo de modèles.

Pour utiliser l'agent, ajoute ses outils. Il utilise ton abonnement Claude, ou l'API avec l'option `--api` :

```bash
uv sync --extra docling --extra agent
```

Pour faire répondre Ministral sur ton ordinateur, installe [Ollama](https://ollama.com/), puis télécharge le modèle :

```bash
ollama pull ministral-3:8b
```

Pour voir les résultats dans l'interface, il faut aussi [Node.js](https://nodejs.org/). Construis la page une fois, puis lance le serveur :

```bash
cd interface
npm install
npm run build
cd ..
uv run ragwright interface
```

Les documents ne sont pas dans ce dépôt. Pour refaire les essais :

- **PDF :** télécharge les 7 fichiers du lot `travail` de [`data/sources_pdf.json`](data/sources_pdf.json) dans `data/documents/pdf/`, puis lance `uv run ragwright extraire`. Un fichier modifié depuis par Raspberry Pi sera refusé, car les réponses ne seraient plus au bon endroit.
- **Rapports financiers :** fais la même chose avec [`data/sources_finance.json`](data/sources_finance.json), puis lance `uv run ragwright extraire --groupe finance`. Il faut Docling.
- **Notices :** leurs textes s'extraient avec [rag-medicaments](https://github.com/raybelpro77git/rag-medicaments).

## Licence

[MIT](LICENSE)
