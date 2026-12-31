import Box from '@mui/material/Box'
import Button from '@mui/material/Button'
import Paper from '@mui/material/Paper'
import Typography from '@mui/material/Typography'
import { useState } from 'react'

import type { Question } from '../api.ts'
import { COULEURS } from '../theme.ts'
import { Barre } from './BarreLecture.tsx'
import { PagesPdf } from './PagesPdf.tsx'
import { Passage } from './Passage.tsx'
import { expliquer, majuscule, NOMS_ETATS } from './phrases.ts'

/** Ce que l'agent en a dit. Fermé au début, pour chercher la cause soi-même avant. */
function Explications({ explications }: { explications: Question['explications'] }) {
  const [ouvert, setOuvert] = useState(false)
  if (explications.length === 0) return null
  return (
    <Paper sx={{ p: 3, bgcolor: COULEURS.encre, color: '#fff' }}>
      <Typography variant="h2">L'explication de l'agent</Typography>
      {ouvert ? (
        explications.map((e) => (
          <Typography key={e.lancement} sx={{ mt: 1 }}>
            {explications.length > 1 && <b>{e.lancement}. </b>}
            <b>{majuscule(e.origine)} :</b> {e.texte}
          </Typography>
        ))
      ) : (
        <>
          <Typography sx={{ mt: 0.5, mb: 1.5 }}>Cherche d'abord la cause toi-même.</Typography>
          <Button color="secondary" variant="contained" onClick={() => setOuvert(true)}>
            Voir l'explication
          </Button>
        </>
      )}
    </Paper>
  )
}

interface Props {
  groupe: string
  detail: Question
  suivre: () => void
}

/** Une question, du résultat jusqu'à la page du PDF. */
export function DetailQuestion({ groupe, detail, suivre }: Props) {
  const trouvee = detail.etat === 'trouvee'
  const passages = detail.non_lu ? [...detail.lus, detail.non_lu] : detail.lus
  return (
    <Box sx={{ display: 'flex', flexDirection: 'column', gap: 2.5 }}>
      <Paper sx={{ p: 3 }}>
        <Box
          component="span"
          sx={{
            display: 'inline-block',
            bgcolor: trouvee ? COULEURS.vert : COULEURS.rouge,
            color: '#fff',
            fontWeight: 600,
            px: 1.5,
            py: 0.5,
            borderRadius: 1,
          }}
        >
          {majuscule(NOMS_ETATS[detail.etat])}
        </Box>
        <Typography variant="h1" sx={{ fontSize: 23, mt: 1.5 }}>
          {detail.texte}
        </Typography>
        {detail.attendu && (
          <Typography sx={{ mt: 1.5 }}>
            <b>Réponse attendue :</b> {detail.attendu}
          </Typography>
        )}
        <Typography sx={{ mt: 1.5 }}>
          <b>Ce qui s'est passé :</b> {expliquer(detail)}
        </Typography>
        <Button variant="outlined" onClick={suivre} sx={{ mt: 2 }}>
          Suivre cette question dans le schéma
        </Button>
      </Paper>

      <Box
        sx={{
          display: 'grid',
          gap: 2.5,
          gridTemplateColumns: { xs: 'minmax(0, 1fr)', lg: 'repeat(2, minmax(0, 1fr))' },
          alignItems: 'start',
        }}
      >
        <Paper sx={{ p: 3 }}>
          <Typography variant="h2">Ce que le modèle a lu</Typography>
          <Typography color="textSecondary" sx={{ mb: 1.5 }}>
            {detail.lus.length} passages, {detail.limite.toLocaleString('fr-FR')} tokens au maximum.
            Clique sur un passage pour l'ouvrir.
          </Typography>
          <Barre passages={detail.lus} limite={detail.limite} />
          {passages.map((p) => (
            <Passage key={p.place} passage={p} />
          ))}
        </Paper>
        <PagesPdf groupe={groupe} detail={detail} />
      </Box>

      <Explications explications={detail.explications} />
    </Box>
  )
}
