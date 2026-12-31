import type { Essai, Lancement, Resultats } from '../api.ts'

/** Donne l'essai mis en avant : celui gardé par l'agent, sinon le meilleur, puis le plus ancien. */
export function choisirEssai(essais: Essai[], lancement?: Lancement): Essai | undefined {
  if (lancement) return essais.find((e) => e.numero === lancement.choisi)
  return essais.reduce<Essai | undefined>(
    (meilleur, e) => (!meilleur || e.trouvees[1000] > meilleur.trouvees[1000] ? e : meilleur),
    undefined,
  )
}

/** Écrit le résultat principal en une phrase, avec l'objectif s'il y en a un. */
export function ecrireTitre(resultats: Resultats, essai: Essai, lancement?: Lancement): string {
  const qui = lancement ? "L'agent" : 'Le meilleur essai'
  const score = `${qui} trouve ${essai.trouvees[1000]} questions sur ${resultats.questions}.`
  const { objectif } = resultats
  if (objectif === null) return score
  return `${score} L'objectif était ${objectif}.`
}

/** Nomme un lancement de l'agent. Le numéro n'apparaît que s'il y en a plusieurs. */
export function nommerLancement(lancement: Lancement, tous: Lancement[]): string {
  if (lancement.mode === 'guide') return 'Agent guidé'
  const autos = tous.filter((l) => l.mode === 'auto')
  return autos.length > 1 ? `Agent, lancement ${lancement.nom.replace(/\D/g, '')}` : 'Agent'
}

/** Écrit une part de 0 à 1 en pourcentage français : 0,5052 donne « 50,5 % ». */
export function ecrirePart(part: number): string {
  return `${(part * 100).toLocaleString('fr-FR', { maximumFractionDigits: 1 })} %`
}

export function majuscule(texte: string): string {
  return texte.charAt(0).toUpperCase() + texte.slice(1)
}
