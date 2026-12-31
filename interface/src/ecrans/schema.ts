import type { Essai, PassageLu, Question } from '../api.ts'
import { citer, NOMS_ETATS, ordinal } from './phrases.ts'

/** Étapes possibles du RAG. Celles qui classent ont le même nom que dans « rangs ». */
export type NomEtape =
  | 'document'
  | 'decoupage'
  | 'vecteurs'
  | 'index'
  | 'question'
  | 'harrier'
  | 'bm25'
  | 'fusion'
  | 'reranker'
  | 'combinaison'
  | 'lecture'

export interface Etape {
  nom: NomEtape
  titre: string
  resume: string
  /** Place dans le dessin : colonne et ligne, à partir de 0. */
  colonne: number
  ligne: number
}

export interface Lien {
  de: NomEtape
  vers: NomEtape
  /** Vrai pour le lien qui saute la relecture. */
  detour?: boolean
}

/** Donne les étapes de cet essai, dans l'ordre où on les suit, et leurs liens. */
export function construireSchema({ schema_rag: s }: Essai): { etapes: Etape[]; liens: Lien[] } {
  const sens = s.recherche !== 'mots'
  const mots = s.recherche !== 'sens'
  const deux = sens && mots
  // Avec deux recherches, la suite est dessinée entre les deux
  const suite = deux ? 1.5 : 1
  const etapes: Etape[] = [
    { nom: 'document', titre: 'Documents', resume: 'texte, titres, tableaux', colonne: 0, ligne: 0 },
    { nom: 'decoupage', titre: 'Découpage', resume: `${s.passages.toLocaleString('fr-FR')} passages`, colonne: 1, ligne: 0 },
  ]
  if (sens) etapes.push({ nom: 'vecteurs', titre: 'Vecteurs', resume: 'un par passage', colonne: 2, ligne: 0 })
  if (mots) etapes.push({ nom: 'index', titre: 'Index des mots', resume: 'où est chaque mot', colonne: 2, ligne: deux ? 3 : 0 })
  etapes.push({ nom: 'question', titre: 'Question', resume: 'posée au système', colonne: 0, ligne: suite })
  if (sens) etapes.push({ nom: 'harrier', titre: 'harrier', resume: 'cherche par le sens', colonne: 2, ligne: 1 })
  if (mots) etapes.push({ nom: 'bm25', titre: 'BM25', resume: 'cherche les mots exacts', colonne: 2, ligne: deux ? 2 : 1 })
  let colonne = 3
  const ajouter = (nom: NomEtape, titre: string, resume: string) => {
    etapes.push({ nom, titre, resume, colonne, ligne: suite })
    colonne += 1
  }
  if (deux) ajouter('fusion', 'Fusion', 'réunit les deux rangs')
  if (s.reranker) ajouter('reranker', s.reranker, `relit les ${s.relus} premiers`)
  if (s.combine) ajouter('combinaison', 'Combinaison', 'réunit les deux rangs')
  ajouter('lecture', 'Lecture', s.lecture ? `avec le texte autour, ${s.lecture} max` : '1 000 tokens au maximum')

  const liens: Lien[] = [{ de: 'document', vers: 'decoupage' }]
  if (sens) liens.push({ de: 'decoupage', vers: 'vecteurs' }, { de: 'vecteurs', vers: 'harrier' }, { de: 'question', vers: 'harrier' })
  if (mots) liens.push({ de: 'decoupage', vers: 'index' }, { de: 'index', vers: 'bm25' }, { de: 'question', vers: 'bm25' })
  const recherche: NomEtape = deux ? 'fusion' : sens ? 'harrier' : 'bm25'
  if (deux) liens.push({ de: 'harrier', vers: 'fusion' }, { de: 'bm25', vers: 'fusion' })
  if (s.reranker) liens.push({ de: recherche, vers: 'reranker' })
  if (s.combine)
    liens.push({ de: 'reranker', vers: 'combinaison' }, { de: recherche, vers: 'combinaison', detour: true }, { de: 'combinaison', vers: 'lecture' })
  else liens.push({ de: s.reranker ? 'reranker' : recherche, vers: 'lecture' })
  return { etapes, liens }
}

