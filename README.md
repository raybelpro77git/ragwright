# ragwright

Aide un ingénieur IA à construire un RAG (un système qui cherche dans des documents avant de répondre), étape par étape, avec des choix mesurés.

> **Projet en construction.** Il n'y a encore aucun résultat à montrer. Le socle est en place, et la première version (V0) est en cours.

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

## Projets proches

Comparer des découpages automatiquement n'est pas une idée nouvelle. Ces projets le font déjà :

- [chunklab](https://github.com/Ludovico-Chieffallo/chunklab) dit si l'écart entre deux découpages est réel ou peut venir du hasard.
- [Adaptive Chunking](https://github.com/ekimetrics/adaptive-chunking) choisit un découpage par document, sans utiliser de questions.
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
