import Box from '@mui/material/Box'
import Button from '@mui/material/Button'
import Paper from '@mui/material/Paper'
import Typography from '@mui/material/Typography'

import type { Essai } from '../api.ts'
import { ecrireMrr } from './phrases.ts'

interface Props {
  essai: Essai
  voirQuestions: (essai: number) => void
  partirDe: (essai: number) => void
}

/** Tout ce qu'il faut pour comprendre et refaire un essai. */
export function DetailEssai({ essai, voirQuestions, partirDe }: Props) {
  const { trouvees, premiers } = essai
  return (
    <Paper sx={{ p: 3 }}>
      <Typography variant="h2">Essai {essai.numero}</Typography>
      <Typography color="textSecondary" sx={{ mb: 1.5 }}>
        Clique sur une autre ligne pour changer.
      </Typography>
      <Box component="dl" sx={{ m: 0, '& dt': { color: 'text.secondary' }, '& dd': { m: 0, mb: 1 } }}>
        {essai.reglages.map((r) => (
          <Box key={r.etape}>
            <dt>{r.etape}</dt>
            <dd>{r.valeur}</dd>
          </Box>
        ))}
        <dt>Questions trouvées</dt>
        <dd>
          {trouvees[500]} avec 500 tokens lus, {trouvees[1000]} avec 1 000, {trouvees[2000]} avec
          2 000
        </dd>
        <dt>Place de la preuve</dt>
        <dd>
          Premier passage pour {premiers[1]} questions, trois premiers pour {premiers[3]}, cinq premiers pour{' '}
          {premiers[5]}. MRR : {ecrireMrr(essai.mrr)}
        </dd>
        <dt>Pourquoi cet essai</dt>
        <dd>{essai.raison}</dd>
      </Box>
      <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: 1 }}>
        <Button variant="contained" color="secondary" onClick={() => voirQuestions(essai.numero)}>
          Voir ses questions
        </Button>
        {essai.configuration.strategie !== 'repere' && (
          <Button variant="outlined" onClick={() => partirDe(essai.numero)}>
            Partir de cet essai
          </Button>
        )}
      </Box>
    </Paper>
  )
}
