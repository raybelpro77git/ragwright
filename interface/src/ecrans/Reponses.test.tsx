import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, expect, test, vi } from 'vitest'

import type { LigneMesure, ReponseLibre, Resultats, Travail } from '../api.ts'
import { choisirMesure, conseiller } from './cas.ts'
import { EcranPoser } from './Poser.tsx'

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

const mesure: LigneMesure = {
  modele: 'ministral', nom: 'Ministral 3 8B', limite: 1000, lues: 55, justes: 49, sans_contexte: 1, a_verifier: 0,
  fausses: 5, prudentes: 2, recherche: 4, pieges: 10, pieges_evites: 10, secondes: 2,
}
const meilleure: LigneMesure = { ...mesure, modele: 'claude', limite: 4000, justes: 59, fausses: 1, prudentes: 0, recherche: 0 }

test("montre la mesure de l'adresse, sinon la meilleure", () => {
  expect(choisirMesure([mesure, meilleure], 'ministral', 1000)).toBe(mesure)
  expect(choisirMesure([mesure, meilleure], 'ministral', 4000)).toBe(meilleure)
})

test('dit quelle étape fait perdre le plus de réponses', () => {
  expect(conseiller(mesure)).toContain('la lecture par le LLM')
  expect(conseiller({ ...mesure, recherche: 9 })).toContain('la recherche.')
  expect(conseiller({ ...mesure, recherche: 7 })).toContain('autant')
  expect(conseiller(meilleure)).toContain('trop peu')
  expect(conseiller({ ...meilleure, fausses: 0 })).toContain('rien')
})

const resultats = {
  nom: 'finance', titre: 'Rapports financiers', lancements: [],
  essais: [{ numero: 25, trouvees: { 500: 51, 1000: 55, 2000: 58 } }],
} as unknown as Resultats
const reponse: ReponseLibre = {
  texte: 'Quel est le BFR ?', modele: 'ministral', nom: 'Ministral 3 8B', limite: 1000, essai: 25, reponse: '175 millions.',
  trouve: true, probleme: '', nombres: ['175'], absents: [], secondes: 2.1,
  passages: [{ numero: 1, titre: 'BFR', document: 'Accor', cite: true, preuve: false, morceaux: [{ texte: 'BFR : 167', sorte: 'texte' }], pages: '' }],
}
const fini = { sorte: 'reponse', groupe: 'finance', etat: 'fini', reponse } as unknown as Travail
const bouton = (nom: string) => screen.getByRole<HTMLButtonElement>('button', { name: nom })

test("Claude ne reçoit rien tant que la case n'est pas cochée", async () => {
  const envois: unknown[] = []
  vi.stubGlobal('fetch', async (_: string, { body }: { body: string }) => {
    envois.push(JSON.parse(body))
    return { ok: true, json: async () => ({}) }
  })
  render(<EcranPoser resultats={resultats} travail={null} suivre={() => {}} />)
  fireEvent.change(screen.getByLabelText('Ta question'), { target: { value: 'Quel est le BFR ?' } })
  expect(bouton('Répondre').disabled).toBe(false)
  fireEvent.click(bouton('Claude Sonnet 5.6'))
  expect(bouton('Répondre').disabled).toBe(true)
  fireEvent.click(screen.getByRole('checkbox'))
  fireEvent.click(bouton('Répondre'))
  await waitFor(() => expect(envois).toHaveLength(1))
  expect(envois[0]).toEqual({ texte: 'Quel est le BFR ?', modele: 'claude', limite: 4000, essai: 25, accord: true })
})

test("une réponse libre prévient que personne ne l'a vérifiée", () => {
  render(<EcranPoser resultats={resultats} travail={fini} suivre={() => {}} />)
  expect(screen.getByText(/Personne ne sait encore/)).toBeTruthy()
  expect(screen.getByText(/BFR : 167/)).toBeTruthy()
  // Demander à Claude sans accord n'envoie rien
  fireEvent.click(bouton('Demander aussi à Claude'))
  expect(screen.getByRole('alert').textContent).toContain('Coche')
})

test("la première réponse reste quand on demande à l'autre LLM avec Répondre", async () => {
  vi.stubGlobal('fetch', async () => ({ ok: true, json: async () => ({}) }))
  let suivis = 0
  const page = (travail: Travail) => <EcranPoser resultats={resultats} travail={travail} suivre={() => suivis++} />
  const { rerender } = render(page(fini))
  fireEvent.click(bouton('Claude Sonnet 5.6'))
  fireEvent.click(screen.getByRole('checkbox'))
  fireEvent.click(bouton('Répondre'))
  await waitFor(() => expect(suivis).toBe(1))
  rerender(page({ ...fini, reponse: { ...reponse, modele: 'claude', nom: 'Claude Sonnet 5.6', reponse: '167 millions.' } }))
  expect(screen.getByText(/167 millions/)).toBeTruthy()
  expect(screen.getByText(/175 millions/)).toBeTruthy()
  // Ils ont lu les mêmes passages : ils ne sont montrés qu'une fois
  expect(screen.getByText('Ce que Claude et Ministral ont lu')).toBeTruthy()
  expect(screen.getAllByText(/BFR : 167/)).toHaveLength(1)
})

test('un nombre absent de la source est signalé', () => {
  const travail = { ...fini, reponse: { ...reponse, absents: ['175'] } }
  render(<EcranPoser resultats={resultats} travail={travail} suivre={() => {}} />)
  expect(screen.getByText(/Il manque 175/)).toBeTruthy()
})
