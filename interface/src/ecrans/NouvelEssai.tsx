import Alert from '@mui/material/Alert'
import Box from '@mui/material/Box'
import Button from '@mui/material/Button'
import MenuItem from '@mui/material/MenuItem'
import Paper from '@mui/material/Paper'
import TextField from '@mui/material/TextField'
import ToggleButton from '@mui/material/ToggleButton'
import ToggleButtonGroup from '@mui/material/ToggleButtonGroup'
import Typography from '@mui/material/Typography'
import { useState } from 'react'

import { lancerEssai, type Configuration, type ModeleEmbeddings, type Resultats, type Travail } from '../api.ts'
import { COULEURS } from '../theme.ts'
import { Avancement } from './Avancement.tsx'
import { essaiParDefaut } from './phrases.ts'
import {
  creerLignes,
  estChoisi,
  estimerDuree,
  estUtile,
  trouverChangements,
  trouverPareil,
  type Ligne,
} from './reglages.ts'

/** Un réglage et ses choix. Le fond jaune dit qu'il a changé. */
function LigneReglage({ ligne, configuration, change, choisir }: {
  ligne: Ligne
  configuration: Configuration
  change: boolean
  choisir: (valeurs: Partial<Configuration>) => void
}) {
  const rang = ligne.choix.findIndex((choix) => estChoisi(choix, configuration))
  return (
    <Box
      sx={{
        display: 'flex',
        flexWrap: 'wrap',
        alignItems: 'center',
        gap: 1,
        px: 1.25,
        py: 1.25,
        borderTop: `1px solid ${COULEURS.trait}`,
        bgcolor: change ? COULEURS.jaunePale : undefined,
      }}
    >
      <Box sx={{ width: 210 }}>
        <b>{ligne.titre}</b>
        <Box sx={{ color: 'text.secondary', fontSize: 14 }}>{ligne.aide}</Box>
      </Box>
      <ToggleButtonGroup
        exclusive
        size="small"
        value={rang}
        aria-label={ligne.titre}
        onChange={(_, choix: number | null) => choix !== null && choisir(ligne.choix[choix].valeurs)}
        sx={{ flexWrap: 'wrap', bgcolor: '#fff', '& .Mui-selected': { bgcolor: `${COULEURS.encre} !important`, color: '#fff !important' } }}
      >
        {ligne.choix.map((choix, i) => (
          <ToggleButton key={choix.nom} value={i} sx={{ minHeight: 40, px: 1.5 }}>
            {choix.nom}
          </ToggleButton>
        ))}
      </ToggleButtonGroup>
    </Box>
  )
}

function decrireChangements(nombre: number): string {
  if (nombre === 0) return "Rien n'a changé pour l'instant."
  if (nombre === 1) return 'Un réglage changé, en jaune.'
  return `${nombre} réglages changés : on ne saura pas lequel a eu un effet.`
}

interface Props {
  resultats: Resultats
  modeles: ModeleEmbeddings[]
  depart: number | null
  travail: Travail | null
  suivre: () => void
  choisirDepart: (essai: number) => void
  voirQuestion: (essai: number, question: string) => void
  voirResultats: (essai: number) => void
  voirModeles: () => void
}

