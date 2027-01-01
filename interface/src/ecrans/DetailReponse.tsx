import Box from '@mui/material/Box'
import Button from '@mui/material/Button'
import Paper from '@mui/material/Paper'
import Typography from '@mui/material/Typography'
import { useState } from 'react'

import { lirePages, type DetailReponse as Detail, type NomLlm } from '../api.ts'
import { COULEURS } from '../theme.ts'
import { expliquerCas, NOMS_CAS } from './cas.ts'
import { Pages } from './Pages.tsx'
import { PassagesLus, TexteReponse } from './PassagesLus.tsx'
import { majuscule } from './phrases.ts'

const CADRE = { bgcolor: COULEURS.fond, borderRadius: 1, p: 2 }

interface Props {
  groupe: string
  detail: Detail
  nom: string
  nommer: (modele: NomLlm) => string
  comparer: (modele: NomLlm) => void
}

/** Une réponse notée : ce qui était attendu, ce que le LLM dit, et ce qu'il a lu. */
export function DetailReponse({ groupe, detail, nom, nommer, comparer }: Props) {
  const [page, setPage] = useState(false)
  return (
    <Paper sx={{ p: 3, display: 'flex', flexDirection: 'column', gap: 2 }}>
      <Box>
        <Box
          component="span"
          sx={{
            display: 'inline-block',
            bgcolor: detail.reussie ? COULEURS.vert : COULEURS.rouge,
            color: '#fff',
            fontWeight: 600,
            px: 1.5,
            py: 0.5,
            borderRadius: 1,
          }}
        >
          {majuscule(NOMS_CAS[detail.cas])}
        </Box>
        <Typography variant="h1" component="h2" sx={{ fontSize: 23, mt: 1.5 }}>
          {detail.texte}
        </Typography>
        <Typography sx={{ mt: 1 }}>
          <b>Ce qui s'est passé :</b> {expliquerCas(detail)}
        </Typography>
      </Box>
      <Box sx={{ display: 'grid', gap: 2, gridTemplateColumns: { xs: 'minmax(0, 1fr)', lg: 'repeat(2, minmax(0, 1fr))' } }}>
        <Box sx={CADRE}>
          <Typography color="textSecondary">Réponse attendue</Typography>
          <Typography sx={{ fontSize: 18 }}>{detail.attendu}</Typography>
        </Box>
        <Box sx={CADRE}>
          <Typography color="textSecondary">Réponse de {nom}</Typography>
          <Typography sx={{ fontSize: 18 }}>
            <TexteReponse texte={detail.reponse} passages={detail.passages} />
          </Typography>
        </Box>
      </Box>
      {detail.verdict && (
        <Box sx={{ border: `1px solid ${COULEURS.trait}`, borderRadius: 1, p: 2 }}>
          <b>
            L'agent juge : {detail.verdict}, {detail.appuyee ? 'et' : 'et pas'} appuyée par ses sources
          </b>
          <Typography sx={{ mt: 0.5 }}>{detail.analyse}</Typography>
        </Box>
      )}
      <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: 1.5 }}>
        {detail.preuves > 0 && (
          <Button variant="contained" color="secondary" onClick={() => setPage(!page)} aria-expanded={page}>
            {page ? 'Cacher la preuve' : 'Voir la preuve dans le PDF'}
          </Button>
        )}
        {detail.autres.map((modele) => (
          <Button key={modele} variant="outlined" onClick={() => comparer(modele)}>
            Voir la réponse de {nommer(modele)}
          </Button>
        ))}
      </Box>
      {page && (
        <Pages
          cle={`${groupe}/${detail.id}`}
          lire={() => lirePages(groupe, detail.id, 0)}
          document={detail.texte}
          surligne="la preuve"
        />
      )}
      <Box>
        <Typography variant="h2">Ce que le LLM a lu</Typography>
        <Typography color="textSecondary">
          Jaune : la preuve. Bleu : ce qu'il faut pour la comprendre. Clique sur un passage pour l'ouvrir ou le fermer.
        </Typography>
        <PassagesLus passages={detail.passages} />
      </Box>
    </Paper>
  )
}
