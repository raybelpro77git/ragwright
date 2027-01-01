import Box from '@mui/material/Box'
import Button from '@mui/material/Button'
import Paper from '@mui/material/Paper'
import Table from '@mui/material/Table'
import TableBody from '@mui/material/TableBody'
import TableCell from '@mui/material/TableCell'
import TableContainer from '@mui/material/TableContainer'
import TableHead from '@mui/material/TableHead'
import TableRow from '@mui/material/TableRow'
import Typography from '@mui/material/Typography'

import type { LigneFinale } from '../api.ts'

/** Totaux de la mesure finale. Le détail n'est pas montré : des questions sont cachées. */
export function MesureFinale({ lignes, poser }: { lignes: LigneFinale[]; poser: () => void }) {
  return (
    <Box sx={{ display: 'flex', flexDirection: 'column', gap: 2.5 }}>
      <Box>
        <Typography variant="h1">Mesure finale, faite une seule fois</Typography>
        <Typography color="textSecondary" sx={{ mt: 1, maxWidth: '75ch' }}>
          Ces documents n'ont pas servi à régler les réponses. Seuls les totaux sont montrés, pour garder les questions
          cachées. Avec {lignes[0].questions} questions, ce test peut montrer un gros problème, mais pas départager deux
          réglages proches.
        </Typography>
      </Box>
      <Paper sx={{ p: 3 }}>
        <TableContainer>
          <Table sx={{ minWidth: 680 }}>
            <TableHead>
              <TableRow>
                <TableCell>Modèle</TableCell>
                <TableCell>Tokens lus</TableCell>
                <TableCell>Preuve lue</TableCell>
                <TableCell>Réponses justes sur {lignes[0].questions}</TableCell>
                <TableCell>Erreurs du LLM</TableCell>
                <TableCell>Erreurs de la recherche</TableCell>
              </TableRow>
            </TableHead>
            <TableBody>
              {lignes.map((l) => (
                <TableRow key={`${l.nom}/${l.limite}`}>
                  <TableCell component="th" scope="row" sx={{ fontWeight: 700 }}>
                    {l.nom}
                  </TableCell>
                  <TableCell>{l.limite.toLocaleString('fr-FR')}</TableCell>
                  <TableCell>{l.lues}</TableCell>
                  <TableCell>
                    <b>{l.travail + l.cachees}</b>, dont {l.cachees} sur les questions cachées
                  </TableCell>
                  <TableCell>{l.erreurs_llm}</TableCell>
                  <TableCell>{l.erreurs_recherche}</TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </TableContainer>
        <Button variant="contained" color="secondary" onClick={poser} sx={{ mt: 2.5 }}>
          Poser une question
        </Button>
      </Paper>
    </Box>
  )
}
