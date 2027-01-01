import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, expect, test } from 'vitest'

import type { Configuration, Resultats } from '../api.ts'
import { EcranResultats } from './Resultats.tsx'
import { ecrireMrr, ecrirePart } from './phrases.ts'

afterEach(cleanup)

const configuration: Configuration = {
  strategie: 'titres', taille: 512, contexte: 'nom', tableaux: 'tel_quel', recherche: 'sens', racines: false,
  reranker: 'aucun', combine: false, consigne: '', niveaux: 'lecture', lecture: 0, premiers: 0, embeddings: 'microsoft/harrier-oss-v1-0.6b',
}
const vide = { configuration, durees: {}, etats: {}, mrr: 0.626, premiers: { 1: 4, 3: 6, 5: 7 }, reglages: [], date: '', raison: 'Raison', schema_rag: { passages: 10, recherche: 'sens' as const, reranker: '', relus: 50, combine: false, lecture: 0, premiers: 0, embeddings: 'microsoft/harrier-oss-v1-0.6b', constante: 60 } }
const changements = [
  { essai: 1, base: null, details: ['Par titres'] },
  { essai: 2, base: 1, details: ['Relecture : Qwen'] },
  { essai: 3, base: 2, details: ['Texte lu : 512'] },
]
const exemple: Resultats = {
  nom: 'maison',
  titre: 'Maison',
  questions: 10,
  objectif: 8,
  raison_objectif: '',
  ecartes: 0,
  changements,
  essais: [
    { ...vide, numero: 1, trouvees: { 500: 2, 1000: 5, 2000: 6 } },
    { ...vide, numero: 2, trouvees: { 500: 3, 1000: 7, 2000: 8 } },
    { ...vide, numero: 3, trouvees: { 500: 4, 1000: 9, 2000: 9 } },
  ],
  lancements: [
    {
      nom: 'auto-1', mode: 'auto', date: '', changements: changements.slice(0, 2), choisi: 2, atteint: false,
      arret: '1 essai fait', conclusion: 'Le début.\n\nLa suite.',
    },
  ],
  finales: [],
}

test("montre d'abord les essais de l'agent, puis tous les essais", () => {
  render(<EcranResultats resultats={exemple} voirQuestions={() => {}} partirDe={() => {}} />)
  expect(screen.getByRole('heading', { level: 1 }).textContent).toBe(
    "L'agent trouve 7 questions sur 10. L'objectif était 8.",
  )
  expect(screen.getAllByRole('row')).toHaveLength(3)
  fireEvent.click(screen.getByRole('button', { name: 'Tous les essais' }))
  expect(screen.getByRole('heading', { level: 1 }).textContent).toContain('trouve 9 questions')
  expect(screen.getAllByRole('row')).toHaveLength(4)
})

test("un clic sur une ligne montre le réglage de l'essai", () => {
  render(<EcranResultats resultats={exemple} voirQuestions={() => {}} partirDe={() => {}} />)
  expect(screen.getByRole('heading', { name: 'Essai 2' })).toBeTruthy()
  fireEvent.click(screen.getByRole('button', { name: "Voir le réglage de l'essai 1" }))
  expect(screen.getByRole('heading', { name: 'Essai 1' })).toBeTruthy()
})

test("la conclusion de l'agent s'ouvre en entier", () => {
  render(<EcranResultats resultats={exemple} voirQuestions={() => {}} partirDe={() => {}} />)
  expect(screen.queryByText(/La suite/)).toBeNull()
  fireEvent.click(screen.getByRole('button', { name: 'Lire la suite' }))
  expect(screen.getByText(/La suite/)).toBeTruthy()
})

test('le MRR est écrit en français, dans le tableau et dans le détail', () => {
  expect(ecrireMrr(0.5)).toBe('0,50')
  render(<EcranResultats resultats={exemple} voirQuestions={() => {}} partirDe={() => {}} />)
  expect(screen.getAllByText('0,63')).toHaveLength(2)
  expect(screen.getByText(/trois premiers pour 6/).textContent).toContain('MRR : 0,63')
})

test('les pourcentages sont écrits en français', () => {
  expect(ecrirePart(0.5052)).toBe('50,5 %')
})
