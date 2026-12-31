import { useEffect, useState } from 'react'

/**
 * Lit des données du serveur, et relit quand la clé change.
 *
 * Une réponse lente ne remplace jamais celle d'une demande plus récente.
 */
export function useLecture<T>(cle: string, lire: () => Promise<T>) {
  const [etat, setEtat] = useState<{ cle: string; donnees?: T; erreur?: string }>({ cle: '' })
  useEffect(() => {
    if (!cle) return
    let actuel = true
    lire().then(
      (donnees) => actuel && setEtat({ cle, donnees }),
      (e: Error) => actuel && setEtat({ cle, erreur: e.message }),
    )
    return () => {
      actuel = false
    }
    // « lire » change à chaque affichage : la clé dit tout ce qui compte
  }, [cle])
  return etat.cle === cle ? { donnees: etat.donnees, erreur: etat.erreur } : {}
}
