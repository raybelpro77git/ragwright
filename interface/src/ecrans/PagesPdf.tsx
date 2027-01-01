import Box from '@mui/material/Box'
import Paper from '@mui/material/Paper'
import ToggleButton from '@mui/material/ToggleButton'
import ToggleButtonGroup from '@mui/material/ToggleButtonGroup'
import Typography from '@mui/material/Typography'
import { useState } from 'react'

import { lirePages, type Question } from '../api.ts'
import { COULEURS } from '../theme.ts'
import { Pages } from './Pages.tsx'

function Legende({ couleur, texte }: { couleur: string; texte: string }) {
  return (
    <Box component="span" sx={{ mr: 2, whiteSpace: 'nowrap' }}>
      <Box
        component="span"
        sx={{ display: 'inline-block', width: 14, height: 14, bgcolor: couleur, mr: 0.75, verticalAlign: '-2px' }}
      />
      {texte}
    </Box>
  )
}

/** La vraie page du document, avec la preuve surlignée. */
export function PagesPdf({ groupe, detail }: { groupe: string; detail: Question }) {
  const [rang, setRang] = useState(detail.choisie)
  const preuve = detail.preuves[rang]
  return (
    <Paper sx={{ p: 3 }}>
      <Typography variant="h2">Où est la réponse</Typography>
      <Typography color="textSecondary" sx={{ mb: 1 }}>
        {preuve.document}.
        {detail.preuves.length > 1 && ` ${detail.preuves.length} endroits répondent : un seul suffit.`}
      </Typography>
      {detail.preuves.length > 1 && (
        <ToggleButtonGroup
          exclusive
          size="small"
          value={rang}
          aria-label="Endroit montré"
          onChange={(_, choix: number | null) => choix !== null && setRang(choix)}
          sx={{ mb: 1.5, flexWrap: 'wrap' }}
        >
          {detail.preuves.map((p, i) => (
            <ToggleButton key={i} value={i} aria-label={`Endroit ${i + 1} : ${p.document}`}>
              Endroit {i + 1}
            </ToggleButton>
          ))}
        </ToggleButtonGroup>
      )}
      <Box sx={{ mb: 1.5 }}>
        <Legende couleur={COULEURS.jaune} texte="la réponse" />
        <Legende couleur={COULEURS.bleu} texte="ce qu'il faut pour la comprendre" />
      </Box>
      {!detail.pdf && (
        <>
          <Typography sx={{ mb: 1 }}>Ce document n'a pas de PDF ici. Voici son texte :</Typography>
          <Box sx={{ whiteSpace: 'pre-line' }}>
            {preuve.elements.map((e) => (
              <Box key={e.texte} sx={{ mb: 0.5 }}>
                <Box component="mark" sx={{ bgcolor: COULEURS.bleu }}>{e.texte}</Box>
              </Box>
            ))}
            <Box component="mark" sx={{ bgcolor: COULEURS.jaune }}>{preuve.reponse}</Box>
          </Box>
        </>
      )}
      {detail.pdf && (
        <Pages
          cle={`${groupe}/${detail.id}/${rang}`}
          lire={() => lirePages(groupe, detail.id, rang)}
          document={preuve.document}
          surligne="la réponse"
        />
      )}
    </Paper>
  )
}
