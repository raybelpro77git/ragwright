import { useCallback, useEffect, useRef, useState } from 'react'

import { lireTravail, type Travail } from './api.ts'

const ATTENTE = 700

/**
 * Suit l'essai en cours, même si la page a été rechargée.
 *
 * @param surFin Appelé une fois quand un essai suivi se termine.
 */
export function useTravail(surFin: () => void): [Travail | null, () => void] {
  const [travail, setTravail] = useState<Travail | null>(null)
  const [suivi, setSuivi] = useState(0)
  const finir = useRef(surFin)
  finir.current = surFin

  useEffect(() => {
    let actuel = true
    let minuteur = 0
    let courait = false
    const lire = async () => {
      try {
        const lu = await lireTravail()
        if (!actuel) return
        setTravail(lu)
        if (lu?.etat === 'en_cours') {
          courait = true
          minuteur = window.setTimeout(lire, ATTENTE)
        } else if (courait || suivi > 0) finir.current()
      } catch {
        // Le serveur est peut-être arrêté : on réessaie moins souvent
        if (actuel) minuteur = window.setTimeout(lire, 5 * ATTENTE)
      }
    }
    lire()
    return () => {
      actuel = false
      window.clearTimeout(minuteur)
    }
  }, [suivi])

  return [travail, useCallback(() => setSuivi((n) => n + 1), [])]
}
