# ragwright

Aide un ingénieur IA à construire un RAG (un système qui cherche dans des documents avant de répondre), étape par étape, avec des choix mesurés.

> **La V0 est terminée.** Elle compare des découpages et explique chaque échec. Il n'y a pas encore d'agent.

## Premier résultat

Sur 100 notices de médicaments et 152 questions, **couper par titres trouve 129 réponses, contre 97 pour un découpage à taille fixe.**

| Stratégie | Meilleur score sur 152 | Réponses abîmées par le découpage |
|---|---|---|
| Taille fixe, 256 tokens (point de départ) | 97 | 24 |
| Taille fixe, meilleur réglage | 103 | 9 |
| Récursif, meilleur réglage | 114 | 6 |
| **Par titres, 512 tokens** | **129** | **0** |

Le [rapport de la V0](docs/rapport-v0.md) donne les 19 essais, les limites et une erreur de mesure trouvée puis corrigée.

## Premier bloc : le chunking

Avant de chercher dans un document, un RAG le découpe en passages : c'est le *chunking*. Un mauvais découpage peut couper une réponse en deux, ou séparer une dose du titre qui dit à quel patient elle s'adresse.

ragwright doit aider à choisir ce découpage :

1. essayer plusieurs découpages sur les documents de l'utilisateur ;
2. mesurer chacun avec des questions dont la réponse est connue ;
3. expliquer pourquoi chaque question réussit ou échoue ;
4. proposer l'essai suivant, que l'utilisateur accepte ou refuse.

## Versions prévues

- [x] **V0 :** lire, découper, contrôler et mesurer, sans agent
- [ ] **V1 :** les PDF techniques avec des tableaux
- [ ] **V2 :** un agent qui diagnostique les échecs et propose les essais
- [ ] **V3 :** une interface pour suivre les résultats
- [ ] **V4 :** un serveur MCP, pour utiliser ragwright depuis un assistant

L'agent devait venir en V1. La V0 a montré que les RCP sont trop faciles pour prouver son utilité : 8 essais au hasard suffiraient presque toujours à atteindre l'objectif fixé.

## Comment un essai est mesuré

Un essai découpe 100 notices de médicaments (RCP), puis pose 152 questions dont la réponse est repérée à l'avance.

1. **Contrôler :** l'essai s'arrête si du texte est perdu ou si un passage est trop long.
2. **Chercher :** le modèle `harrier-oss-v1-0.6b` classe tous les passages pour chaque question.
3. **Mesurer :** une question est trouvée si la réponse, avec les titres nécessaires pour la comprendre, est dans les 1 000 premiers tokens lus.
4. **Expliquer :** sinon, la réponse a été coupée, a perdu son titre ou est classée trop loin.
5. **Enregistrer :** réglages, versions et résultats vont dans `essais/`, et une fiche n'est jamais modifiée.

Un découpage n'est déclaré meilleur que s'il arrive premier dans au moins 90 % des tirages au sort des questions (*bootstrap*).

| Commande | Rôle |
|---|---|
| `uv run ragwright verifier` | Refaire un score connu, 36 sur 40, pour vérifier la mesure |
| `uv run ragwright recalculer` | Refaire les résultats d'une autre façon et montrer les désaccords |
| `uv run ragwright essai fixe --raison "..."` | Lancer un essai |
| `uv run ragwright objectif ...` | Écrire l'objectif, une seule fois, avant de voir d'autres résultats |
| `uv run ragwright grille` | Lancer les configurations restantes |
| `uv run ragwright comparer 20 22` | Comparer deux essais, question par question |
| `uv run ragwright carte` | Voir chaque question, dans chaque essai |

**Limites :** les réponses attendues ont été relues par une IA, sans contrôle humain ni médical. Les textes des RCP ne sont pas dans ce dépôt : il faut les extraire avec [rag-medicaments](https://github.com/raybelpro77git/rag-medicaments).

## Projets proches

Comparer des découpages automatiquement n'est pas une idée nouvelle. Ces projets le font déjà :

- [chunklab](https://github.com/Ludovico-Chieffallo/chunklab) dit si l'écart entre deux découpages est réel ou peut venir du hasard. ragwright reprend son seuil de 90 %.
- [Adaptive Chunking](https://github.com/ekimetrics/adaptive-chunking) choisit un découpage par document, sans utiliser de questions. Trois contrôles de ragwright viennent de ses idées.
- [AutoChunks](https://github.com/s8ilabs/AutoChunks) compare une quinzaine de découpages et garde le mieux noté.

ragwright vise autre chose : expliquer chaque échec, laisser la décision à l'utilisateur et garder la mémoire de ce qui a été appris.

## Installation

Il faut [uv](https://docs.astral.sh/uv/), qui installe Python 3.12 si besoin.

```bash
git clone https://github.com/raybelpro77git/ragwright.git
cd ragwright
uv sync
uv run pytest
```

## Licence

[MIT](LICENSE)
