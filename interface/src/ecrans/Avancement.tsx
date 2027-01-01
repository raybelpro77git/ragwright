import Alert from '@mui/material/Alert'
import Box from '@mui/material/Box'
import Button from '@mui/material/Button'
import LinearProgress from '@mui/material/LinearProgress'
import Paper from '@mui/material/Paper'
import Typography from '@mui/material/Typography'
import { useState } from 'react'

import { arreterTravail, type Travail } from '../api.ts'
import { ecrireGo } from './phrases.ts'

export const NOMS_ETAPES: Record<string, string> = {
  preparation: 'Préparation',
  decoupage: 'Découpage et contrôles',
  vecteurs: 'Vecteurs',
  recherche: 'Recherche',
  relecture: 'Relecture',
  mesure: 'Mesure',
  telechargement: 'Téléchargement',
  verification: 'Vérification',
  lecture: 'Lecture du PDF',
  controle: 'Recherche des mots perdus',
  ecriture: 'Écriture des questions',
  passages: 'Recherche des passages proches',
  preuves: "Recherche d'autres réponses",
  reponse: 'Réponse du LLM',
}
const ORDRES = {
  essai: ['preparation', 'decoupage', 'vecteurs', 'recherche', 'relecture', 'mesure'],
  modele: ['preparation', 'telechargement', 'verification'],
  lecture: ['preparation', 'lecture', 'controle'],
  questions: ['preparation', 'ecriture', 'passages', 'preuves', 'verification'],
  reponse: ['preparation', 'decoupage', 'vecteurs', 'recherche', 'relecture', 'reponse'],
}

const ARRETS = {
  essai: "Essai arrêté. Rien n'a été enregistré.",
  modele: "Ajout arrêté. Le modèle n'est pas dans ta liste.",
  lecture: "Lecture arrêtée. Tu peux la relancer.",
  questions: "Écriture arrêtée. Ce qui est fait est gardé.",
  reponse: 'Question arrêtée.',
}
const TITRES = { essai: 'Essai en cours', modele: '', lecture: 'Lecture en cours', questions: 'Écriture des questions en cours', reponse: 'Réponse en cours' }
const CONSEILS = {
  essai: "Tu peux changer d'écran : l'essai continue. Un essai arrêté n'est pas enregistré.",
  modele: "Tu peux changer d'écran : le travail continue. Un téléchargement arrêté reprendra où il en était.",
  lecture: "Tu peux changer d'écran : la lecture continue. Elle peut durer plusieurs minutes, et l'arrêt attend sa fin.",
  reponse: "La première question est plus longue : il faut charger les modèles.",
  questions: "Tu peux changer d'écran : le travail continue. S'il est arrêté, il reprendra où il en était.",
}

const compter = ({ etape, fait, total }: Travail) =>
  etape === 'telechargement' ? `${ecrireGo(fait)} sur ${ecrireGo(total)}` : `${fait} questions sur ${total}`

/** Étapes de l'essai en cours. Celles qui ne servent pas sont simplement passées. */
function Etapes({ travail }: { travail: Travail }) {
  const ordre = ORDRES[travail.sorte]
  const rang = ordre.indexOf(travail.etape)
  return (
    <Box component="ol" sx={{ listStyle: 'none', m: 0, mt: 1.5, p: 0, display: 'grid', gap: 1.25 }}>
      {ordre.map((etape, i) => (
        <Box component="li" key={etape} aria-current={i === rang ? 'step' : undefined}>
          <Box
            sx={{
              display: 'flex',
              justifyContent: 'space-between',
              gap: 2,
              fontWeight: i === rang ? 700 : 400,
              color: i > rang ? 'text.secondary' : undefined,
            }}
          >
            <span>{NOMS_ETAPES[etape]}</span>
            <span>
              {i < rang ? 'fini' : i > rang ? 'à venir' : travail.total > 1 ? compter(travail) : 'en cours'}
            </span>
          </Box>
          {i === rang && (
            <LinearProgress
              color="secondary"
              aria-label={NOMS_ETAPES[etape]}
              variant={travail.total ? 'determinate' : 'indeterminate'}
              value={travail.total ? (100 * travail.fait) / travail.total : undefined}
              sx={{ height: 12, mt: 0.75, bgcolor: '#dfe5ea' }}
            />
          )}
        </Box>
      ))}
    </Box>
  )
}

