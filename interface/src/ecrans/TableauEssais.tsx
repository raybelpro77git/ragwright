import Box from '@mui/material/Box'
import Link from '@mui/material/Link'
import Table from '@mui/material/Table'
import TableBody from '@mui/material/TableBody'
import TableCell from '@mui/material/TableCell'
import TableContainer from '@mui/material/TableContainer'
import TableHead from '@mui/material/TableHead'
import TableRow from '@mui/material/TableRow'
import Typography from '@mui/material/Typography'

import type { Changement, Essai } from '../api.ts'
import { COULEURS } from '../theme.ts'
import { ecrireMrr, majuscule } from './phrases.ts'

interface Props {
  essais: Essai[]
  changements: Changement[]
  questions: number
  objectif: number | null
  choisi: number
  choisiPar: string
  montre: number
  surClic: (numero: number) => void
}

/** Barre d'un score. Le trait vertical montre l'objectif. */
function Barre({ trouvees, questions, objectif, fort }: {
  trouvees: number
  questions: number
  objectif: number | null
  fort: boolean
}) {
  return (
    <Box sx={{ display: 'flex', alignItems: 'center', gap: 1.25 }}>
      <Box component="b" sx={{ width: 30 }}>
        {trouvees}
      </Box>
      <Box sx={{ position: 'relative', flex: 1, height: 14, bgcolor: '#e3e8ed' }}>
        <Box
          sx={{
            width: `${(100 * trouvees) / questions}%`,
            height: '100%',
            bgcolor: fort ? COULEURS.encre : COULEURS.gris,
          }}
        />
        {objectif !== null && (
          <Box
            sx={{
              position: 'absolute',
              left: `${(100 * objectif) / questions}%`,
              top: -4,
              bottom: -4,
              width: '2px',
              bgcolor: COULEURS.rouge,
            }}
          />
        )}
      </Box>
    </Box>
  )
}

/** Dit de quel essai on part et ce qui est différent. */
function Difference({ changement }: { changement?: Changement }) {
  if (!changement) return null
  const { base, details } = changement
  return (
    <>
      {base !== null && `Comme l'essai ${base}, mais :`}
      {details.map((detail) => (
        <Box key={detail}>{base === null ? `Premier réglage : ${detail}` : majuscule(detail)}</Box>
      ))}
    </>
  )
}

/** Un essai par ligne, avec ce qui change et les causes d'échec. */
export function TableauEssais({ essais, changements, questions, objectif, choisi, choisiPar, montre, surClic }: Props) {
  return (
    <>
      <Typography variant="h2">Les essais</Typography>
      <Typography color="textSecondary" sx={{ mb: 1 }}>
        La mesure principale est le nombre de questions trouvées avec 1 000 tokens lus (<i>hit rate</i>).
        {objectif !== null && (
          <>
            {' '}
            Le trait <Box component="b" sx={{ color: COULEURS.rouge }}>rouge</Box> montre l'objectif.
          </>
        )}
      </Typography>
      <TableContainer>
        <Table sx={{ minWidth: 720, tableLayout: 'fixed' }}>
          <TableHead>
            <TableRow>
              <TableCell sx={{ width: '10%' }}>Essai</TableCell>
              <TableCell sx={{ width: '31%' }}>Ce qui change</TableCell>
              <TableCell sx={{ width: '24%' }}>Trouvées sur {questions}</TableCell>
              <TableCell sx={{ width: '8%' }}>MRR</TableCell>
              <TableCell sx={{ width: '9%' }}>Trop loin</TableCell>
              <TableCell sx={{ width: '9%' }}>Titre perdu</TableCell>
              <TableCell sx={{ width: '9%' }}>Coupée</TableCell>
            </TableRow>
          </TableHead>
          <TableBody>
            {essais.map((essai) => (
              <TableRow
                key={essai.numero}
                hover
                onClick={() => surClic(essai.numero)}
                sx={{
                  cursor: 'pointer',
                  bgcolor: essai.numero === choisi ? COULEURS.jaunePale : undefined,
                }}
              >
                <TableCell component="th" scope="row">
                  <Link
                    component="button"
                    aria-label={`Voir le réglage de l'essai ${essai.numero}`}
                    aria-pressed={essai.numero === montre}
                    underline={essai.numero === montre ? 'always' : 'hover'}
                    sx={{ fontSize: 15, fontWeight: 700, minWidth: 28, textAlign: 'left' }}
                  >
                    {essai.numero}
                  </Link>
                </TableCell>
                <TableCell>
                  <Difference changement={changements.find((c) => c.essai === essai.numero)} />
                  {essai.numero === choisi && <b>{choisiPar}</b>}
                </TableCell>
                <TableCell>
                  <Barre
                    trouvees={essai.trouvees[1000]}
                    questions={questions}
                    objectif={objectif}
                    fort={essai.numero === choisi}
                  />
                </TableCell>
                <TableCell>{ecrireMrr(essai.mrr)}</TableCell>
                <TableCell>{essai.etats.trop_loin ?? 0}</TableCell>
                <TableCell>{essai.etats.titre_perdu ?? 0}</TableCell>
                <TableCell>{essai.etats.reponse_coupee ?? 0}</TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </TableContainer>
      <Typography color="textSecondary" sx={{ mt: 2 }}>
        <b>MRR :</b> une question vaut 1 si sa preuve est dans le premier passage, 0,5 dans le deuxième, 0,33 dans le
        troisième. Il monte aussi quand les passages sont plus longs : compare seulement des essais avec la même
        taille de texte lu.
      </Typography>
    </>
  )
}
