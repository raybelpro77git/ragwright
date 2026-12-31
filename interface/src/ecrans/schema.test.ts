import { expect, test } from 'vitest'

import type { Essai, PassageLu, Question } from '../api.ts'
import { ecarter } from './CheminPassages.tsx'
import { construireSchema, ecrireCalcul, marquer } from './schema.ts'

const essai = (schema: Partial<Essai['schema_rag']>) =>
  ({ schema_rag: { passages: 414, recherche: 'sens', reranker: '', relus: 50, combine: false, lecture: 0, premiers: 0, constante: 60, ...schema } }) as Essai

test('le schéma suit les réglages de chaque essai', () => {
  const noms = (e: Essai) => construireSchema(e).etapes.map((etape) => etape.nom)
  expect(noms(essai({}))).toEqual(['document', 'decoupage', 'vecteurs', 'question', 'harrier', 'lecture'])
  expect(noms(essai({ recherche: 'mots' }))).not.toContain('vecteurs')
  expect(noms(essai({ recherche: 'fusion', reranker: 'Qwen', combine: true })).slice(-6)).toEqual([
    'harrier', 'bm25', 'fusion', 'reranker', 'combinaison', 'lecture',
  ])
})

test('chaque lien relie deux étapes dessinées', () => {
  for (const recherche of ['sens', 'mots', 'fusion'] as const)
    for (const [reranker, combine] of [['', false], ['BGE', false], ['Qwen', true]] as const) {
      const { etapes, liens } = construireSchema(essai({ recherche, reranker, combine }))
      const noms = etapes.map((e) => e.nom)
      for (const lien of liens) expect(noms).toEqual(expect.arrayContaining([lien.de, lien.vers]))
    }
})

test('le calcul de la combinaison est celui des fiches', () => {
  expect(ecrireCalcul(60, [1, 10])).toBe('1 / (60 + 1) + 1 / (60 + 10) = 0,0307')
})

test("un passage non relu et un titre perdu sont signalés", () => {
  const passage = { rangs: { harrier: 69 }, gardes: 0, tokens: 36 } as unknown as PassageLu
  const question = { etat: 'titre_perdu' } as Question
  expect(marquer('reranker', passage, question, false)).toEqual({ texte: 'pas relu', ton: 'mal' })
  expect(marquer('decoupage', passage, question, false)?.ton).toBe('mal')
  expect(marquer('lecture', passage, question, false)?.texte).toBe('pas lu')
  // Avec le texte autour, le résultat se décide à la lecture
  expect(marquer('decoupage', passage, question, true)).toBeNull()
  expect(marquer('lecture', passage, question, true)?.texte).toBe('titre perdu')
})

test('les noms trop proches sont écartés dans le même ordre', () => {
  expect(ecarter([0, 5, 100], 20)).toEqual([0, 20, 100])
})
