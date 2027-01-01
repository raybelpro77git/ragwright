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
  /** Nom court du modèle qui cherche par le sens. */
  embeddings: string
  recherche: 'sens' | 'mots' | 'fusion'
  reranker: string
  relus: number
  combine: boolean
  lecture: number
  premiers: number
  constante: number
}

/** Réglages bruts d'un essai (src/ragwright/essais/modele.py). */
export interface Configuration {
  strategie: 'fixe' | 'recursif' | 'titres' | 'repere'
  taille: 128 | 256 | 512 | 1024 | null
  contexte: 'nom' | 'nom_et_titres'
  tableaux: 'tel_quel' | 'entetes_repetes' | 'lignes_reecrites'
  recherche: 'sens' | 'mots' | 'fusion'
  racines: boolean
  reranker: 'aucun' | 'bge' | 'qwen'
  combine: boolean
  consigne: string
  niveaux: 'lecture' | 'taille'
  lecture: 0 | 512 | 768 | 1000
  premiers: 0 | 1
  embeddings: string
}

export interface Essai {
  numero: number
  date: string
  raison: string
  reglages: { etape: string; valeur: string }[]
  trouvees: Trouvees
  etats: Partial<Record<Etat, number>>
  /** Place de la preuve, entre 0 et 1 (src/ragwright/mesure/places.py). */
  mrr: number
  /** Questions dont la preuve est dans les 1, 3 ou 5 premiers passages. */
  premiers: Record<1 | 3 | 5, number>
  schema_rag: Schema
  configuration: Configuration
  durees: Record<string, number>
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

/** Essai ou ajout d'un modèle, lancé depuis la page. « total » vaut 0 si on ne connaît pas la longueur de l'étape. */
export interface Travail {
  sorte: 'essai' | 'modele' | 'lecture' | 'questions' | 'reponse'
  groupe: string
  depart: number | null
  modele: string
  etat: 'en_cours' | 'fini' | 'arrete' | 'erreur'
  etape: string
  fait: number
  total: number
  secondes: number
  essai: number | null
  bilan: { trouvees: number; avant: number | null; gagnees: string[]; perdues: string[]; nette: boolean } | null
  reponse: ReponseLibre | null
  message: string
}

/** LLM qui peut répondre (src/ragwright/reponses/jury.py). */
export type NomLlm = 'ministral' | 'claude'
export type Limite = 500 | 1000 | 2000 | 4000

/** Ce qui s'est passé pour une réponse (src/ragwright/reponses/bilan.py). */
export type Cas =
  | 'REUSSIE'
  | 'CONTEXTE'
  | 'A_VERIFIER'
  | 'ERREUR_LLM'
  | 'TROP_PRUDENT'
  | 'INVENTEE'
  | 'HONNETE'
  | 'PIEGE_EVITE'
  | 'PIEGE_RATE'

/** Un LLM avec une limite de tokens. « recherche » : erreurs où la preuve n'était pas lue. */
export interface LigneMesure {
  modele: NomLlm
  nom: string
  limite: Limite
  lues: number
  justes: number
  sans_contexte: number
  a_verifier: number
  fausses: number
  prudentes: number
  recherche: number
  pieges: number
  pieges_evites: number
  secondes: number
}

/** Mesure faite une seule fois, avec les questions cachées : seulement des totaux. */
export interface LigneFinale {
  nom: string
  limite: number
  travail: number
  cachees: number
  questions: number
  lues: number
  erreurs_llm: number
  erreurs_recherche: number
}

/** « lignes » est vide si ce groupe n'a pas de réponses notées. */
export interface Mesures {
  essai: number | null
  questions: number
  lignes: LigneMesure[]
  finale: LigneFinale[]
}

export interface LigneReponse {
  id: string
  texte: string
  cas: Cas
  piege: boolean
  reussie: boolean
}

/** Passage donné au LLM. « pages » est l'adresse de ses pages du PDF, ou vide. */
export interface PassageMontre {
  numero: number
  titre: string
  document: string
  cite: boolean
  preuve: boolean
  morceaux: Morceau[]
  pages: string
}

/** « verdict » est vide si le LLM dit ne pas trouver. « preuves » : celles dont on peut montrer la page. */
export interface DetailReponse extends LigneReponse {
  attendu: string
  reponse: string
  trouve: boolean
  verdict: string
  appuyee: boolean
  analyse: string
  passages: PassageMontre[]
  preuves: number
  autres: NomLlm[]
}

export interface DemandeReponse {
  texte: string
  modele: NomLlm
  limite: Limite
  essai: number
  accord: boolean
}

/** Réponse à une question libre. « absents » : ses nombres qui ne sont pas dans la source citée. */
export interface ReponseLibre {
  texte: string
  modele: NomLlm
  nom: string
  limite: Limite
  essai: number
  reponse: string
  trouve: boolean
  probleme: string
  nombres: string[]
  absents: string[]
  secondes: number
  passages: PassageMontre[]
}

/** Modèle qui cherche par le sens (src/ragwright/mesure/modeles.py). Tailles en octets. */
export interface ModeleEmbeddings {
  nom: string
  version: string
  licence: string
  poids: number
  longueur: number
  ajoute: string | null
  memoire: number
  vitesse: number
}

export interface Carte {
  nom: string
  totale: number
  libre: number
}

/** Ce que ragwright a lu d'un modèle avant de le télécharger. « refus » vide : on peut l'ajouter. */
export interface Examen {
  modele: ModeleEmbeddings
  telechargement: number
  texte_question: string
  texte_passage: string
  place: number
  refus: string[]
  avertissements: string[]
}

export type EtapeProjet = 'lecture' | 'accord' | 'questions' | 'validation' | 'essai' | 'objectif' | 'pret'

/** Où en est un projet (src/ragwright/interface/projets.py). */
export interface EtatProjet {
  nom: string
  titre: string
  etape: EtapeProjet
  documents: { nom: string; pages: number; titres: number; tableaux: number; perdus: number }[]
  voulues: number
  ecrites: number
  jugees: number
  refusees: number
  a_revoir: number
  travail: number
  cachees: number
  premier: number | null
  /** Nom du modèle qui écrit les questions. */
  llm: string
}

/** Lit une adresse du serveur, ou explique pourquoi c'est impossible. */
async function lire<T>(adresse: string, options?: RequestInit): Promise<T> {
  let reponse: Response
  try {
    reponse = await fetch(adresse, options)
  } catch {
    throw new Error('Le serveur ne répond plus. Relance « uv run ragwright interface ».')
  }
  if (!reponse.ok) {
    const { detail } = await reponse.json().catch(() => ({ detail: '' }))
    // Un réglage inconnu est refusé avec une liste, pas avec une phrase
    const phrase = typeof detail === 'string' ? detail : ''
    throw new Error(`${phrase || `Le serveur a refusé la demande (${reponse.status})`}.`)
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

/** Pages d'un passage. L'adresse vient du serveur. */
export const lirePagesPassage = (adresse: string) => lire<PageMontree[]>(adresse)

export const lireMesures = (nom: string) => lire<Mesures>(`${adresser(nom)}/reponses`)

export const lireReponses = (nom: string, { modele, limite }: LigneMesure) =>
  lire<LigneReponse[]>(`${adresser(nom)}/reponses/${modele}/${limite}`)

export const lireReponse = (nom: string, { modele, limite }: LigneMesure, question: string) =>
  lire<DetailReponse>(`${adresser(nom)}/reponses/${modele}/${limite}/${encodeURIComponent(question)}`)

const envoyer = <T>(adresse: string, contenu: object) =>
  lire<T>(adresse, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(contenu),
  })

export const lireTravail = () => lire<Travail | null>('/api/travail')

export const poserQuestion = (nom: string, demande: DemandeReponse) =>
  envoyer<Travail>(`${adresser(nom)}/question`, demande)

export const arreterTravail = () => envoyer<Travail | null>('/api/travail/arret', {})

/** Lance un essai. La consigne de Qwen n'est pas envoyée : le serveur reprend celle du départ. */
export function lancerEssai(
  nom: string,
  { depart, configuration, raison }: { depart: number; configuration: Configuration; raison: string },
) {
  const { consigne: _, ...reglages } = configuration
  return envoyer<Travail>(`${adresser(nom)}/essais`, { depart, reglages, raison })
}

export const lireModeles = () => lire<{ carte: Carte | null; modeles: ModeleEmbeddings[] }>('/api/modeles')

export const examinerModele = (nom: string) => lire<Examen>(`/api/modeles/examen?nom=${encodeURIComponent(nom)}`)

export const ajouterModele = ({ nom, version }: ModeleEmbeddings) => envoyer<Travail>('/api/modeles', { nom, version })

const adresserProjet = (nom: string) => `/api/projets/${encodeURIComponent(nom)}`

/** Donne l'état d'un projet, ou null si ce groupe est fourni avec ragwright. */
export const lireProjet = (nom: string) => lire<EtatProjet | null>(adresserProjet(nom))

export const agirSurProjet = (nom: string, action: 'lecture' | 'questions' | 'essai') =>
  envoyer<Travail>(`${adresserProjet(nom)}/${action}`, {})

export const donnerAccord = (nom: string) => envoyer<null>(`${adresserProjet(nom)}/accord`, { accord: true })

export const ecrireObjectif = (nom: string, objectif: { trouvees: number; essais: number; raison: string }) =>
  envoyer<null>(`${adresserProjet(nom)}/objectif`, objectif)

/** Envoie un PDF au serveur local, qui crée le projet et commence à le lire. */
export function deposerPdf(pdf: File, choix: { titre: string; langue: string; tableaux: number; textes: number }) {
  const parametres = new URLSearchParams(Object.entries(choix).map(([nom, valeur]) => [nom, String(valeur)]))
  return lire<Travail>(`/api/projets?${parametres}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/pdf' },
    body: pdf,
  })
}