interface Props {
  travail: Travail
  voirQuestion?: (essai: number, question: string) => void
  voirResultats?: (essai: number) => void
}

/** Ce que devient l'essai lancé : son avancement, puis son résultat. */
export function Avancement({ travail, voirQuestion, voirResultats }: Props) {
  const [arret, setArret] = useState(false)
  const { bilan, essai } = travail
  const modele = travail.sorte === 'modele'
  if (travail.etat === 'en_cours')
    return (
      <Paper sx={{ p: 3 }}>
        <Typography variant="h2">{modele ? `Ajout de ${travail.modele}` : TITRES[travail.sorte]}</Typography>
        <Typography color="textSecondary">Depuis {Math.round(travail.secondes)} secondes</Typography>
        <Etapes travail={travail} />
        <Button
          variant="outlined"
          disabled={arret}
          onClick={() => {
            setArret(true)
            arreterTravail().catch(() => setArret(false))
          }}
          sx={{ mt: 2 }}
        >
          {arret ? 'Arrêt demandé…' : 'Arrêter'}
        </Button>
        <Typography color="textSecondary" sx={{ mt: 1.5 }}>
          {CONSEILS[travail.sorte]}
        </Typography>
      </Paper>
    )
  if (travail.etat === 'arrete') 
    return <Alert severity="info">{ARRETS[travail.sorte]}</Alert>
  if (modele && travail.etat === 'fini')
    return <Alert severity="success">{travail.modele} est prêt. Il marche sur ton ordinateur et il est dans ta liste.</Alert>
  if (travail.etat === 'fini' && travail.sorte === 'lecture') return <Alert severity="success">Le PDF est lu.</Alert>
  if (travail.etat === 'fini' && travail.sorte === 'questions')
    return <Alert severity="success">Les questions sont écrites. À toi de les valider.</Alert>
  if (travail.etat === 'erreur' || !bilan || essai === null)
    return <Alert severity="error">{travail.message || "Le travail n'a pas pu finir."}</Alert>
  if (bilan.avant === null)
    return (
      <Alert severity="success">
        Essai {essai} : {bilan.trouvees} questions trouvées. C'est ton point de départ.
      </Alert>
    )
  const ecart = bilan.trouvees - bilan.avant
  const listes = [
    ['Trouvées en plus', bilan.gagnees],
    ['Perdues', bilan.perdues],
  ] as const
  return (
    <Paper sx={{ p: 3 }} aria-live="polite">
      <Typography variant="h2">
        Essai {essai} : {bilan.trouvees} questions trouvées
      </Typography>
      <Typography sx={{ mt: 1 }}>
        L'essai {travail.depart} en trouvait {bilan.avant}.{' '}
        {ecart === 0 ? 'Le total ne change pas.' : `C'est ${Math.abs(ecart)} de ${ecart > 0 ? 'plus' : 'moins'}.`}
      </Typography>
      {listes.map(([titre, noms]) => (
        <Box key={titre} sx={{ mt: 1.5 }}>
          <b>
            {titre} : {noms.length}
          </b>
          <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: 0.75, mt: 0.5 }}>
            {noms.map((nom) => (
              <Button key={nom} size="small" variant="outlined" onClick={() => voirQuestion?.(essai, nom)}>
                {nom}
              </Button>
            ))}
          </Box>
        </Box>
      ))}
      <Typography sx={{ mt: 1.5 }}>
        {bilan.nette
          ? "L'écart est net sur ces questions. Il reste à le vérifier sur des questions cachées."
          : 'Cet écart peut venir du hasard : on ne peut pas dire que le réglage est meilleur ou moins bon.'}
      </Typography>
      <Button variant="contained" color="secondary" onClick={() => voirResultats?.(essai)} sx={{ mt: 2 }}>
        Voir dans les résultats
      </Button>
    </Paper>
  )
}