export interface Marque {
  texte: string
  ton: 'suivi' | 'bien' | 'mal'
}

/** Écrit ce que devient le passage suivi à une étape, ou rien si elle ne le change pas. */
export function marquer(nom: NomEtape, passage: PassageLu, question: Question, agrandi: boolean): Marque | null {
  const perdue = question.etat === 'titre_perdu' || question.etat === 'reponse_coupee'
  if (nom === 'decoupage') {
    // Le texte autour est ajouté à la lecture : on ne sait pas ce que valait le passage seul
    if (agrandi) return null
    return perdue
      ? { texte: NOMS_ETATS[question.etat], ton: 'mal' }
      : { texte: 'réponse entière', ton: 'bien' }
  }
  if (nom === 'lecture') {
    if (agrandi && perdue) return { texte: NOMS_ETATS[question.etat], ton: 'mal' }
    if (passage.gardes === 0) return { texte: 'pas lu', ton: 'mal' }
    return passage.gardes < passage.tokens
      ? { texte: 'coupé', ton: 'suivi' }
      : { texte: 'lu en entier', ton: 'suivi' }
  }
  if (!['harrier', 'bm25', 'fusion', 'reranker', 'combinaison'].includes(nom)) return null
  const rang = passage.rangs[nom]
  if (rang) return { texte: ecrirePlace(rang), ton: 'suivi' }
  return { texte: nom === 'reranker' ? 'pas relu' : 'aucun mot trouvé', ton: 'mal' }
}

/** Écrit le calcul qui réunit deux rangs : « 1 / (60 + 1) + 1 / (60 + 10) = 0,0307 ». */
export function ecrireCalcul(constante: number, rangs: (number | undefined)[]): string {
  const connus = rangs.filter((r) => r !== undefined)
  const total = connus.reduce((somme, r) => somme + 1 / (constante + r), 0)
  const termes = connus.map((r) => `1 / (${constante} + ${r})`).join(' + ')
  return `${termes} = ${total.toLocaleString('fr-FR', { minimumFractionDigits: 4, maximumFractionDigits: 4 })}`
}

/** Dit ce que le meilleur passage n'a pas, ou rien s'il est complet. */
function decrireManque(question: Question): string {
  if (question.etat === 'reponse_coupee') return 'la réponse est coupée : aucun passage ne la contient en entier.'
  if (question.etat !== 'titre_perdu') return ''
  const manques = question.preuves[question.choisie].elements.filter((e) => !e.present).map((e) => citer(e.texte))
  return `la réponse a été séparée de : ${manques.join(', ')}. Aucun passage ne contient tout.`
}

