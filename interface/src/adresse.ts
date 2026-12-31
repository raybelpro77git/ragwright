import { useEffect, useState } from 'react'

/** Lit le groupe dans l'adresse : « #/habitation » donne « habitation ». */
function lireAdresse(): string {
  return decodeURIComponent(window.location.hash.replace(/^#\/?/, ''))
}

/** Le groupe affiché est dans l'adresse : recharger la page ou revenir en arrière le garde. */
export function useGroupe(): [string, (nom: string) => void] {
  const [groupe, setGroupe] = useState(lireAdresse)
  useEffect(() => {
    const suivre = () => setGroupe(lireAdresse())
    window.addEventListener('hashchange', suivre)
    return () => window.removeEventListener('hashchange', suivre)
  }, [])
  const changer = (nom: string) => {
    window.location.hash = `/${encodeURIComponent(nom)}`
  }
  return [groupe, changer]
}
