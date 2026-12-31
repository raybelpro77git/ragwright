import Box from '@mui/material/Box'

import type { PassageLu } from '../api.ts'
import { COULEURS } from '../theme.ts'

/** Part de chaque passage dans les tokens lus. Le jaune contient la réponse. */
export function Barre({ passages, limite }: { passages: PassageLu[]; limite: number }) {
  const total = Math.max(limite, passages.reduce((somme, p) => somme + p.gardes, 0))
  return (
    <Box
      role="img"
      aria-label={`Passages lus : ${passages.map((p) => `${p.place}, ${p.gardes} tokens`).join(' ; ')}`}
      sx={{ display: 'flex', gap: '2px', height: 32, mb: 1.5, bgcolor: COULEURS.fond }}
    >
      {passages.map((p) => (
        <Box
          key={p.place}
          title={`Passage ${p.place} : ${p.gardes} tokens lus`}
          sx={{
            width: `${(100 * p.gardes) / total}%`,
            bgcolor: p.reponse ? COULEURS.jaune : COULEURS.trait,
            fontWeight: 600,
            overflow: 'hidden',
            pl: p.gardes / total > 0.04 ? 0.75 : 0,
            lineHeight: '32px',
          }}
        >
          {p.gardes / total > 0.04 && p.place}
        </Box>
      ))}
    </Box>
  )
}
