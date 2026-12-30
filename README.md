# ragwright

Aide un ingénieur IA à construire un RAG (un système qui cherche dans des documents avant de répondre), étape par étape, avec des choix mesurés.

> **La V1.5 est terminée.** ragwright compare des découpages et des recherches, et explique chaque échec, sur des notices de médicaments et sur des PDF techniques. Il n'y a pas encore d'agent.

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

Tous les essais, les limites et les erreurs corrigées sont dans les rapports : [V0](docs/rapport-v0.md) (notices), [V1](docs/rapport-v1.md) (PDF) et [V1.5](docs/rapport-recherche.md) (recherche).

## Premier bloc : le chunking

Avant de chercher dans un document, un RAG le découpe en passages : c'est le *chunking*. Un mauvais découpage peut couper une réponse en deux, ou séparer une valeur de l'en-tête qui dit si c'est un minimum ou un maximum.

ragwright doit aider à choisir ce découpage :

1. essayer plusieurs découpages sur les documents de l'utilisateur ;
2. mesurer chacun avec des questions dont la réponse est connue ;
3. expliquer pourquoi chaque question réussit ou échoue ;
4. proposer l'essai suivant, que l'utilisateur accepte ou refuse.

Les trois premiers points fonctionnent. Le quatrième viendra avec l'agent.

## Versions prévues

- [x] **V0 :** lire, découper, contrôler et mesurer, sans agent
- [x] **V1 :** les PDF techniques avec des tableaux
- [x] **Avant la V2 :** lire d'autres mises en page avec [Docling](https://github.com/docling-project/docling), en réparant ses tableaux et ses titres
- [x] **V1.5 :** la recherche par mots exacts (BM25) et le reclassement des passages
- [ ] **V2 :** un agent qui comprend les échecs et propose les essais, puis une aide pour créer les questions d'un nouveau document
- [ ] **V3 :** une interface pour suivre les résultats, avec un schéma du RAG où l'on suit une question étape par étape
- [ ] **V4 :** un serveur MCP, pour utiliser ragwright depuis un assistant

En V2, quatre concurrents cherchent le meilleur réglage, sur les mêmes documents et en 5 essais au maximum :

- une recette fixe, en un seul essai ;
- des règles écrites, sans LLM ;
- une personne, qui dit avec ses mots ce qu'il faut essayer ;
- l'agent, qui lit les échecs, propose un essai et explique pourquoi.

L'agent devra faire mieux que la recette et les règles, ou aussi bien en expliquant correctement les échecs. Comme la personne, il lit les questions de travail. Il ne verra jamais les questions cachées, qui serviront à départager les quatre réglages.

**Autre piste :** transformer la question avant de chercher, par exemple avec un dictionnaire, si les résultats montrent que c'est utile.

## Comment un essai est mesuré

1. **Contrôler :** l'essai s'arrête si du texte est perdu ou si un passage est trop long.
2. **Chercher :** le modèle `harrier-oss-v1-0.6b` classe tous les passages pour chaque question. Un essai peut y ajouter BM25 ou un reranker.
3. **Mesurer :** une question est trouvée si la réponse, avec les titres ou l'en-tête nécessaires pour la comprendre, est dans les 1 000 premiers tokens lus.
4. **Expliquer :** sinon, la réponse a été coupée, a perdu son titre ou est classée trop loin.
5. **Enregistrer :** réglages, versions et résultats vont dans `essais/`, et une fiche n'est jamais modifiée.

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
| `uv run ragwright carte` | Voir chaque question, dans chaque essai |
| `uv run ragwright objectif ...` | Écrire l'objectif, une seule fois, avant de voir d'autres résultats |

Les commandes `essai`, `grille`, `recalculer`, `comparer` et `carte` utilisent les notices de médicaments. Ajoute `--corpus pdf` pour utiliser les PDF.

## Limites

- **Les réponses attendues des notices** ont été relues par une IA, sans contrôle humain ni médical.
- **Les questions sur les PDF** ont été écrites par une IA, puis relues une par une par une personne.
- **Le lecteur des essais** a été réglé pour des fiches techniques Raspberry Pi.
- **Le lecteur général** (`lire`) a été testé sur 5 articles scientifiques et 3 rapports. Il ne lit ni les schémas ni les images, et abîme les formules. Dans un document mis en page comme un magazine, il se trompe encore sur des titres.
- **Les essais de découpage** ne fonctionnent pas encore sur tes propres documents.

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

Les documents ne sont pas dans ce dépôt. Pour refaire les essais :

- **PDF :** télécharge les 7 fichiers du lot `travail` de [`data/sources_pdf.json`](data/sources_pdf.json) dans `data/documents/pdf/`, puis lance `uv run ragwright extraire`. Un fichier modifié depuis par Raspberry Pi sera refusé, car les réponses ne seraient plus au bon endroit.
- **Notices :** leurs textes s'extraient avec [rag-medicaments](https://github.com/raybelpro77git/rag-medicaments).

## Licence

[MIT](LICENSE)
