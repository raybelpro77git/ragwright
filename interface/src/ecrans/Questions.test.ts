import { expect, test } from 'vitest'

import { ecrireAdresse, lireAdresse } from '../adresse.ts'
import type { Question } from '../api.ts'
import { rangerLignes } from './lignes.ts'
import { ecrireRangs, expliquer } from './phrases.ts'

const passage = { titre: 'Liste', document: 'D', tokens: 300, gardes: 300, rangs: {}, morceaux: [] }
const question: Question = {
  id: 'q1', texte: '?', attendu: '', etat: 'titre_perdu', place: null, tokens: null, limite: 1000,
  lus: [{ ...passage, place: 1, reponse: true }, { ...passage, place: 4, reponse: false }],
  non_lu: null, meilleur: 1, choisie: 0, explications: [], pdf: false, documents: 1,
  preuves: [
    {
      document: 'D', reponse: 'Oui',
      elements: [
        { texte: '# Vol :', present: false, lu_dans: [4] },
        { texte: 'Annonce', present: true, lu_dans: [] },
      ],
    },
  ],
}

test('un titre perdu est nommé, avec le passage où il est lu', () => {
  expect(expliquer(question)).toBe(
    'la réponse est lue dans le passage 1. Mais ce passage ne contient pas : « Vol » (lu à part, dans le passage 4).',
  )
})

test('un titre perdu et trop loin dit que bien classer ne suffirait pas', () => {
  const nonLu = { ...passage, place: 8, reponse: true, gardes: 0 }
  const texte = expliquer({ ...question, lus: [], non_lu: nonLu, meilleur: 8 })
  expect(texte).toContain('dans le passage 8, qui est classé trop loin')
  expect(texte).toContain("Même bien classé, il n'aurait donc pas suffi.")
})

test('un tableau garde ses cellules et ses couleurs', () => {
  const lignes = rangerLignes([
    { texte: '# Titre\n| a | b |\n|---|---|\n', sorte: 'texte' },
    { texte: '| c | d |', sorte: 'reponse' },
  ])
  expect(lignes.map((l) => l.sorte)).toEqual(['titre', 'tableau'])
  const tableau = lignes[1]
  if (tableau.sorte !== 'tableau') throw new Error('tableau attendu')
  expect(tableau.rangees).toHaveLength(2)
  expect(tableau.rangees[1][1]).toEqual([{ texte: ' d ', sorte: 'reponse' }])
})

test("l'adresse retrouve la même question", () => {
  const endroit = { groupe: 'maison', ecran: 'questions', essai: 4, question: 'q1', modele: '', limite: null } as const
  expect(ecrireAdresse(endroit)).toBe('#/maison/questions/4/q1')
  expect(lireAdresse(ecrireAdresse(endroit))).toEqual(endroit)
  const reponse = { ...endroit, ecran: 'reponses', essai: null, modele: 'claude', limite: 1000 } as const
  expect(ecrireAdresse(reponse)).toBe('#/maison/reponses/claude/1000/q1')
  expect(lireAdresse(ecrireAdresse(reponse))).toEqual(reponse)
})

test('les places sont écrites en français', () => {
  expect(ecrireRangs({ sens: 1, reranker: 10 })).toBe('sens : 1er, relecture : 10e')
})
