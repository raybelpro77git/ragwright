import { expect, test } from 'vitest'

import type { Configuration, Essai, ModeleEmbeddings } from '../api.ts'
import { creerLignes, estimerDuree, estUtile, HARRIER, trouverChangements, trouverPareil } from './reglages.ts'

const depart: Configuration = {
  strategie: 'titres', taille: 512, contexte: 'nom_et_titres', tableaux: 'entetes_repetes', recherche: 'sens',
  racines: false, reranker: 'qwen', combine: true, consigne: '', niveaux: 'lecture', lecture: 0, premiers: 0,
  embeddings: HARRIER,
}
const LIGNES = creerLignes([HARRIER, 'auteur/autre'].map((nom) => ({ nom }) as ModeleEmbeddings))
const essai = (numero: number, c: Partial<Configuration>, durees = {}) =>
  ({ numero, configuration: { ...depart, ...c }, durees }) as unknown as Essai
const noms = (c: Partial<Configuration>) => trouverChangements(LIGNES, depart, { ...depart, ...c }).map((l) => l.titre)

test('un clic ne compte que pour un changement', () => {
  expect(noms({})).toEqual([])
  expect(noms({ reranker: 'bge' })).toEqual(['Relecture'])
  // Ces choix fixent aussi un second réglage, qui en dépend
  expect(noms({ reranker: 'aucun', combine: false })).toEqual(['Relecture'])
  expect(noms({ recherche: 'fusion', racines: true })).toEqual(['Recherche'])
  expect(noms({ taille: 256, reranker: 'bge' })).toEqual(['Taille maximale', 'Relecture'])
})

test('changer de modèle est un seul changement', () => {
  expect(noms({ embeddings: 'auteur/autre' })).toEqual(['Modèle du sens'])
  expect(noms({ recherche: 'mots', racines: true })).toEqual(['Recherche'])
  const essais = [essai(4, {}, { reranker: 30 })]
  expect(estimerDuree(essais, { ...depart, embeddings: 'auteur/autre' })).toContain('nouveaux vecteurs')
})

test("un réglage sans effet n'est pas montré", () => {
  const ordre = LIGNES.find((l) => l.titre === 'Ordre final')!
  expect(estUtile(ordre, { ...depart, reranker: 'aucun' })).toBe(false)
})

test('un essai déjà fait est reconnu, avec sa consigne', () => {
  const essais = [essai(4, {}), essai(9, { consigne: 'autre' })]
  expect(trouverPareil(essais, depart)?.numero).toBe(4)
  expect(trouverPareil(essais, { ...depart, consigne: 'autre' })?.numero).toBe(9)
  expect(trouverPareil(essais, { ...depart, reranker: 'bge' })).toBeUndefined()
})

test('la durée vient des essais du même modèle', () => {
  const essais = [essai(4, {}, { reranker: 30.64 }), essai(9, { lecture: 512 })]
  expect(estimerDuree(essais, depart)).toContain('Environ 40 secondes.')
  expect(estimerDuree(essais, { ...depart, taille: 256 })).toContain('nouveaux vecteurs')
  expect(estimerDuree(essais, { ...depart, reranker: 'bge' })).toContain('inconnue')
})
