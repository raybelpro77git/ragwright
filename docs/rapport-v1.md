# Rapport de la V1 : quel découpage pour des PDF techniques ?

30 décembre 2026

## Réponse courte

**Il faut couper à chaque titre, comme pour les notices de médicaments de la V0.** Sur 7 PDF techniques remplis de tableaux, cette stratégie trouve jusqu'à 72 questions sur 80. Un découpage à taille fixe en trouve 42 au mieux.

Le réglage retenu est l'essai 26 :

- couper à chaque titre ;
- 512 tokens au maximum par passage ;
- écrire seulement le nom du document devant chaque passage ;
- recopier l'en-tête d'un tableau quand il est coupé.

C'est le meilleur score, et les 80 réponses restent entières. D'autres réglages par titres sont presque aussi bons : on ne peut pas dire lequel est vraiment le meilleur.

**Le découpage n'est plus ce qui bloque.** Pour les 8 questions encore ratées, la recherche place d'autres passages avant le bon, qui n'est donc pas lu à temps.

## Pourquoi ces documents ?

La V0 portait sur des notices presque sans tableaux. Or un tableau pose un problème particulier. Voici une ligne d'un PDF, séparée de son en-tête :

`| VIN | 5V Input Voltage | −0.5 | 6.0 | V |`

On ne sait plus si 6.0 est le maximum ou une valeur habituelle.

## Les mots utilisés

Un RAG découpe les documents en **passages**, puis cherche les passages les plus proches d'une question. Un **token** est un petit morceau de texte lu par le modèle.

Chaque essai combine quatre réglages.

**1. La stratégie : où couper ?**

| Nom | Où elle coupe |
|---|---|
| Taille fixe | À intervalles réguliers, entre deux mots, sans regarder le sens |
| Récursif | Entre deux paragraphes si possible, sinon deux lignes, deux phrases ou deux mots |
| Par titres | À chaque titre du document, puis comme le récursif si la partie est trop longue |

**2. La taille maximale d'un passage :** 256, 512 ou 1 024 tokens.

**3. Le contexte : qu'écrit-on devant chaque passage ?** Soit le nom du document seul, soit son nom suivi de tous les titres : `Compute Module 4 > 3. Electrical and mechanical > 3.3. Electrical specification`.

**4. Les tableaux : comment les écrire ?**

| Nom | Ce que lit le modèle |
|---|---|
| Tel quel | `\| VIN \| 5V Input Voltage \| −0.5 \| 6.0 \| V \|` |
| En-têtes répétés | La même ligne, avec `\| Symbol \| Parameter \| Minimum \| Maximum \| Unit \|` recopié en haut du passage si le tableau est coupé |
| Lignes réécrites | `Symbol: VIN; Parameter: 5V Input Voltage; Minimum: −0.5; Maximum: 6.0; Unit: V` |

## Ce qui a été mesuré

- **Documents :** 7 fiches techniques Raspberry Pi en anglais, soit environ 840 pages et 860 tableaux. L'une d'elles, le RP2040, fait 614 pages.
- **Questions :** 80, dont 48 avec leur réponse dans un tableau. Une IA (Claude) les a écrites. Une personne les a relues une par une avec l'image de la page, avant tout découpage.
- **Recherche :** la même que dans la V0, `harrier-oss-v1-0.6b`, sans second modèle pour reclasser les passages (*reranker*).
- **Règle :** une question est trouvée si la réponse entière, avec les titres ou l'en-tête nécessaires pour la comprendre, est dans les 1 000 premiers tokens lus.

Les essais ont suivi un plan écrit d'avance, en quatre étapes. À chaque étape, le code garde les deux meilleurs essais et change un seul réglage. C'est plus rapide que de tout essayer, mais une bonne combinaison a pu être manquée.

## Résultats

### Où couper ?

Questions trouvées sur 80, avec le nom et les titres devant chaque passage, et les tableaux tels quels :

| Stratégie | 256 tokens | 512 tokens |
|---|---|---|
| Taille fixe | 42 | 37 |
| Récursif | 56 | 52 |
| **Par titres** | **65** | **66** |

| Comparaison, à 512 tokens | Gagnées | Perdues | Écart, intervalle à 95 % |
|---|---|---|---|
| Taille fixe → récursif | 21 | 6 | +6 à +25 |
| Récursif → par titres | 17 | 3 | +6 à +22 |
| Taille fixe → par titres | 31 | 2 | +20 à +38 |

Un score dépend des questions posées. On a donc tiré les questions au sort 10 000 fois et refait le classement à chaque fois (*bootstrap*). **Un essai par titres arrive premier dans tous les tirages.** Le seuil fixé avant les essais était de 90 %.

### Comment écrire les tableaux, et faut-il répéter les titres ?

Questions trouvées sur 80, par titres, à 512 tokens :

| Tableaux | Nom et titres | Nom seul |
|---|---|---|
| Tel quel | 66 | 70 |
| En-têtes répétés | 69 | **72** |
| Lignes réécrites | 71 | 69 |

