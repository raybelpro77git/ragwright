import type { Essai, Etat, Lancement, Question, Resultats } from '../api.ts'

export const NOMS_ETATS: Record<Etat, string> = {
  trouvee: 'trouvée',
  trop_loin: 'trop loin',
  titre_perdu: 'titre perdu',
  reponse_coupee: 'réponse coupée',
}

const NOMS_ETAPES: Record<string, string> = {
  sens: 'sens',
  bm25: 'BM25',
  fusion: 'sens et BM25 réunis',
  reranker: 'relecture',
  combinaison: 'combinaison',
}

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

/** Écrit un MRR avec deux décimales : 0,626 donne « 0,63 ». */
export function ecrireMrr(mrr: number): string {
  return mrr.toLocaleString('fr-FR', { minimumFractionDigits: 2, maximumFractionDigits: 2 })
}

export function majuscule(texte: string): string {
  return texte.charAt(0).toUpperCase() + texte.slice(1)
}

/** Donne le lancement de l'agent montré en premier : le premier fait seul, sinon le premier. */
export function lancementParDefaut(lancements: Lancement[]): Lancement | undefined {
  return lancements.find((l) => l.mode === 'auto') ?? lancements[0]
}

/** Donne l'essai à ouvrir : celui mis en avant dans l'écran Résultats. */
export function essaiParDefaut({ essais, lancements }: Resultats): number {
  return choisirEssai(essais, lancementParDefaut(lancements))?.numero ?? essais[0].numero
}

export const ordinal = (rang: number) => (rang === 1 ? '1er' : `${rang}e`)

/** Écrit la place d'un passage à chaque étape : « sens : 1er, relecture : 10e ». */
export function ecrireRangs(rangs: Record<string, number>): string {
  return Object.entries(rangs)
    .map(([etape, rang]) => `${NOMS_ETAPES[etape] ?? etape} : ${ordinal(rang)}`)
    .join(', ')
}

/** Écrit une taille : 1 191 586 416 octets donnent « 1,2 Go ». */
export const ecrireGo = (octets: number) =>
  `${(octets / 1e9).toLocaleString('fr-FR', { minimumFractionDigits: 1, maximumFractionDigits: 1 })} Go`

const nombre = (n: number) => n.toLocaleString('fr-FR')

/** Réunit des places : « 2 », « 2 et 4 ». */
function reunir(places: number[]): string {
  return places.length > 1
    ? `les passages ${places.slice(0, -1).join(', ')} et ${places.at(-1)}`
    : `le passage ${places[0]}`
}

export const citer = (texte: string) => `« ${texte.replace(/^[#\s■-]+|[\s:]+$/g, '')} »`

/** Dit ce qui s'est passé, seulement avec ce que la mesure a constaté. */
export function expliquer(question: Question): string {
  const { etat, place, tokens, limite, meilleur, non_lu, preuves, choisie } = question
  if (etat === 'trouvee')
    return `le bon passage est ${ordinal(place!)}. La réponse est lue en entier après ${nombre(tokens!)} tokens.`
  if (etat === 'trop_loin')
    return `le bon passage est ${ordinal(place!)}. Il faudrait lire ${nombre(tokens!)} tokens pour avoir la réponse, mais la limite est ${nombre(limite)}.`
  if (etat === 'reponse_coupee')
    return "aucun passage ne contient la réponse en entier : le découpage l'a coupée."
  const debut = non_lu
    ? `la réponse est dans le passage ${meilleur}, qui est classé trop loin pour être lu.`
    : `la réponse est lue dans le passage ${meilleur}.`
  const manques = preuves[choisie].elements
    .filter((e) => !e.present)
    .map((e) =>
      e.lu_dans.length > 0
        ? `${citer(e.texte)} (lu à part, dans ${reunir(e.lu_dans)})`
        : `${citer(e.texte)} (jamais lu)`,
    )
  // Deux problèmes à la fois : on dit lequel empêche de réussir dans tous les cas
  const fin = non_lu ? " Même bien classé, il n'aurait donc pas suffi." : ''
  return `${debut} Mais ce passage ne contient pas : ${manques.join(', ')}.${fin}`
}
