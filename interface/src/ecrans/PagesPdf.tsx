import Alert from '@mui/material/Alert'
import Box from '@mui/material/Box'
import Button from '@mui/material/Button'
import ButtonBase from '@mui/material/ButtonBase'
import Dialog from '@mui/material/Dialog'
import DialogActions from '@mui/material/DialogActions'
import Paper from '@mui/material/Paper'
import ToggleButton from '@mui/material/ToggleButton'
import ToggleButtonGroup from '@mui/material/ToggleButtonGroup'
import Typography from '@mui/material/Typography'
import { useState } from 'react'

import { lirePages, type PageMontree, type Question } from '../api.ts'
import { COULEURS } from '../theme.ts'
import { useLecture } from '../useLecture.ts'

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
  const pages = useLecture(detail.pdf ? `${groupe}/${detail.id}/${rang}` : '', () =>
    lirePages(groupe, detail.id, rang),
  )
  const [agrandie, setAgrandie] = useState<PageMontree | null>(null)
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
      {pages.erreur && <Alert severity="error">{pages.erreur}</Alert>}
      {detail.pdf && !pages.donnees && !pages.erreur && <Typography>La page se dessine…</Typography>}
      {pages.donnees?.map((p) => (
        <Box key={p.page} component="figure" sx={{ m: 0, mb: 2 }}>
          <Typography component="figcaption" sx={{ fontWeight: 600, mb: 0.5 }}>
            Page {p.page}, clique dessus pour l'agrandir
          </Typography>
          {!p.situee && (
            <Alert severity="warning" sx={{ mb: 1 }}>
              La réponse est sur cette page, mais sa place exacte n'a pas été trouvée.
            </Alert>
          )}
          <ButtonBase onClick={() => setAgrandie(p)} aria-label={`Agrandir la page ${p.page}`}>
            <Box
              component="img"
              src={p.image}
              alt={`Page ${p.page} de « ${preuve.document} », avec la réponse surlignée`}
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
    </Paper>
  )
}
