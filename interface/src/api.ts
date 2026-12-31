/** Forme des données envoyées par le serveur (src/ragwright/interface/resultats.py). */

export type Etat = 'trouvee' | 'trop_loin' | 'titre_perdu' | 'reponse_coupee'

/** Questions trouvées pour chaque limite de tokens. */
export type Trouvees = Record<'500' | '1000' | '2000', number>

export interface Groupe {
  nom: string
  titre: string
  essais: number
}

/** Ce qui rend un essai différent du plus proche des précédents. */
export interface Changement {
  essai: number
  base: number | null
  details: string[]
}

export interface Essai {
  numero: number
  date: string
  raison: string
  reglages: { etape: string; valeur: string }[]
  trouvees: Trouvees
  etats: Partial<Record<Etat, number>>
}

export interface Lancement {
  nom: string
  mode: string
  date: string
  changements: Changement[]
  choisi: number
  atteint: boolean
  arret: string
  conclusion: string
}

export interface Finale {
  corrigee: boolean
  scores: { concurrent: string; trouvees: Trouvees }[]
  duels: { contre: string; gagnees: number; perdues: number; part: number }[]
  seuil: number
  verdict: string
}

export interface Resultats {
  nom: string
  titre: string
  questions: number
  objectif: number | null
  raison_objectif: string
  essais: Essai[]
  changements: Changement[]
  ecartes: number
  lancements: Lancement[]
  finales: Finale[]
}

/** Lit une adresse du serveur, ou explique pourquoi c'est impossible. */
async function lire<T>(adresse: string): Promise<T> {
  let reponse: Response
  try {
    reponse = await fetch(adresse)
  } catch {
    throw new Error('Le serveur ne répond plus. Relance « uv run ragwright interface ».')
  }
  if (!reponse.ok) throw new Error(`Le serveur a refusé la demande (${reponse.status}).`)
  return reponse.json()
}

export const lireGroupes = () => lire<Groupe[]>('/api/groupes')

export const lireResultats = (nom: string) =>
  lire<Resultats>(`/api/groupes/${encodeURIComponent(nom)}/resultats`)
