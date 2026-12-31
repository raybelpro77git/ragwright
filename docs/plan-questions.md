# Aider à créer les questions d'un nouveau document

Écrit le 30 décembre 2026, avant le premier appel du LLM.

## Pourquoi

Pour utiliser ragwright sur un nouveau PDF, il faut des questions dont la réponse est connue. Les nôtres ont été écrites une par une avec Claude. Six d'entre elles avaient aussi une bonne réponse ailleurs dans le document, oubliée au départ. Un bon passage était alors compté comme une erreur.

## Le parcours prévu

1. Lire le PDF avec Docling.
2. Tirer des endroits au sort, moitié tableaux, moitié textes.
3. Faire écrire une question, sa réponse et sa preuve pour chaque endroit.
4. Vérifier que la réponse est dans le texte.
5. Chercher les autres endroits qui répondent aussi.
6. Une personne accepte, corrige ou refuse chaque question. Elle peut ajouter les siennes.
7. Séparer 30 questions de travail et 30 questions cachées.

L'étape 5 est la plus incertaine : elle est construite et testée en premier.

## Comment les autres endroits sont cherchés

- **Le code choisit une vingtaine de passages :** ceux qui contiennent le même chiffre, ceux qui sont proches de la question, et ceux qui sont proches de la question avec sa réponse.
- **Un LLM (Claude Sonnet 5.6) les relit** et donne le numéro des lignes qui répondent. Il ne peut pas inventer un texte.
- **Une personne décide.** Rien n'est ajouté sans son accord.

## Le test

Nos questions ont déjà plusieurs preuves. On donne seulement la première, et on regarde si le système retrouve les autres.

| Groupe | Questions | Autres endroits connus | Rôle |
|---|---|---|---|
| Finance, travail | 60 | 65 | Mettre au point : la consigne et la recherche peuvent changer |
| Finance, cachées | 60 | 64 | Mesurer, une seule fois |
| PDF techniques, en anglais | 80 | 26 | Mesurer, une seule fois |

Les questions cachées ont déjà servi à la comparaison finale. Ici, elles ne règlent aucun RAG.

**Objectifs, sur les deux groupes de mesure :**

1. Retrouver au moins 80 % des autres endroits connus.
2. Retrouver les preuves vraiment oubliées au départ (`fc013`, `fc019`, `p048`, `p060`), au moins trois sur quatre.
3. Parmi 10 nouveaux endroits proposés, tirés au sort (graine 2026), au moins la moitié est jugée juste par une personne. En dessous, elle perdrait son temps à trier.

## Limites

- **Le corrigé n'est pas parfait.** Claude l'a construit en cherchant surtout le même chiffre, et il peut encore manquer des endroits.
- **Claude connaît ces oublis** en écrivant la consigne. L'exemple de la valeur arrondie vient de `fc013`.
- **Les passages sont envoyés à Anthropic.** Il ne faut pas utiliser de document confidentiel.

## Comment juger un endroit nouveau

Écrit le 31 décembre 2026, après les deux mesures, mais avant de tirer les endroits au sort. Claude avait déjà vu la liste des 41 endroits nouveaux.

La commande `juger-oublis` en tire 10. Une personne voit la page du PDF, puis choisit :

- **Accepter :** une personne qui lit seulement la ligne et ses contextes trouve la bonne réponse.
- **Corriger :** l'endroit répond, mais les contextes sont à changer. Il compte comme juste, car la page de validation permet de le corriger.
- **Refuser :** l'endroit ne répond pas, ou parle d'autre chose.

Claude ne donne pas son avis avant celui de la personne.

**Une erreur corrigée dans l'affichage :** le premier bilan disait `fc013` et `p048` « ratées ». Le code regardait si la question avait toutes ses preuves, au lieu de regarder l'oubli lui-même. Ces deux oublis étaient bien retrouvés ; d'autres preuves de ces questions manquaient.

## Le parcours complet, sur un nouveau document

Écrit le 31 décembre 2026, avant d'écrire la première question.

