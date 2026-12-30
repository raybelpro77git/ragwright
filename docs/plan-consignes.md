# Changer la consigne de Qwen

Écrit le 30 décembre 2026, avant de mesurer une nouvelle consigne.

## Pourquoi

Qwen lit une consigne avant chaque passage. L'actuelle parle de documents « techniques ou médicaux », alors que nos derniers documents sont des rapports financiers. Dans plusieurs échecs, Qwen fait aussi descendre le tableau qui donne le chiffre, et préfère un texte qui parle du sujet.

## Ce qui est comparé

Le réglage de l'agent (essai 24) ne change pas. Seule la consigne de Qwen change.

| Consigne | Qui l'écrit |
|---|---|
| Actuelle | Claude, avant la V1.5 |
| Personne | Une personne, après avoir jugé des explications de l'agent |
| Agent | Claude Sonnet 5.6, après avoir lu les 6 échecs de l'essai 24 |

Chacun écrit une seule consigne. L'agent ne voit pas celle de la personne. Il reçoit les mêmes informations qu'elle : Qwen lit un passage à la fois, et la moitié des réponses sont dans un texte.

Celle de la personne, traduite par Claude :

> Given a question about a financial report, judge whether the passage itself contains the answer. If the question asks for a figure, the passage must give that exact figure, in a table or in the text, not only discuss the topic. The company, the item and the period must match the question.

Sa première version disait de préférer les tableaux aux commentaires, puis de vérifier la période avant de donner un score élevé. Claude a proposé de la corriger, car Qwen ne compare pas les passages, ne donne pas de score et doit aussi trouver des réponses dans le texte. La personne a accepté.

## La décision

- Mesure principale : les questions trouvées à 1 000 tokens, sur les 60 questions de travail.
- Une nouvelle consigne remplace l'actuelle si elle est première dans au moins 90 % des tirages au sort (*bootstrap*).
- Sinon, l'actuelle est gardée.

Le nombre de fois où Qwen met le bon passage en premier est montré aussi, car il réagit plus vite à la consigne. Il ne décide de rien.

## Limites

- **Ce sera une piste, pas une preuve.** Les questions cachées ont déjà servi : les réutiliser pour choisir une consigne fausserait leur résultat.
- **Un gain sera difficile à voir.** La consigne actuelle trouve déjà 54 questions sur 60.
- **La personne et l'agent ont vu des échecs** de ces mêmes questions avant d'écrire.
- **La consigne est mélangée à la recherche.** L'ordre final réunit les deux, ce qui cache une partie de son effet.
