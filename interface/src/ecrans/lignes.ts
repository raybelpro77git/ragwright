import type { Morceau } from '../api.ts'

export type Ligne =
  | { sorte: 'texte' | 'titre'; morceaux: Morceau[] }
  | { sorte: 'tableau'; rangees: Morceau[][][] }

const lireTexte = (morceaux: Morceau[]) => morceaux.map((m) => m.texte).join('')

/** Coupe des morceaux à chaque signe, sans perdre leur couleur. */
function couper(morceaux: Morceau[], signe: string): Morceau[][] {
  const parties: Morceau[][] = [[]]
  for (const { texte, sorte } of morceaux) {
    texte.split(signe).forEach((bout, i) => {
      if (i > 0) parties.push([])
      if (bout) parties[parties.length - 1].push({ texte: bout, sorte })
    })
  }
  return parties
}

function lireRangee(ligne: Morceau[]): Morceau[][] {
  // « | a | b | » a un bout vide de chaque côté
  return couper(ligne, '|').slice(1, -1)
}

/** Range un texte en lignes, en titres et en tableaux, pour l'afficher proprement. */
export function rangerLignes(morceaux: Morceau[]): Ligne[] {
  const lignes: Ligne[] = []
  for (const ligne of couper(morceaux, '\n')) {
    const texte = lireTexte(ligne).trim()
    if (!texte) continue
    if (texte.startsWith('|') && texte.endsWith('|') && texte.length > 1) {
      // « |---|---| » sépare l'en-tête du reste : ce n'est pas une rangée
      if (/^[|\s:-]+$/.test(texte) && texte.includes('-')) continue
      const derniere = lignes.at(-1)
      if (derniere?.sorte === 'tableau') derniere.rangees.push(lireRangee(ligne))
      else lignes.push({ sorte: 'tableau', rangees: [lireRangee(ligne)] })
    } else {
      lignes.push({ sorte: /^#+\s/.test(texte) ? 'titre' : 'texte', morceaux: ligne })
    }
  }
  return lignes
}
