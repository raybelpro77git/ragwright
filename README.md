# ragwright

Aide un ingénieur IA à construire un RAG (un système qui cherche dans des documents avant de répondre), étape par étape, avec des choix mesurés.

> **Projet en construction.** Il n'y a encore aucun résultat à montrer. Le code de la première version (V0) est écrit, et les essais vont commencer.

## Premier bloc : le chunking

Avant de chercher dans un document, un RAG le découpe en passages : c'est le *chunking*. Un mauvais découpage peut couper une réponse en deux, ou séparer une dose du titre qui dit à quel patient elle s'adresse.

ragwright doit aider à choisir ce découpage :

1. essayer plusieurs découpages sur les documents de l'utilisateur ;
2. mesurer chacun avec des questions dont la réponse est connue ;
3. expliquer pourquoi chaque question réussit ou échoue ;
4. proposer l'essai suivant, que l'utilisateur accepte ou refuse.

## Versions prévues

- [ ] **V0 :** lire, découper, contrôler et mesurer, sans agent
- [ ] **V1 :** un agent qui diagnostique les échecs et propose les essais
- [ ] **V2 :** une interface pour suivre les résultats
- [ ] **V3 :** les PDF techniques avec des tableaux
- [ ] **V4 :** un serveur MCP, pour utiliser ragwright depuis un assistant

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
| `uv run ragwright essai fixe --raison "..."` | Lancer un essai |
| `uv run ragwright objectif ...` | Écrire l'objectif, une seule fois, avant de voir d'autres résultats |
| `uv run ragwright grille` | Lancer les configurations restantes |
| `uv run ragwright comparer 1 3` | Comparer deux essais, question par question |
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
