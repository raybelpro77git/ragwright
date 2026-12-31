import Button from '@mui/material/Button'
import Paper from '@mui/material/Paper'
import Typography from '@mui/material/Typography'
import { useState } from 'react'

import type { Lancement } from '../api.ts'
import { COULEURS } from '../theme.ts'
import { majuscule } from './phrases.ts'

/** Conclusion de l'agent, avec ses mots. Le début suffit souvent : la suite s'ouvre au clic. */
export function Conclusion({ lancement }: { lancement: Lancement }) {
  const [ouvert, setOuvert] = useState(false)
  const [debut, ...suite] = lancement.conclusion.split('\n\n')
  return (
    <Paper sx={{ p: 3, bgcolor: COULEURS.encre, color: '#fff' }}>
      <Typography variant="h2">Pourquoi l'agent s'arrête</Typography>
      <Typography sx={{ my: 1 }}>{majuscule(lancement.arret)}.</Typography>
      <Typography sx={{ whiteSpace: 'pre-line' }}>
        {ouvert ? lancement.conclusion : debut}
      </Typography>
      {suite.length > 0 && (
        <Button
          color="secondary"
          variant="contained"
          aria-expanded={ouvert}
          onClick={() => setOuvert(!ouvert)}
          sx={{ mt: 2 }}
        >
          {ouvert ? 'Réduire' : 'Lire la suite'}
        </Button>
      )}
    </Paper>
  )
}
