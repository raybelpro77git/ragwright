# Rapport de la V2.1 : créer les questions d'un nouveau document

31 décembre 2026. Plan écrit avant les mesures : [plan-questions.md](plan-questions.md).

## Réponse courte

**Oui, ragwright peut maintenant partir d'un PDF inconnu et arriver à un RAG mesuré.** Un workflow agentique crée les questions avec le modèle Claude Sonnet 5.6. Le code les contrôle, et une personne décide. Mais ces contrôles ne voient pas tout : une question fausse est passée partout.

| Objectif, écrit avant | Résultat | |
|---|---|---|
| Retrouver 80 % des autres bonnes réponses connues | 91 % (82 sur 90) | atteint |
| Retrouver 3 des 4 preuves vraiment oubliées | 4 sur 4 | atteint |
| La moitié des nouveaux endroits proposés est juste | 8 sur 10 | atteint |
| 80 % des questions acceptées sans correction | 92 % (55 sur 60) | atteint |
| Valider 60 questions en moins de 45 minutes | 52 minutes | **raté** |

## Pourquoi c'est utile

Pour mesurer un RAG, il faut des questions dont on connaît la réponse et sa place dans le document. Les écrire à la main prend beaucoup de temps.

Il y a aussi un piège : la même réponse est souvent écrite à plusieurs endroits. Si on en oublie un, un bon passage est compté comme une erreur. C'était arrivé à 6 de nos anciennes questions.

## Comment ça marche

1. Docling lit le PDF.
2. Le code tire au sort des lignes de tableau et des textes.
3. L'agent rédacteur écrit une question, sa réponse et sa preuve pour chaque endroit.
4. Le code vérifie que les nombres de la réponse sont bien dans la preuve.
5. L'agent chercheur trouve les autres endroits qui répondent aussi.
6. L'agent relecteur répond à la question sans connaître la réponse. S'il n'est pas d'accord, un avertissement s'affiche.
7. Une personne accepte, corrige ou refuse, avec la page du PDF à côté.

C'est un *workflow agentique* : trois agents spécialisés, chacun avec sa consigne, enchaînés par le code dans un ordre fixe. Ils utilisent tous le modèle Claude Sonnet 5.6, sans aucun outil.

La moitié des questions sert à régler le RAG. L'autre moitié reste cachée jusqu'à la comparaison finale.

## Trouver les preuves oubliées

On a donné au modèle une seule preuve pour chaque ancienne question. Il devait retrouver les autres.

| Groupe | Retrouvées | Rôle |
|---|---|---|
| Finance, travail | 64 sur 65 (98 %) | mise au point |
| Finance, cachées | 58 sur 64 (91 %) | mesure |
| PDF techniques | 24 sur 26 (92 %) | mesure |

- **Six des 8 preuves manquées** n'étaient pas dans la vingtaine de passages donnés au modèle. C'étaient souvent des valeurs arrondies.
- **Il a aussi proposé 41 endroits nouveaux.** Une personne en a jugé 10, tirés au sort : 8 sont justes. L'assistant IA qui aide à construire ragwright (Claude, hors du système), plus strict, n'en aurait gardé que 5. La règle suit l'avis de la personne, mais l'écart montre que « cet endroit répond » n'est pas toujours évident.

## Essai complet sur un contrat d'assurance

Le document : les conditions générales d'une assurance habitation, 64 pages. Il est difficile, car les garanties changent selon la formule.

Écrire et contrôler les questions a demandé 190 appels à Claude Sonnet 5.6, soit l'équivalent de 4,68 dollars avec l'API. L'agent de réglage en a demandé 6, pour 1,14 dollar. Tout est passé par l'abonnement.

### Ce que la validation a montré

