# Rapport de la V2.2 : les niveaux de titres et ses propres questions

31 décembre 2026. Plan écrit avant les mesures : [plan-titres.md](plan-titres.md).

## Réponse courte

**Retrouver les niveaux de titres fonctionne, mais n'améliore pas nettement la recherche.** Le bon titre parent est retrouvé dans 92 % des cas. Pourtant, sur des questions neuves, les deux lectures sont à égalité : 16 sur 19. Les niveaux par taille restent donc un réglage au choix, et pas le réglage par défaut.

| Objectif, écrit avant | Résultat | |
|---|---|---|
| Bon titre parent dans 80 % des cas | 92 % | atteint |
| Récupérer 4 des 8 questions au titre perdu | 3 | **raté** |
| Pas de recul sur la finance | 54 sur 60, comme avant | atteint |

## Le problème de départ

Dans le contrat d'assurance, « Votre responsabilité » est écrit sous « Responsabilité civile de locataire ou de propriétaire ». Notre lecture mettait les deux au même niveau : le passage perdait donc son grand titre.

## L'idée

Un titre écrit plus petit appartient au dernier titre écrit plus grand. À taille égale, le numéro et la puce décident. Le texte du document ne change pas : les questions déjà validées restent valables.

## Résultats

### Le bon titre parent

On a caché le vrai sommaire de cinq PDF, puis comparé.

| PDF | Bon parent |
|---|---|
| Quatre PDF de Raspberry Pi | 95 à 100 % |
| Accor | 64 % |

Les PDF de Raspberry Pi sont faciles, car leurs titres sont numérotés. Accor est le seul document vraiment différent.

### La recherche

Même réglage partout, choisi par l'agent. Seuls les niveaux de titres changent.

| Questions | Ancienne lecture | Niveaux par taille |
|---|---|---|
| Assurance, travail (30) | 20 | 21 |
| Finance, travail (60) | 54 | 54 |
| **Assurance, questions neuves (19)** | **16** | **16** |

- **Sur les questions de travail,** 3 questions sont gagnées et 2 sont perdues. Leur bon passage est maintenant classé trop loin.
- **Sur les questions neuves,** rien ne change : aucune gagnée, aucune perdue.

## Ce que l'on apprend

**Le mot « titre perdu » cachait un autre problème.** Pour les 3 questions neuves ratées, le bon endroit est bien trouvé. Mais une phrase nécessaire est restée dans un autre passage :

- `m018` : la résiliation est trouvée, mais pas la phrase sur la suspension, écrite un peu plus haut ;
- `m020` : le plafond de 300 € est trouvé, mais « limité à 2 interventions » est écrit plus bas ;
- `m015` : l'exclusion est trouvée, sans l'annonce « Ce qui est exclu ».

C'est aussi le cas de 5 des 9 échecs restants sur les questions de travail. La suite logique est donc de **chercher un petit passage, puis de lire aussi ce qui l'entoure**.

## Écrire ses propres questions

Une nouvelle page montre le PDF à côté d'un formulaire. La personne écrit la question, la réponse et la page où elle l'a lue. ragwright donne ensuite toute cette page à l'agent chercheur, en plus des passages trouvés par la recherche : une réponse difficile à trouver n'est donc pas oubliée.

- **20 questions ont été écrites, 16 acceptées du premier coup.** Neuf ont ensuite été corrigées, dont une refusée car elle existait déjà.
- **L'agent chercheur rangeait mal les réponses en deux parties.** Il donnait une preuve pour chaque moitié. Un RAG aurait gagné le point avec une moitié seulement. Une relecture a réuni les morceaux avant la mesure.

## Limites

- **19 questions sur un seul document :** seul un très grand écart pouvait être prouvé.
- **Les questions neuves ont été écrites par une personne avec l'aide d'un autre modèle d'IA.** Plusieurs reprennent les mots du contrat, ce qui rend la recherche plus facile.
- **L'assistant IA qui aide à construire ragwright (Claude, hors du système) a relu les preuves** avant que la personne valide les corrections.
- **La méthode dépend de la mise en page.** Un document où tous les titres ont la même taille n'y gagnera rien.

## Pour la suite

1. Lire aussi ce qui entoure le passage trouvé, puis mesurer l'effet.
2. Demander à l'agent chercheur de réunir lui-même les réponses en plusieurs parties.
3. Proposer une version de chaque question avec des mots de tous les jours.
4. Signaler les tableaux où deux colonnes semblent fusionnées.

## Refaire les mesures

```bash
uv run ragwright niveaux --corpus habitation
uv run ragwright niveaux --corpus finance
uv run ragwright ajouter --projet habitation
uv run ragwright valider --projet habitation --miennes
uv run ragwright niveaux --corpus habitation --miennes
```