/** Écran Nouvel essai : partir d'un essai, changer un réglage, et le lancer. */
export function EcranNouvelEssai({ resultats, modeles, depart, travail, suivre, choisirDepart, voirQuestion, voirResultats, voirModeles }: Props) {
  // Le repère a ses propres passages, écrits à la main : ses réglages ne se changent pas
  const essais = resultats.essais.filter((e) => e.configuration.strategie !== 'repere')
  const numero = depart ?? essaiParDefaut(resultats)
  const base = essais.find((e) => e.numero === numero) ?? essais.at(-1)
  const [changes, setChanges] = useState<Partial<Configuration>>({})
  const [raison, setRaison] = useState('')
  const [avances, setAvances] = useState(false)
  const [erreur, setErreur] = useState('')
  const [envoi, setEnvoi] = useState(false)

  if (!base)
    return <Typography>Il faut un premier essai, lancé depuis le terminal, pour pouvoir en partir.</Typography>

  const configuration = { ...base.configuration, ...changes }
  const lignes = creerLignes(modeles)
  const modifiees = trouverChangements(lignes, base.configuration, configuration)
  const pareil = trouverPareil(resultats.essais, configuration)
  const occupe = travail?.etat === 'en_cours'

  const choisir = (valeurs: Partial<Configuration>) => {
    setErreur('')
    setChanges({ ...changes, ...valeurs })
  }
  const lancer = async () => {
    if (raison.trim().length < 3) {
      setErreur("Écris d'abord pourquoi tu fais cet essai : tu seras content de le relire plus tard.")
      return
    }
    setEnvoi(true)
    setErreur('')
    try {
      await lancerEssai(resultats.nom, { depart: base.numero, configuration, raison })
      suivre()
    } catch (e) {
      setErreur((e as Error).message)
    } finally {
      setEnvoi(false)
    }
  }

  return (
    <Box sx={{ display: 'flex', flexDirection: 'column', gap: 2.5 }}>
      <Box>
        <Typography variant="h1">Nouvel essai, à partir de l'essai {base.numero}</Typography>
        <Typography color="textSecondary" sx={{ mt: 1, maxWidth: '75ch' }}>
          Change un seul réglage à la fois : tu sauras alors ce qui a fait bouger le score.
        </Typography>
      </Box>
      <Box
        sx={{
          display: 'grid',
          gap: 2.5,
          gridTemplateColumns: { xs: 'minmax(0, 1fr)', lg: 'minmax(0, 1.9fr) minmax(0, 1fr)' },
          alignItems: 'start',
        }}
      >
        <Paper sx={{ p: 3 }}>
          <TextField
            select
            size="small"
            label="Partir de l'essai"
            value={base.numero}
            onChange={(e) => {
              setChanges({})
              setErreur('')
              choisirDepart(Number(e.target.value))
            }}
            sx={{ minWidth: 240 }}
          >
            {essais.map((e) => (
              <MenuItem key={e.numero} value={e.numero}>
                Essai {e.numero} : {e.trouvees[1000]} trouvées
              </MenuItem>
            ))}
          </TextField>
          <Typography color="textSecondary" sx={{ my: 1.5 }} aria-live="polite">
            {decrireChangements(modifiees.length)}
          </Typography>
          {lignes.filter((ligne) => (avances || !ligne.avance || modifiees.includes(ligne)) && estUtile(ligne, configuration)).map(
            (ligne) => (
              <LigneReglage
                key={ligne.titre}
                ligne={ligne}
                configuration={configuration}
                change={modifiees.includes(ligne)}
                choisir={choisir}
              />
            ),
          )}
          <Box sx={{ borderTop: `1px solid ${COULEURS.trait}`, py: 1 }}>
            <Button onClick={() => setAvances(!avances)} aria-expanded={avances}>
              {avances ? 'Moins de réglages' : 'Plus de réglages'}
            </Button>
            <Button onClick={voirModeles}>Ajouter un modèle</Button>
          </Box>
          <TextField
            fullWidth
            multiline
            minRows={2}
            label="Pourquoi cet essai ?"
            placeholder="Par exemple : BGE est plus rapide. Trouve-t-il autant de questions ?"
            value={raison}
            onChange={(e) => setRaison(e.target.value)}
            slotProps={{ htmlInput: { maxLength: 1000 } }}
            sx={{ mt: 1 }}
          />
          {pareil && modifiees.length > 0 && (
            <Alert severity="info" sx={{ mt: 2 }}>
              Ces réglages existent déjà : c'est l'essai {pareil.numero}, avec {pareil.trouvees[1000]} questions trouvées.
            </Alert>
          )}
          {erreur && (
            <Alert severity="error" sx={{ mt: 2 }}>
              {erreur}
            </Alert>
          )}
          <Box sx={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: 2, mt: 2 }}>
            <Button
              variant="contained"
              color="secondary"
              size="large"
              disabled={occupe || envoi || pareil !== undefined}
              onClick={lancer}
            >
              Lancer l'essai
            </Button>
            {!pareil && <Typography color="textSecondary">{estimerDuree(resultats.essais, configuration)}</Typography>}
          </Box>
        </Paper>
        <Box sx={{ display: 'flex', flexDirection: 'column', gap: 2.5 }}>
          {travail?.sorte === 'essai' && travail.groupe === resultats.nom && (
            <Avancement
              // Un nouveau travail repart d'un bouton « Arrêter » tout neuf
              key={travail.etat}
              travail={travail}
              voirQuestion={voirQuestion}
              voirResultats={voirResultats}
            />
          )}
          {occupe && (travail.groupe !== resultats.nom || travail.sorte !== 'essai') && (
            <Alert severity="info">
              {{
                essai: "Un essai tourne déjà sur d'autres documents.",
                modele: "Un modèle est en train d'être ajouté.",
                lecture: 'Un PDF est en train d\'être lu.',
                questions: 'Des questions sont en train d\'être écrites.',
                reponse: 'Un LLM est en train de répondre à ta question.',
              }[travail.sorte]} Attends sa fin.
            </Alert>
          )}
          <Paper sx={{ p: 3, bgcolor: COULEURS.encre, color: '#fff' }}>
            <Typography variant="h2">Attention au hasard</Typography>
            <Typography sx={{ mt: 1 }}>
              Tu as déjà {resultats.essais.length} réglages mesurés sur les mêmes {resultats.questions} questions. Plus on
              en essaie, plus un bon score peut venir de la chance. Seules des questions cachées permettent de conclure.
            </Typography>
          </Paper>
        </Box>
      </Box>
    </Box>
  )
}
