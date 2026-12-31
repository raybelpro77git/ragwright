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

/** Étapes du RAG. « lecture » : tokens lus autour d'un passage, ou 0. « constante » est ajoutée à chaque rang quand deux classements sont réunis. */
export interface Schema {
  passages: number
  recherche: 'sens' | 'mots' | 'fusion'
  reranker: string
  relus: number
  combine: boolean
  lecture: number
  premiers: number
  constante: number
}

export interface Essai {
  numero: number
  date: string
  raison: string
  reglages: { etape: string; valeur: string }[]
  trouvees: Trouvees
  etats: Partial<Record<Etat, number>>
  schema_rag: Schema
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

export interface LigneQuestion {
  id: string
  texte: string
  etat: Etat
}

/** Partie d'un texte lu. « contexte » : ce qu'il faut pour comprendre la réponse. */
export interface Morceau {
  texte: string
  sorte: 'texte' | 'reponse' | 'contexte'
}

/** « gardes » compte les tokens lus avant la limite : 0 si le passage n'est pas lu. */
export interface PassageLu {
  place: number
  titre: string
  document: string
  tokens: number
  gardes: number
  rangs: Record<string, number>
  morceaux: Morceau[]
  reponse: boolean
}

export interface Preuve {
  document: string
  reponse: string
  elements: { texte: string; present: boolean; lu_dans: number[] }[]
}

/** « choisie » est la place, dans « preuves », de celle qui explique le mieux le résultat. */
export interface Question {
  id: string
  texte: string
  attendu: string
  etat: Etat
  place: number | null
  tokens: number | null
  limite: number
  lus: PassageLu[]
  non_lu: PassageLu | null
  meilleur: number
  preuves: Preuve[]
  choisie: number
  explications: { lancement: string; origine: string; texte: string }[]
  pdf: boolean
  documents: number
}

export interface PageMontree {
  page: number
  image: string
  situee: boolean
}

/** Lit une adresse du serveur, ou explique pourquoi c'est impossible. */
async function lire<T>(adresse: string): Promise<T> {
  let reponse: Response
  try {
    reponse = await fetch(adresse)
  } catch {
    throw new Error('Le serveur ne répond plus. Relance « uv run ragwright interface ».')
  }
  if (!reponse.ok) {
    const { detail } = await reponse.json().catch(() => ({ detail: '' }))
    throw new Error(`${detail || `Le serveur a refusé la demande (${reponse.status})`}.`)
  }
  return reponse.json()
}

export const lireGroupes = () => lire<Groupe[]>('/api/groupes')

const adresser = (nom: string) => `/api/groupes/${encodeURIComponent(nom)}`

export const lireResultats = (nom: string) => lire<Resultats>(`${adresser(nom)}/resultats`)

export const lireQuestions = (nom: string, essai: number) =>
  lire<LigneQuestion[]>(`${adresser(nom)}/essais/${essai}/questions`)

export const lireQuestion = (nom: string, essai: number, question: string) =>
  lire<Question>(`${adresser(nom)}/essais/${essai}/questions/${encodeURIComponent(question)}`)

export const lirePages = (nom: string, question: string, preuve: number) =>
  lire<PageMontree[]>(
    `${adresser(nom)}/questions/${encodeURIComponent(question)}/preuves/${preuve}/pages`,
  )
