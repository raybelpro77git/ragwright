# Retrouver les niveaux de titres

Écrit le 31 décembre 2026, avant de coder. Claude avait déjà vu les tailles des titres du contrat d'assurance.

## Pourquoi

Un passage a besoin de ses titres pour être compris. Dans le contrat d'assurance, « Votre responsabilité » se trouve sous « Responsabilité civile de locataire ou de propriétaire ». Notre lecture donne le même niveau aux deux : le grand titre est donc perdu.

Sur les 420 titres de ce document, 225 sont au niveau 1. Leur taille va pourtant de 9 à 30 points.

## L'idée

Regarder dans le PDF comment chaque titre est écrit, d'abord sa taille. Un titre plus petit appartient au dernier titre plus grand.

- **Le texte du document ne change pas.** Seuls les niveaux changent. Les questions et leurs preuves restent valables.
- **Un sommaire complet reste prioritaire,** car il donne les vrais niveaux.

## Première mesure : le bon titre parent

Huit de nos PDF ont un vrai sommaire. On le cache, puis on compare le titre parent trouvé avec celui du sommaire.

| Groupe | PDF | Rôle |
|---|---|---|
| Mise au point | `cm4-datasheet`, `pico-datasheet`, `rp1-peripherals` | la méthode peut changer |
| Mesure | `cm4io-datasheet`, `hardware-design-with-rp2040`, `pico-w-datasheet`, `rp2040-datasheet`, `accor` | une seule fois |

**Objectif 1 :** le bon parent dans au moins 80 % des cas, en moyenne sur les cinq PDF de mesure. Chaque PDF compte autant, car `rp2040-datasheet` a beaucoup plus de titres que les autres.

**Limite :** sept de ces huit PDF viennent de Raspberry Pi et se ressemblent.

## Deuxième mesure : l'assurance habitation

Le réglage est celui que l'agent a choisi : par titres, 512 tokens, nom et titres, en-têtes répétés, harrier et Qwen combinés. Il trouve 20 questions de travail sur 30, et 8 échecs viennent d'un titre perdu.

**Objectif 2 :** au moins 4 de ces 8 questions sont récupérées.

## Troisième mesure : la finance

**Objectif 3 :** pas de recul net. Avec le réglage de l'agent sur la finance, le nouveau score n'est pas battu par l'ancien dans 90 % des tirages au sort.

## Quatrième mesure : des questions neuves

Les 30 questions cachées de l'assurance ont déjà servi. Une personne écrira donc une vingtaine de nouvelles questions sur ce contrat, sans regarder les résultats. L'ancienne et la nouvelle lecture seront comparées une seule fois sur ces questions.

- La nouvelle lecture est meilleure si elle est première dans au moins 90 % des tirages au sort.
- Avec si peu de questions, seul un grand écart peut être prouvé.

## La décision

La nouvelle lecture devient le choix par défaut des nouveaux projets si les objectifs 1, 2 et 3 sont atteints. Les anciens essais ne sont pas refaits.

## Résultat de la première mesure

Écrit le 31 décembre 2026, après une seule mesure sur les cinq PDF.

| PDF | Bon parent |
|---|---|
| `cm4io-datasheet` | 21 sur 22 (95 %) |
| `hardware-design-with-rp2040` | 56 sur 56 |
| `pico-w-datasheet` | 32 sur 32 |
| `rp2040-datasheet` | 735 sur 735 |
| `accor` | 29 sur 45 (64 %) |

**Objectif 1 atteint : 92 % en moyenne.** Mais les quatre PDF de Raspberry Pi sont faciles : leurs titres sont numérotés. Le seul document vraiment différent, Accor, est à 64 %. Plusieurs écarts y viennent d'un très grand titre de couverture, que la taille place au-dessus de tous les autres.

## Avant la deuxième mesure

Le code peut déjà dire si un passage contient la réponse avec tous ses titres, sans lancer de modèle. Sur l'assurance, 3 des 8 questions au titre perdu sont réparées (`q087`, `q097`, `q099`). **L'objectif 2, qui est de 4, ne pourra donc pas être atteint.**

Les 5 autres ne manquent pas seulement d'un titre. Il leur manque aussi une phrase ou une ligne écrite dans une autre partie, comme « Cette garantie vous est acquise si vous avez souscrit une formule… ».

## Résultats de la deuxième et de la troisième mesure

31 décembre 2026.

| | Ancienne lecture | Niveaux par taille |
|---|---|---|
| Assurance, trouvées sur 30 | 20 | **21** |
| Assurance, le découpage permet au mieux | 22 | **25** |
| Finance, trouvées sur 60 | 54 | 54 |

- **Objectif 2 raté :** 3 des 8 questions au titre perdu sont récupérées (`q087`, `q097`, `q099`), il en fallait 4. Et 2 questions sont perdues (`q088`, `q093`) : leur bon passage est maintenant classé trop loin.
- **Objectif 3 atteint :** aucune question gagnée ni perdue sur la finance.

D'après la règle, les niveaux par taille ne deviennent donc pas le choix par défaut. Ils restent un réglage que l'on peut choisir.

**Ce que l'on apprend :** plus de titres aident à comprendre un passage, mais peuvent gêner son classement. Des passages voisins portent alors les mêmes titres, et se ressemblent davantage. C'est une explication possible, qui n'est pas encore vérifiée.

## Les questions neuves

La personne écrit une vingtaine de questions avec la page où elle a lu la réponse. Claude lit tous les passages de cette page, en plus de ceux trouvés par la recherche. Sans cela, une réponse que la recherche ne trouve pas serait oubliée, et le score serait trop bon. La personne valide ensuite chaque preuve.

**Comment elles ont été écrites :** par la personne, avec l'aide d'un autre modèle d'IA que Claude, pour varier les points de vue et corriger l'orthographe. Écrit avant la mesure.
