import Alert from '@mui/material/Alert'
import Box from '@mui/material/Box'
import ButtonBase from '@mui/material/ButtonBase'
import MenuItem from '@mui/material/MenuItem'
import Paper from '@mui/material/Paper'
import TextField from '@mui/material/TextField'
import ToggleButton from '@mui/material/ToggleButton'
import ToggleButtonGroup from '@mui/material/ToggleButtonGroup'
import Typography from '@mui/material/Typography'
import { useState } from 'react'

import { lireQuestion, lireQuestions, type LigneQuestion, type Resultats } from '../api.ts'
import { COULEURS } from '../theme.ts'
import { useLecture } from '../useLecture.ts'
import { DetailQuestion } from './DetailQuestion.tsx'
import { essaiParDefaut, NOMS_ETATS } from './phrases.ts'

type Filtre = 'ratees' | 'trouvees' | 'toutes'

function filtrer(questions: LigneQuestion[], filtre: Filtre, mots: string): LigneQuestion[] {
  const cherche = mots.trim().toLowerCase()
  return questions.filter(
    (q) =>
      (filtre === 'toutes' || (filtre === 'trouvees') === (q.etat === 'trouvee')) &&
      `${q.id} ${q.texte}`.toLowerCase().includes(cherche),
  )
}

interface Props {
  resultats: Resultats
  essai: number | null
  question: string
  aller: (changement: { essai?: number; question?: string }) => void
  suivre: (essai: number, question: string) => void
}

/** Écran Questions : une liste à gauche, tout ce qui explique une question à droite. */
export function EcranQuestions({ resultats, essai, question, aller, suivre }: Props) {
  const [filtre, setFiltre] = useState<Filtre>('ratees')
  const [mots, setMots] = useState('')
  const numero = essai ?? essaiParDefaut(resultats)
  const liste = useLecture(`${resultats.nom}/${numero}`, () => lireQuestions(resultats.nom, numero))
  const montrees = filtrer(liste.donnees ?? [], filtre, mots)
  const choisie = question || montrees[0]?.id || ''
  const detail = useLecture(choisie && `${resultats.nom}/${numero}/${choisie}`, () =>
    lireQuestion(resultats.nom, numero, choisie),
  )
  const erreur = liste.erreur ?? detail.erreur

  return (
    <Box
      sx={{
        display: 'grid',
        gap: 2.5,
        gridTemplateColumns: { xs: 'minmax(0, 1fr)', md: '340px minmax(0, 1fr)' },
        alignItems: 'start',
      }}
    >
      <Paper component="nav" aria-label="Questions" sx={{ p: 2, position: { md: 'sticky' }, top: 16 }}>
        <TextField
          select
          fullWidth
          size="small"
          label="Essai"
          value={resultats.essais.some((e) => e.numero === numero) ? numero : ''}
          onChange={(e) => aller({ essai: Number(e.target.value), question: choisie })}
          sx={{ mt: 0.5 }}
        >
          {resultats.essais.map((e) => (
            <MenuItem key={e.numero} value={e.numero}>
              Essai {e.numero} : {e.trouvees[1000]} trouvées
            </MenuItem>
          ))}
        </TextField>
        <ToggleButtonGroup
          exclusive
          fullWidth
          size="small"
          value={filtre}
          aria-label="Questions affichées"
          onChange={(_, choix: Filtre | null) => choix && setFiltre(choix)}
          sx={{ my: 1.5 }}
        >
          <ToggleButton value="ratees">Ratées</ToggleButton>
          <ToggleButton value="trouvees">Trouvées</ToggleButton>
          <ToggleButton value="toutes">Toutes</ToggleButton>
        </ToggleButtonGroup>
        <TextField
          fullWidth
          size="small"
          type="search"
          label="Chercher un mot"
          value={mots}
          onChange={(e) => setMots(e.target.value)}
        />
        <Typography color="textSecondary" sx={{ my: 1 }}>
          {liste.donnees
            ? `${montrees.length} question${montrees.length > 1 ? 's' : ''}`
            : liste.erreur
              ? ''
              : 'Chargement…'}
        </Typography>
        <Box sx={{ maxHeight: { xs: 260, md: 'calc(100vh - 290px)' }, overflowY: 'auto' }}>
          {montrees.map((q) => (
            <ButtonBase
              key={q.id}
              onClick={() => aller({ essai: numero, question: q.id })}
              aria-current={q.id === choisie}
              sx={{
                display: 'block',
                width: '100%',
                textAlign: 'left',
                p: 1.25,
                borderTop: `1px solid ${COULEURS.trait}`,
                bgcolor: q.id === choisie ? COULEURS.jaune : undefined,
                '&:hover': { bgcolor: q.id === choisie ? COULEURS.jaune : COULEURS.fond },
                '&:focus-visible': { outline: `2px solid ${COULEURS.encre}`, outlineOffset: -2 },
              }}
            >
              <Box sx={{ display: 'flex', justifyContent: 'space-between', gap: 1 }}>
                <b>{q.id}</b>
                <Box
                  component="span"
                  sx={{ fontWeight: 600, color: q.etat === 'trouvee' ? COULEURS.vert : COULEURS.rouge }}
                >
                  {NOMS_ETATS[q.etat]}
                </Box>
              </Box>
              <Box
                sx={{
                  display: '-webkit-box',
                  WebkitLineClamp: 2,
                  WebkitBoxOrient: 'vertical',
                  overflow: 'hidden',
                }}
              >
                {q.texte}
              </Box>
            </ButtonBase>
          ))}
        </Box>
      </Paper>
      <Box sx={{ minWidth: 0 }}>
        {erreur && <Alert severity="error">{erreur}</Alert>}
        {!erreur && choisie && !detail.donnees && <Typography>Chargement…</Typography>}
        {!erreur && detail.donnees && (
          <DetailQuestion
            key={`${numero}/${detail.donnees.id}`}
            groupe={resultats.nom}
            detail={detail.donnees}
            suivre={() => suivre(numero, choisie)}
          />
        )}
      </Box>
    </Box>
  )
}
