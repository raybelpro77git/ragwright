import type { Cas, DetailReponse, LigneMesure } from '../api.ts'

/** Nom court de chaque cas, pour la liste. */
export const NOMS_CAS: Record<Cas, string> = {
  REUSSIE: 'juste',
  CONTEXTE: 'juste',
  A_VERIFIER: 'juste, à vérifier',
  ERREUR_LLM: 'erreur du LLM',
  TROP_PRUDENT: 'LLM trop prudent',
  INVENTEE: 'recherche, et inventée',
  HONNETE: 'recherche',
  PIEGE_EVITE: 'piège évité',
  PIEGE_RATE: 'piège raté',
}

const EXPLICATIONS: Record<Cas, string> = {
  REUSSIE: 'la preuve était dans les passages lus, et le LLM répond juste.',
  CONTEXTE: 'le LLM répond juste, mais il manquait un titre ou un en-tête pour comprendre la preuve.',
  A_VERIFIER:
    "aucune preuve connue n'était dans les passages lus. Le LLM a peut-être répondu de mémoire, ou un autre endroit du document répond aussi.",
  ERREUR_LLM: 'la preuve était dans les passages lus, mais le LLM ne répond pas juste.',
  TROP_PRUDENT: 'la preuve était dans les passages lus, mais le LLM dit ne pas trouver.',
  INVENTEE: "la recherche n'a pas apporté la preuve, et le LLM a répondu quand même.",
  HONNETE: "la recherche n'a pas apporté la preuve. Le LLM dit ne pas trouver, et il a raison.",
  PIEGE_EVITE: 'le document ne répond pas à cette question, et le LLM le dit.',
  PIEGE_RATE: 'le document ne répond pas à cette question, mais le LLM répond quand même.',
}

export const expliquerCas = ({ cas }: Pick<DetailReponse, 'cas'>) => EXPLICATIONS[cas]

/** « Claude Sonnet 5.6 » donne « Claude ». */
export const abreger = (nom: string) => nom.split(' ')[0]

export const ecrireTokens = (limite: number) => `${limite.toLocaleString('fr-FR')} tokens`

/** Donne le LLM et la limite à montrer : ceux de l'adresse, sinon les meilleurs. */
export function choisirMesure(lignes: LigneMesure[], modele: string, limite: number | null): LigneMesure {
  return (
    lignes.find((l) => l.modele === modele && l.limite === limite) ??
    lignes.reduce((meilleure, l) => (l.justes > meilleure.justes ? l : meilleure))
  )
}

/** Dit ce qui fait perdre le plus de réponses. */
export function conseiller({ fausses, prudentes, recherche }: LigneMesure): string {
  const llm = fausses + prudentes
  if (llm + recherche === 0) return 'rien sur ces questions. Il en faudrait de plus difficiles.'
  if (llm + recherche < 3) return "il reste trop peu d'erreurs ici pour le dire."
  if (llm === recherche) return 'la recherche et le LLM font perdre autant de réponses.'
  return recherche > llm
    ? 'la recherche. Le plus souvent, la preuve ne lui a pas été donnée.'
    : 'la lecture par le LLM. Le plus souvent, la preuve était devant lui.'
}
