import type { Configuration, Essai } from '../api.ts'

export type NomReglage = Exclude<keyof Configuration, 'consigne' | 'strategie'> | 'strategie'

export interface Choix {
  nom: string
  /** Réglages que ce choix fixe. Un choix simple n'en fixe qu'un. */
  valeurs: Partial<Configuration>
}

export interface Ligne {
  titre: string
  aide: string
  choix: Choix[]
  avance?: boolean
}

/** Tous les réglages de la page, dans l'ordre des étapes du RAG. */
export const LIGNES: Ligne[] = [
  {
    titre: 'Découpage',
    aide: 'où couper le texte',
    choix: [
      { nom: 'par titres', valeurs: { strategie: 'titres' } },
      { nom: 'récursif', valeurs: { strategie: 'recursif' } },
      { nom: 'taille fixe', valeurs: { strategie: 'fixe' } },
    ],
  },
  {
    titre: 'Taille maximale',
    aide: 'tokens par passage',
    choix: ([128, 256, 512, 1024] as const).map((taille) => ({
      nom: taille.toLocaleString('fr-FR'),
      valeurs: { taille },
    })),
  },
  {
    titre: 'Devant chaque passage',
    aide: 'écrit avant le texte',
    choix: [
      { nom: 'nom', valeurs: { contexte: 'nom' } },
      { nom: 'nom et titres', valeurs: { contexte: 'nom_et_titres' } },
    ],
  },
  {
    titre: 'Tableaux',
    aide: 'comment les écrire',
    choix: [
      { nom: 'tels quels', valeurs: { tableaux: 'tel_quel' } },
      { nom: 'en-têtes répétés', valeurs: { tableaux: 'entetes_repetes' } },
      { nom: 'lignes réécrites', valeurs: { tableaux: 'lignes_reecrites' } },
    ],
  },
  {
    titre: 'Recherche',
    aide: 'par le sens ou les mots',
    choix: [
      { nom: 'harrier', valeurs: { recherche: 'sens', racines: false } },
      { nom: 'BM25', valeurs: { recherche: 'mots', racines: true } },
      { nom: 'les deux', valeurs: { recherche: 'fusion', racines: true } },
    ],
  },
  {
    titre: 'Relecture',
    aide: 'les 50 premiers passages',
    choix: [
      { nom: 'aucune', valeurs: { reranker: 'aucun', combine: false } },
      { nom: 'BGE', valeurs: { reranker: 'bge' } },
      { nom: 'Qwen', valeurs: { reranker: 'qwen' } },
    ],
  },
  {
    titre: 'Ordre final',
    aide: 'après la relecture',
    choix: [
      { nom: 'relecture seule', valeurs: { combine: false } },
      { nom: 'combiné avec la recherche', valeurs: { combine: true } },
    ],
  },
  {
    titre: 'Mots de BM25',
    aide: 'pour les pluriels, par exemple',
    avance: true,
    choix: [
      { nom: 'exacts', valeurs: { racines: false } },
      { nom: 'réduits à leur racine', valeurs: { racines: true } },
    ],
  },
  {
    titre: 'Niveaux des titres',
    aide: "d'où ils viennent",
    avance: true,
    choix: [
      { nom: 'lecture du PDF', valeurs: { niveaux: 'lecture' } },
      { nom: 'taille des lettres', valeurs: { niveaux: 'taille' } },
    ],
  },
  {
    titre: 'Texte lu',
    aide: 'autour du passage trouvé',
    avance: true,
    choix: [
      { nom: 'le passage seul', valeurs: { lecture: 0, premiers: 0 } },
      { nom: 'le premier agrandi à 512', valeurs: { lecture: 512, premiers: 1 } },
      { nom: 'tous agrandis à 512', valeurs: { lecture: 512, premiers: 0 } },
      { nom: 'tous agrandis à 1 000', valeurs: { lecture: 1000, premiers: 0 } },
    ],
  },
]

/** Dit si une ligne a un effet avec ces réglages. */
export function estUtile(ligne: Ligne, c: Configuration): boolean {
  if (ligne.titre === 'Ordre final') return c.reranker !== 'aucun'
  if (ligne.titre === 'Mots de BM25') return c.recherche !== 'sens'
  return true
}

export function estChoisi({ valeurs }: Choix, c: Configuration): boolean {
  const cles = Object.keys(valeurs) as (keyof Configuration)[]
  // « racines » a sa propre ligne : la recherche reste choisie si on la change
  return cles.every((cle) => (cle === 'racines' && cles.length > 1) || (cle === 'combine' && cles.length > 1) || c[cle] === valeurs[cle])
}

/** Donne les lignes dont le choix n'est plus celui de l'essai de départ. */
export function trouverChangements(depart: Configuration, c: Configuration): Ligne[] {
  return LIGNES.filter((ligne) => {
    if (!estUtile(ligne, c)) return false
    // « Ordre final » apparaît avec la relecture : ce n'est pas un second changement
    if (!estUtile(ligne, depart)) return false
    return ligne.choix.findIndex((x) => estChoisi(x, c)) !== ligne.choix.findIndex((x) => estChoisi(x, depart))
  })
}

/** Donne l'essai qui a déjà ces réglages. La consigne de Qwen suit l'essai de départ. */
export function trouverPareil(essais: Essai[], c: Configuration): Essai | undefined {
  const voulu = { ...c, consigne: c.reranker === 'qwen' ? c.consigne : '' }
  const cles = Object.keys(voulu) as (keyof Configuration)[]
  return essais.find((e) => cles.every((cle) => e.configuration[cle] === voulu[cle]))
}

const DECOUPAGE = ['strategie', 'taille', 'contexte', 'tableaux', 'niveaux'] as const

/** Estime la durée d'un essai, à partir des essais déjà faits sur ces documents. */
export function estimerDuree(essais: Essai[], c: Configuration): string {
  // Certains essais reprennent la relecture d'un autre : ils n'ont pas de durée
  const relecture = essais.findLast((e) => e.configuration.reranker === c.reranker && e.durees.reranker)?.durees.reranker ?? 0
  const connue = c.reranker === 'aucun' || relecture > 0
  const nouveaux =
    c.recherche !== 'mots' &&
    !essais.some((e) => e.configuration.recherche !== 'mots' && DECOUPAGE.every((cle) => e.configuration[cle] === c[cle]))
  const vecteurs = nouveaux ? ', plus le temps de calculer de nouveaux vecteurs' : ''
  if (!connue) return `Durée inconnue : ce modèle n'a jamais été utilisé ici${vecteurs}.`
  const secondes = Math.max(5, Math.ceil(relecture / 10) * 10)
  return `Environ ${secondes} secondes${vecteurs}. Le premier essai charge aussi les modèles.`
}
