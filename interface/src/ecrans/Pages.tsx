import Alert from '@mui/material/Alert'
import Box from '@mui/material/Box'
import Button from '@mui/material/Button'
import ButtonBase from '@mui/material/ButtonBase'
import Dialog from '@mui/material/Dialog'
import DialogActions from '@mui/material/DialogActions'
import Typography from '@mui/material/Typography'
import { useState } from 'react'

import type { PageMontree } from '../api.ts'
import { COULEURS } from '../theme.ts'
import { useLecture } from '../useLecture.ts'

interface Props {
  cle: string
  lire: () => Promise<PageMontree[]>
  document: string
  /** Ce qui est en couleur sur la page, pour un lecteur d'écran. */
  surligne: string
}

/** Vraies pages d'un PDF. Un clic agrandit une page. */
export function Pages({ cle, lire, document, surligne }: Props) {
  const pages = useLecture(cle, lire)
  const [agrandie, setAgrandie] = useState<PageMontree | null>(null)
  return (
    <>
      {pages.erreur && <Alert severity="error">{pages.erreur}</Alert>}
      {!pages.donnees && !pages.erreur && <Typography>La page se dessine…</Typography>}
      {pages.donnees?.map((p) => (
        <Box key={p.page} component="figure" sx={{ m: 0, mb: 2 }}>
          <Typography component="figcaption" sx={{ fontWeight: 600, mb: 0.5 }}>
            Page {p.page}, clique dessus pour l'agrandir
          </Typography>
          {!p.situee && (
            <Alert severity="warning" sx={{ mb: 1 }}>
              Le texte est sur cette page, mais sa place exacte n'a pas été trouvée.
            </Alert>
          )}
          <ButtonBase onClick={() => setAgrandie(p)} aria-label={`Agrandir la page ${p.page}`}>
            <Box
              component="img"
              src={p.image}
              alt={`Page ${p.page} de « ${document} », avec ${surligne} en couleur`}
              sx={{ display: 'block', width: '100%', border: `1px solid ${COULEURS.trait}` }}
            />
          </ButtonBase>
        </Box>
      ))}
      <Dialog open={agrandie !== null} onClose={() => setAgrandie(null)} maxWidth={false}>
        <DialogActions>
          <Button onClick={() => setAgrandie(null)}>Fermer</Button>
        </DialogActions>
        {agrandie && (
          <Box sx={{ overflow: 'auto' }}>
            <img src={agrandie.image} alt={`Page ${agrandie.page} en grand`} />
          </Box>
        )}
      </Dialog>
    </>
  )
}
