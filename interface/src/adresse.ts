import { useEffect, useState } from 'react'

const ECRANS = ['resultats', 'questions', 'reponses', 'poser', 'architecture', 'nouvel-essai', 'modeles', 'projets'] as const
export type Ecran = (typeof ECRANS)[number]

/** Ce que la page montre. Tout est dans l'adresse : recharger ou revenir en arrière le garde. */
export interface Endroit {
  groupe: string
  ecran: Ecran
  essai: number | null
  question: string
  /** LLM et tokens lus, pour l'écran Réponses seulement. */
  modele: string
  limite: number | null
}

/**
 * « #/habitation/questions/4/q087 » donne le groupe, l'écran, l'essai et la question.
 * « #/finance/reponses/claude/1000/f037 » donne aussi le LLM et les tokens lus.
 */
export function lireAdresse(ancre: string): Endroit {
  const [groupe = '', ecran, ...suite] = ancre
    .replace(/^#\/?/, '')
    .split('/')
    .map(decodeURIComponent)
  if (ecran === 'reponses') {
    const [modele = '', limite, question = ''] = suite
    return { groupe, ecran, essai: null, question, modele, limite: Number(limite) || null }
  }
  const [essai, question = ''] = suite
  return {
    groupe,
    ecran: ECRANS.find((nom) => nom === ecran) ?? 'resultats',
    essai: Number(essai) || null,
    question,
    modele: '',
    limite: null,
  }
}

export function ecrireAdresse({ groupe, ecran, essai, question, modele, limite }: Endroit): string {
  const debut = ecran === 'reponses' ? (modele && limite ? [modele, String(limite)] : []) : essai ? [String(essai)] : []
  const parties = [groupe, ecran, ...debut, ...(debut.length && question ? [question] : [])]
  return `#/${parties.map(encodeURIComponent).join('/')}`
}

export function useEndroit(): [Endroit, (changement: Partial<Endroit>) => void] {
  const [endroit, setEndroit] = useState(() => lireAdresse(window.location.hash))
  useEffect(() => {
    const suivre = () => setEndroit(lireAdresse(window.location.hash))
    window.addEventListener('hashchange', suivre)
    return () => window.removeEventListener('hashchange', suivre)
  }, [])
  const aller = (changement: Partial<Endroit>) => {
    window.location.hash = ecrireAdresse({ ...endroit, ...changement })
  }
  return [endroit, aller]
}
