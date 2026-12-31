import Box from '@mui/material/Box'
import Paper from '@mui/material/Paper'
import Table from '@mui/material/Table'
import TableBody from '@mui/material/TableBody'
import TableCell from '@mui/material/TableCell'
import TableContainer from '@mui/material/TableContainer'
import TableHead from '@mui/material/TableHead'
import TableRow from '@mui/material/TableRow'
import Typography from '@mui/material/Typography'

import type { Finale } from '../api.ts'
import { ecrirePart, majuscule } from './phrases.ts'

const LIMITES = [500, 1000, 2000] as const

/** Mesure sur les questions cachées : seulement des totaux. */
export function ComparaisonFinale({ finale }: { finale: Finale }) {
  return (
    <Paper sx={{ p: 3 }}>
      <Typography variant="h2">
        {finale.corrigee
          ? "La comparaison finale, après la correction d'une preuve"
          : 'La comparaison finale'}
      </Typography>
      <Typography color="textSecondary" sx={{ mb: 1 }}>
        {finale.corrigee
          ? 'Pour information : le premier résultat, au-dessus, reste celui qui décide.'
          : "Une seule mesure, sur des questions que l'agent n'a jamais vues."}
      </Typography>
      <Box
        sx={{
          display: 'grid',
          gap: 3,
          gridTemplateColumns: { xs: 'minmax(0, 1fr)', lg: 'repeat(2, minmax(0, 1fr))' },
        }}
      >
        <TableContainer>
          <Table>
            <TableHead>
              <TableRow>
                <TableCell>Réglage choisi par</TableCell>
                {LIMITES.map((limite) => (
                  <TableCell key={limite}>{limite.toLocaleString('fr-FR')} tokens</TableCell>
                ))}
              </TableRow>
            </TableHead>
            <TableBody>
              {finale.scores.map((score) => (
                <TableRow key={score.concurrent}>
                  <TableCell component="th" scope="row">
                    {majuscule(score.concurrent)}
                  </TableCell>
                  {LIMITES.map((limite) => (
                    <TableCell key={limite} sx={{ fontWeight: limite === 1000 ? 700 : 400 }}>
                      {score.trouvees[limite]}
                    </TableCell>
                  ))}
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </TableContainer>
        <Box>
          <Typography sx={{ fontWeight: 700, mb: 1 }}>{finale.verdict}.</Typography>
          {finale.duels.map((duel) => (
            <Typography key={duel.contre} sx={{ mb: 1 }}>
              Contre « {duel.contre} » : l'agent trouve {duel.gagnees} questions que l'autre rate, et
              en rate {duel.perdues} que l'autre trouve. Il est premier dans {ecrirePart(duel.part)}{' '}
              des tirages au sort.
            </Typography>
          ))}
          <Typography color="textSecondary">
            Il faut {ecrirePart(finale.seuil)} des tirages pour dire qu'un réglage est meilleur.
          </Typography>
        </Box>
      </Box>
    </Paper>
  )
}
