import Box from '@mui/material/Box'
import ButtonBase from '@mui/material/ButtonBase'
import { useState } from 'react'

import type { PassageLu } from '../api.ts'
import { COULEURS } from '../theme.ts'
import { ecrireRangs } from './phrases.ts'
import { TexteLu } from './TexteLu.tsx'

function decrireLecture({ tokens, gardes }: PassageLu): string {
  if (gardes === 0) return `${tokens} tokens, pas lu : la limite est déjà atteinte`
  if (gardes < tokens) return `${gardes} tokens lus sur ${tokens}, coupé par la limite`
  return `${tokens} tokens`
}

/** Un passage. Celui qui contient la réponse est ouvert au début. */
export function Passage({ passage }: { passage: PassageLu }) {
  const [ouvert, setOuvert] = useState(passage.reponse)
  const rangs = ecrireRangs(passage.rangs)
  return (
    <Box
      sx={{
        mt: 1,
        borderRadius: 1,
        bgcolor: passage.reponse ? COULEURS.jaunePale : COULEURS.fond,
        outline: passage.reponse ? `2px solid ${COULEURS.encre}` : undefined,
      }}
    >
      <ButtonBase
        aria-expanded={ouvert}
        onClick={() => setOuvert(!ouvert)}
        sx={{ display: 'block', width: '100%', textAlign: 'left', p: 1.5, borderRadius: 1 }}
      >
        <b>
          {passage.place}. {passage.titre}
        </b>
        <Box>{decrireLecture(passage)}</Box>
        {rangs && <Box sx={{ color: COULEURS.texteDoux }}>{rangs}</Box>}
      </ButtonBase>
      {ouvert && (
        <Box sx={{ px: 1.5, pb: 1.5 }}>
          <TexteLu morceaux={passage.morceaux} />
        </Box>
      )}
    </Box>
  )
}