- **Ne pas répéter les titres aide quand les tableaux sont laissés tels quels :** +4 questions, aucune perdue, intervalle de +1 à +8. Avec les autres façons d'écrire les tableaux, l'écart peut venir du hasard.
- **Les deux façons d'améliorer les tableaux font un peu mieux avec les titres répétés,** mais ces écarts peuvent venir du hasard. Il est impossible de dire laquelle est la meilleure.
- **Seuls les en-têtes répétés gardent les 80 réponses entières et compréhensibles,** contre 78 pour « tel quel » et 79 pour « lignes réécrites ».

Une explication possible pour les titres : en coupant par titres, un passage commence souvent déjà par le sien. Tous les répéter ajoute surtout du texte à lire. Cette explication n'a pas été vérifiée.

### Quelle taille ?

256 et 512 tokens donnent des scores trop proches pour choisir. Passer à 1 024 n'apporte aucun gain : 68 au lieu de 72, et 67 au lieu de 71.

## Ce qui échoue encore

Avec l'essai 26, 8 questions échouent, dont 7 sur un tableau. Leur réponse est entière dans un passage, mais la recherche place trop d'autres passages avant lui.

| Question | Ce que la recherche met devant | Place du bon passage |
|---|---|---|
| Quelle broche du RP2040 est GPIO13 ? | La description générale des broches | 15 |
| Quel signal I2C peut passer par la GPIO 2 du RP1 ? | Les chapitres qui expliquent l'I2C | 24 |
| Quel courant consomme le bloc PIO0 du RP2040 ? | La consommation d'autres cas d'usage, puis les explications sur les PIO | 10 |

Dans ces exemples, la recherche préfère un texte qui parle du sujet à un tableau de valeurs qui contient la réponse.

**Changer encore le découpage n'aiderait donc probablement pas beaucoup.** Les pistes suivantes concernent la recherche : reclasser les passages avec un second modèle, ou transformer la question avant de chercher.

## Ce que cela change pour l'agent

La règle à dépasser est maintenant fixée : **toujours couper par titres**.

Il reste peu à gagner avec le découpage seul : cette règle toute simple, avec les tableaux tels quels, trouve déjà 70 questions, contre 72 pour le meilleur essai. Un agent utile devra donc surtout **comprendre ce qui bloque**, et dire quand le découpage n'est plus le problème.

## Peut-on croire ces chiffres ?

- **Les essais de la V0 sont inchangés :** le nouveau code redonne les mêmes passages pour les 19 découpages.
- **Deux calculs différents sont d'accord** sur 1 196 résultats sur 1 200. Les 4 désaccords viennent du second calcul : il cherche les phrases mot pour mot, et retrouve la même phrase ailleurs dans un passage. L'en-tête `Bits | Description | Type | Reset`, par exemple, est répété des centaines de fois.

### Deux réponses oubliées, puis ajoutées

Les essais 1 à 14 ont montré que deux questions avaient une autre bonne réponse, que la mesure refusait. Pour ne favoriser aucun essai, toutes les questions ratées des 14 essais ont été vérifiées.

Une personne a validé ces deux ajouts, et les 14 essais ont été refaits (essais 15 à 28). La plupart des scores ont gagné 1 ou 2 questions, et les conclusions n'ont pas changé. Ce rapport utilise uniquement les essais 15 à 29.

**L'essai 29** (tableaux tels quels, nom seul) n'était pas dans le plan. Il a été ajouté après avoir vu les résultats, pour savoir d'où venait le gain.


## Limites

- **Tous les PDF viennent du même éditeur.** Leur sommaire donne des titres fiables, ce qui avantage le découpage par titres.
- **Le lecteur de PDF a été réglé pour ces documents.** Il peut échouer sur une autre mise en page.
- **L'extraction contient encore des erreurs.** Une personne a comparé 20 pages avec leur texte : 2 erreurs ont été trouvées et corrigées. Une autre, sur les en-têtes de 24 tableaux, avait échappé à ce contrôle. Une vingtaine de pages ne suffit donc pas à tout voir.
- **Les formules, les schémas et les images ne sont pas testés :** ils sont mal lus ou ignorés, et aucune question ne porte dessus.
- **80 questions, c'est peu.** Seuls les grands écarts sont sûrs.
- **Le réglage retenu a été choisi sur ces mêmes questions.** Son score est donc peut-être un peu optimiste. Les 40 questions cachées, sur 5 autres PDF, n'ont pas été utilisées.
- **D'autres bonnes réponses ont pu être oubliées.**

## Refaire ces résultats

```bash
uv run ragwright extraire
uv run ragwright recalculer --corpus pdf
uv run ragwright grille --corpus pdf
uv run ragwright comparer 17 26 --corpus pdf
uv run ragwright carte --corpus pdf
```

Les PDF ne sont pas dans ce dépôt : voir le [README](../README.md).
