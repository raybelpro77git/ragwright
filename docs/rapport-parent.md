# Rapport de la V2.3 : lire ce qui entoure le passage trouvé

31 décembre 2026. Plan écrit avant les mesures, puis modifié une fois : [plan-parent.md](plan-parent.md).

## Réponse courte

**La méthode répare bien les phrases séparées, mais elle ne trouve pas plus de questions au total.** Avec une limite de 1 000 tokens lus, le meilleur essai trouve 74 questions sur 90, comme le réglage actuel. Aucun des huit essais n'atteint les deux objectifs. On garde donc le réglage actuel, et les questions cachées n'ont pas été utilisées.

## L'idée

On cherche avec un petit passage, car son vecteur est plus précis. Puis on lit aussi le texte juste avant et juste après. C'est la récupération du passage parent (*parent document retrieval*).

La limite reste de 1 000 tokens : un passage plus grand prend la place d'un autre.

## Résultats

Questions de travail trouvées à 1 000 tokens lus. Le réglage actuel est celui que l'agent a choisi sur chaque document.

| Réglage | Assurance (30) | Finance (60) | Total (90) |
|---|---|---|---|
| **Objectif** | **23** | **53** | |
| Actuel | 20 | 54 | 74 |
| Chercher 512, lire 512 | 23 | 50 | 73 |
| Chercher 512, lire 768 | 23 | 41 | 64 |
| Chercher 512, lire 1 000 | 22 | 44 | 66 |
| Chercher 256, lire 512 | 20 | 49 | 69 |
| Chercher 256, lire 768 | 22 | 41 | 63 |
| Chercher 256, lire 1 000 | 22 | 41 | 63 |
| Premier passage agrandi à 512 | 22 | 52 | **74** |
| Premier passage agrandi à 768 | 24 | 46 | 70 |

Les deux derniers essais ont été ajoutés après les six autres, avant toute mesure sur les questions cachées.

## Pourquoi

**Ce qui marche.** Avec « chercher 512, lire 512 », 3 questions de l'assurance et 2 de la finance retrouvent leur contexte. Sur la finance, plus aucune question ne perd son titre.

**Ce qui bloque.** Sur la finance, on lisait 6 passages en moyenne. On n'en lit plus que 2. Six questions sont perdues, car leur bon passage était classé de la 2e à la 5e place.

**Agrandir seulement le premier passage** équilibre mieux les deux : 2 questions gagnées et 2 perdues. Les deux objectifs sont ratés d'une seule question chacun.

## Une piste, pas une preuve

Avec une limite de 2 000 tokens, « premier passage agrandi à 512 » trouve 84 questions sur 90, contre 80 pour le réglage actuel. Il en gagne 4 et n'en perd aucune.

**Cela ne décide de rien.** La limite de 1 000 avait été choisie d'avance, et ce réglage est le meilleur de huit essais. Mais la méthode semble utile quand on accepte de lire plus de texte. Il faudrait le vérifier avec de nouvelles questions.

## La règle d'arrêt

Il aurait été facile d'essayer d'autres tailles jusqu'à gagner la question qui manque. Le résultat aurait alors pu venir du hasard. La règle d'arrêt était écrite avant les deux derniers essais, et elle a été suivie.

## Limites

- **Le plan a été modifié une fois,** après les six premiers essais. La raison est écrite dans le plan.
- **Notre règle est sévère.** Toute la preuve doit être dans une seule lecture. Un LLM qui lit deux passages peut parfois réunir les morceaux lui-même.
- **La limite de 1 000 tokens est un choix.** Beaucoup de vrais RAG lisent plus de texte.
- **Seulement deux groupes de documents.** D'autres documents peuvent réagir autrement.

## Refaire les essais

```bash
uv run ragwright parent --corpus finance habitation
uv run ragwright parent --corpus finance habitation --premier
```
