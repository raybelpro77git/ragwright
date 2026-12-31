# Rapport de la V3 : voir et comprendre les résultats

31 décembre 2026. Plan écrit avant de coder, et règle du test écrite avant le test : [plan-interface.md](plan-interface.md).

## Réponse courte

**Les deux objectifs sont atteints.** Tous les chiffres vérifiés à l'écran sont identiques aux fichiers. Une personne a trouvé la bonne cause de 8 échecs sur 10, en 4 minutes au plus, sans ouvrir de fichier.

![Le schéma du RAG, avec la place du bon passage à chaque étape](images/architecture.png)

Dans cet exemple, le découpage a bien marché, mais harrier place le bon passage 13e. Qwen le remonte 5e, et ce n'est pas assez pour qu'il soit lu.

## Les trois écrans

| Écran | Question à laquelle il répond |
|---|---|
| **Résultats** | Quel essai est le meilleur, et qu'est-ce qui a changé ? |
| **Questions** | Pourquoi cette question a-t-elle échoué ? |
| **Architecture** | À quelle étape le bon passage a-t-il été perdu ? |

L'interface lit les fiches enregistrées. Elle ne lance rien et ne recalcule aucun score.

## Objectif 1 : des chiffres identiques aux fichiers

| Vérification dans le navigateur | Valeurs comparées | Erreurs |
|---|---|---|
| Résultats : tous les essais comparables | 342 | 0 |
| Questions : 4 essais | 408 | 0 |
| Architecture : 14 essais, une partie des questions | 706 | 0 |

L'explication d'un résultat a aussi été recalculée pour les 7 362 couples d'un essai et d'une question. Elle est toujours d'accord avec l'état enregistré.

## Objectif 2 : comprendre un échec

La personne devait dire quelle étape a échoué, pour 10 échecs tirés au sort.

| Question | Bonne réponse | Réponse donnée | Juste |
|---|---|---|---|
| `p016` | relecture | relecture | oui |
| `q097` | découpage | découpage | oui |
| `r032` | recherche | recherche | oui |
| `r013` | relecture | relecture | oui |
| `q090` | découpage | recherche | **non** |
| `r094` | recherche | recherche et relecture | **non** |
| `p036` | recherche | recherche | oui |
| `r061` | relecture | relecture | oui |
| `q099` | découpage | découpage | oui |
| `r087` | relecture | relecture | oui |

**8 sur 10, pour un objectif de 8.** Une double réponse compte comme une erreur.

**Les deux erreurs ont une bonne raison :**

- **`q090` a deux problèmes.** Il manque un texte au passage, et harrier le classe 12e. Le découpage passe en premier, car même 1er, ce passage n'aurait pas suffi. L'écran ne le disait pas : il le dit maintenant.
- **`r094` aussi.** harrier classe le bon passage 14e, puis la relecture le fait descendre à la 20e place. La règle choisit la recherche, car il était déjà trop loin.

## Ce que la construction a montré

- **L'agent compte ses essais à partir de 0.** Son « essai 3 » était la fiche 4. L'interface traduit ces numéros.
- **Le schéma suivait parfois un mauvais passage,** quand deux passages contenaient la réponse. C'est corrigé.
- **Une réponse sur plusieurs lignes** était parfois montrée en deux couleurs. C'est corrigé.

## Limites

- **Le test est petit :** une personne, 10 questions, et le score est juste à la limite. Cette personne suit le projet depuis le début : quelqu'un d'autre ferait peut-être moins bien.
- **Trois échecs étaient faciles,** car l'écran marque le découpage en rouge.
- **La règle du test n'était pas parfaite.** Elle écartait les cas ambigus entre recherche et relecture, mais pas ceux entre découpage et recherche, comme `q090`.
- **Le temps de chaque réponse n'a pas été mesuré,** seulement une limite pour le total.
- **Le graphique montre peu de passages :** ceux qui sont lus, et le bon passage. Les autres ne sont pas dans les fiches.
- **Les notices de médicaments n'ont pas de PDF ici :** l'écran montre leur texte.

## La suite

La [V4](rapport-actions.md) permet d'agir depuis l'interface : déposer un document, ajouter ou changer un modèle, et lancer un essai.
