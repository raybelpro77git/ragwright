import { useEffect, useState } from 'react'

const ECRANS = ['resultats', 'questions', 'architecture', 'nouvel-essai', 'modeles', 'projets'] as const
export type Ecran = (typeof ECRANS)[number]

/** Ce que la page montre. Tout est dans l'adresse : recharger ou revenir en arrière le garde. */
export interface Endroit {
  groupe: string
  ecran: Ecran
  essai: number | null
  question: string
}

/** « #/habitation/questions/4/q087 » donne le groupe, l'écran, l'essai et la question. */
export function lireAdresse(ancre: string): Endroit {
  const [groupe = '', ecran, essai, question = ''] = ancre
    .replace(/^#\/?/, '')
    .split('/')
    .map(decodeURIComponent)
  return {
    groupe,
    ecran: ECRANS.find((nom) => nom === ecran) ?? 'resultats',
    essai: Number(essai) || null,
    question,
  }
}

export function ecrireAdresse({ groupe, ecran, essai, question }: Endroit): string {
  const parties = [groupe, ecran, ...(essai ? [String(essai)] : []), ...(essai && question ? [question] : [])]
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