- **Une question fausse a été acceptée (`q013`).** Dans le PDF, un service existe seulement avec la formule Optimale. La lecture du PDF a fusionné deux colonnes, et la réponse disait « Optimale et Investisseur ». Le code, la relecture par le modèle et la personne ne l'ont pas vu. L'assistant IA l'a trouvée plus tard, en regardant l'image de la page. Elle a été remplacée.
- **Trier les autres endroits est difficile.** Sur 40 proposés, 25 ont été retirés, dont 23 seulement après une seconde lecture demandée par la personne. Un faux endroit donne des points à un mauvais RAG.
- **La page de validation avait des défauts.** Le surlignage tombait souvent à côté dans les pages en deux colonnes. Sur 100 preuves, 65 étaient mal montrées ; il en reste 6. Ce défaut a pu allonger les 52 minutes.

### L'agent contre la recette fixe

| | Questions de travail (30) | **Questions cachées (30)** |
|---|---|---|
| Recette fixe | 16 | **24** |
| Agent | 20 | **24** |

- **Pas de gagnant net.** Sur les questions cachées, l'agent en gagne 2 et en perd 2. Il est premier dans 50,5 % des tirages au sort ; il fallait 90 %.
- **L'objectif de l'agent était 23** sur les questions de travail. Il s'est arrêté à 20, après 5 essais. La personne avait prévu qu'il l'atteindrait.
- **L'avance de l'agent a disparu** sur les questions cachées. Sans elles, on l'aurait cru meilleur.
- **Les deux moitiés n'ont pas la même difficulté.** La recette passe de 16 à 24. Les questions cachées demandent moins de contexte : 1,7 élément en moyenne, contre 2,6. Avec 30 questions, le hasard du tirage compte beaucoup.

### Le vrai problème : les titres

**Les 6 échecs de la recette sur les questions cachées ont la même cause : le passage a perdu son titre.** Quand le titre est là, elle trouve toujours la réponse.

L'agent a aidé à comprendre pourquoi. La lecture du PDF met presque tous les titres au même niveau. « Votre responsabilité » n'est donc pas rattaché au grand titre « Responsabilité civile de locataire ou de propriétaire », et le passage ne dit plus de quelle garantie il parle. Aucun réglage de l'agent ne peut corriger cela.

## Une erreur corrigée

Le premier bilan de la recherche de preuves disait que deux oublis étaient ratés. Le code regardait toute la question, et pas l'oubli lui-même. Les quatre étaient bien retrouvés.

## Limites

- **Un seul nouveau document,** et 30 questions par moitié : seul un grand écart peut être prouvé.
- **Tous les agents utilisent le même modèle.** Il peut répéter ses propres erreurs.
- **Une erreur de lecture trompe tous les contrôles automatiques,** car ils lisent le même texte. Seule l'image de la page permet de la voir.
- **Certaines preuves sont peut-être trop strictes.** L'agent le pense pour `q097` et `q099` : le passage semble répondre sans son titre. Rien n'a été changé après la mesure.
- **Certaines questions sont peu naturelles,** car l'endroit est tiré au sort. Quelques-unes portent sur des articles de loi cités dans le contrat.
- **Des passages du document sont envoyés au modèle, chez Anthropic.** N'utilise pas de document confidentiel.

## Pour la suite

1. Reconstruire les niveaux de titres pendant la lecture du PDF, puis mesurer l'effet.
2. Signaler les tableaux où deux colonnes semblent fusionnées.
3. Permettre à la personne d'ajouter ses propres questions. C'était prévu dans cette version et c'est reporté.

## Refaire l'essai

```bash
uv run ragwright creer-projet habitation --pdf habitation.pdf --titre "Assurance habitation" --tableaux 10 --textes 20
uv run ragwright proposer --projet habitation
uv run ragwright valider --projet habitation
uv run ragwright essai titres --taille 512 --tableaux entetes_repetes --reranker qwen --corpus habitation --raison "Recette fixe"
uv run ragwright objectif --corpus habitation --trouvees 23 --essais 5 --raison "..."
uv run ragwright agent --corpus habitation --mode auto
uv run ragwright finale --corpus habitation
```

L'adresse du PDF est dans [`sources.json`](../projets/habitation/sources.json). Le projet `habitation` existe déjà dans ce dépôt : prends un autre nom pour recommencer depuis le début. Le modèle n'écrira pas exactement les mêmes questions.