**Le document :** les conditions générales d'une assurance habitation (Sogessur, 64 pages). Claude l'a choisi pour ses pièges réalistes : des garanties qui changent selon la formule, et des listes « garanti » et « exclu » qui se suivent.

**Les questions :** 30 de travail et 30 cachées. Chaque lot a 10 questions sur des tableaux et 20 sur du texte, car le document a peu de tableaux. Le code tire au sort la ligne ou le bloc, le lot et la formulation (mots du document ou autres mots).

**Deux contrôles avant la personne :**

- Le code vérifie que la réponse est dans l'endroit tiré, et que tous ses nombres sont dans la preuve.
- Un second appel de Claude répond à la question **sans connaître la réponse attendue**. S'il trouve autre chose, ou si la question manque de précision, la personne voit un avertissement.

**Objectifs :**

1. Au moins 80 % des questions jugées sont acceptées sans changer la question, la réponse ou la première preuve. Retirer un autre endroit proposé n'est pas une correction.
2. La personne met moins de 45 minutes pour 60 questions. Une pause de plus de 5 minutes ne compte pas.

**Défauts de lecture déjà vus**, gardés tels quels car un vrai document en aura toujours :

- page 5, les colonnes Initiale et Confort du tableau des garanties sont mélangées ;
- pages 47 et 49, les tableaux de l'assistance sont coupés en deux : les lignes et les formules ne sont plus liées ;
- « CE QUI EXCLU » (c'est bien écrit ainsi dans le PDF) n'est pas reconnu comme un titre : une exclusion peut donc être coupée de cette mention ;
- page 14, l'ordre des deux colonnes est en partie mélangé.

## Résultat de la première validation

Le 31 décembre 2026, une personne a jugé les 60 questions.

| Objectif | Résultat | |
|---|---|---|
| Au moins 80 % acceptées sans correction | 55 sur 60 (92 %) | atteint |
| Moins de 45 minutes | 52 minutes | raté |

La personne a aussi signalé des doutes sur les autres endroits proposés. Claude a donc relu toutes les questions, puis elle a validé ses propositions. Elles sont dans `corrections.jsonl`, avec leur raison. Les premiers avis ne changent pas.

- **Une question acceptée était fausse (`q013`).** Le PDF met un point sous Optimale seulement. Docling a fusionné deux colonnes, et la réponse disait « Optimale et Investisseur ». Ni le code, ni la relecture à l'aveugle, ni la personne ne l'avaient vu : les deux contrôles lisent le même texte faux.
- **Sur 40 autres endroits proposés, 25 ont été retirés** : 2 par la personne pendant la validation, 23 après la relecture. Beaucoup répondaient seulement à moitié, ou parlaient d'une autre garantie.
- **Le surlignage gênait la validation.** Il tombait au mauvais endroit sur les pages en deux colonnes, et montrait seulement le début d'une réponse en plusieurs lignes. Les deux défauts sont corrigés. Ils ont pu allonger le temps mesuré.

## Essayer ragwright sur ce document

Écrit le 31 décembre 2026, après l'essai de la recette fixe et avant tout essai de l'agent.

**Le point de départ :** la recette fixe trouve 16 questions de travail sur 30. Une personne en avait prévu 22. Sur les 14 échecs, 9 ont perdu un titre et 5 sont classés trop loin.

**L'objectif de l'agent :** 23 sur 30, en 5 essais au maximum. C'est la même règle que sur la finance : récupérer la moitié des questions ratées.

**L'agent :** un seul lancement automatique, avec la même consigne que sur la finance. Il voit seulement les 30 questions de travail.

**La comparaison :** la recette fixe et le réglage choisi par l'agent sont mesurés une seule fois sur les 30 questions cachées.

- L'agent est meilleur s'il est premier dans au moins 90 % des tirages au sort. Une égalité compte pour moitié.
- La recette est meilleure si l'agent est premier dans 10 % des tirages au maximum.
- Entre les deux, il n'y a pas de gagnant net.

**La limite :** avec 30 questions sur un seul document, seul un grand écart peut être prouvé.
