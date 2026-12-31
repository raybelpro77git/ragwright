# Essayer des réglages depuis l'interface

Écrit le 31 décembre 2026, après la validation de la maquette et avant le premier essai lancé depuis la page.

## Pourquoi

La V3 montre les résultats, mais il faut passer par le terminal pour en obtenir de nouveaux. La V4 permet d'essayer depuis la page : changer un réglage, ajouter un modèle, déposer un document.

## Les trois étapes

| Étape | Ce qu'on construit |
|---|---|
| V4.1 | **Nouvel essai :** partir d'un essai, changer un réglage, le lancer, suivre son avancement, l'arrêter |
| V4.2 | **Modèles :** ajouter un modèle de Hugging Face, vérifier qu'il tient sur la carte graphique, le comparer |
| V4.3 | **Nouveau projet :** déposer un PDF, créer les questions avec Claude Sonnet 5.6, les valider |

## Les règles

- **Un seul essai à la fois.** La carte graphique a 8 Go : deux essais ne tiendraient pas ensemble.
- **Le même code que dans le terminal.** La page appelle la même fonction. Elle ne calcule aucun score.
- **Un essai arrêté n'est pas enregistré.** Un résultat est complet, ou il n'existe pas.
- **Le hasard reste visible.** La page montre le nombre de réglages déjà essayés, et dit si un écart peut venir du hasard.
- **Les 1 000 tokens lus sont toujours comptés de la même façon,** avec le tokeniseur de harrier, quel que soit le modèle. Sinon, on comparerait des quantités de texte différentes.
- **Aucun modèle ne peut exécuter son propre code.** Ceux qui le demandent sont refusés, comme ceux dont les poids ne sont pas au format safetensors. La taille et la licence sont affichées avant le téléchargement.
- **Aucun passage n'est envoyé au modèle qui écrit les questions sans un accord,** donné pour chaque document.
- **Un autre site ne peut rien lancer.** Le serveur accepte une action seulement si elle vient de sa page.

## Les objectifs

1. Un essai lancé depuis la page donne le même résultat que depuis le terminal, question par question.
2. L'essai 4 du contrat d'habitation, refait avec le nouveau système de modèles, retrouve les mêmes 20 questions.
3. Un nouveau modèle est comparé, du téléchargement au résultat, sans toucher au code.
4. Un nouveau PDF va du dépôt au premier essai sans ouvrir le terminal, une fois l'interface lancée.

## Ce que la V4.2 ne fait pas

Elle ajoute seulement des modèles d'embeddings, ceux qui cherchent par le sens. Les modèles de relecture restent BGE et Qwen.

## La limite connue d'avance

La V4 permet d'essayer, pas de conclure. Les questions cachées ont déjà servi : il en faudra de nouvelles pour confirmer un réglage trouvé ici.