/** Explique une étape avec des mots simples, puis ce qu'elle fait au passage suivi. */
export function expliquerEtape(nom: NomEtape, passage: PassageLu, question: Question, essai: Essai): string[] {
  const s = essai.schema_rag
  const rang = passage.rangs
  const avant = s.recherche === 'fusion' ? rang.fusion : (rang.harrier ?? rang.bm25)
  switch (nom) {
    case 'document':
      return [
        question.documents > 1
          ? `${question.documents} documents ont été lus : leur texte, leurs titres et leurs tableaux.`
          : 'Le document a été lu : son texte, ses titres et ses tableaux.',
        'Cette étape est faite une seule fois, avant toutes les questions.',
      ]
    case 'decoupage': {
      const debut = `Le texte est coupé en ${s.passages.toLocaleString('fr-FR')} passages : ${essai.reglages[0].valeur}.`
      if (s.lecture) return [debut, 'Dans cet essai, le texte autour du passage est aussi lu. Une réponse coupée ici peut donc être réparée à la lecture.']
      const manque = decrireManque(question)
      if (manque) return [debut, `Pour cette question, ${manque} Cet essai ne lit pas le texte autour : la suite ne peut pas le réparer.`]
      return [debut, "Pour cette question, un passage contient la réponse et tout ce qu'il faut pour la comprendre. Le découpage a bien marché."]
    }
    case 'vecteurs':
      return ['harrier transforme chaque passage en une liste de nombres : son vecteur. Deux textes qui parlent de la même chose ont des vecteurs proches.', 'Cette étape est faite une seule fois.']
    case 'index':
      return ["L'index note dans quels passages se trouve chaque mot. BM25 s'en sert pour chercher vite.", 'Cette étape est faite une seule fois.']
    case 'question':
      return [question.texte, s.recherche === 'mots' ? 'Ses mots sont cherchés dans les passages.' : 'Elle est aussi transformée en vecteur par harrier, pour être comparée aux passages.']
    case 'harrier':
      return ['harrier compare le vecteur de la question à celui de chaque passage. Le plus proche est 1er.', `Le passage suivi est ${ordinal(rang.harrier)} sur ${s.passages.toLocaleString('fr-FR')}.`]
    case 'bm25':
      return ['BM25 cherche les mots de la question dans les passages. Un mot rare compte plus.', rang.bm25 ? `Le passage suivi est ${ordinal(rang.bm25)}.` : "Le passage suivi n'a aucun mot en commun avec la question."]
    case 'fusion':
      return ['Chaque recherche donne des points au passage selon son rang : plus il est haut, plus il en a. On additionne.', `Passage suivi : ${ecrireCalcul(s.constante, [rang.harrier, rang.bm25])}. Il devient ${ordinal(rang.fusion)}.`]
    case 'reranker':
      return [
        `${s.reranker} lit la question et chaque passage ensemble, mot par mot. C'est plus précis, mais plus lent : il relit seulement les ${s.relus} premiers.`,
        rang.reranker
          ? `Le passage suivi passe de la ${ecrirePlace(avant)} à la ${ecrirePlace(rang.reranker)}.`
          : `Le passage suivi était ${ordinal(avant)} : il n'a pas été relu et garde sa place.`,
      ]
    case 'combinaison':
      return [
        `La relecture ne décide pas seule : le rang d'avant compte autant que celui de ${s.reranker}. Un passage bien classé par un seul des deux garde donc une bonne place.`,
        rang.reranker
          ? `Passage suivi : ${ecrireCalcul(s.constante, [avant, rang.reranker])}. Il devient ${ordinal(rang.combinaison)}.`
          : `Le passage suivi n'a pas été relu : il reste après les ${s.relus} premiers, à la ${ecrirePlace(rang.combinaison)}.`,
      ]
    case 'lecture': {
      const avantLui = question.lus.filter((p) => p.place < passage.place).reduce((n, p) => n + p.tokens, 0)
      const manque = decrireManque(question)
      const agrandir = s.lecture
        ? [`Avant d'être lu, ${s.premiers ? 'le premier passage' : 'chaque passage'} est agrandi avec le texte qui l'entoure, jusqu'à ${s.lecture} tokens.${manque && ` Malgré cela, ${manque}`}`]
        : []
      const suivi =
        passage.gardes === 0
          ? `Le passage suivi est ${ordinal(passage.place)} : la limite est atteinte avant lui.`
          : `Le passage suivi est ${ordinal(passage.place)}. ${avantLui ? `${avantLui.toLocaleString('fr-FR')} tokens sont lus avant lui, puis` : 'On lit'} ${passage.gardes} de ses tokens.`
      return ['Les passages sont lus dans l\'ordre final, jusqu\'à 1 000 tokens. C\'est le texte qu\'un LLM recevrait pour répondre. ragwright s\'arrête ici : il mesure si la réponse est dedans.', ...agrandir, suivi]
    }
  }
}

const ecrirePlace = (rang: number) => (rang === 1 ? '1re place' : `${rang}e place`)
