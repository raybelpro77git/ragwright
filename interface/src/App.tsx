import Alert from '@mui/material/Alert'
import Box from '@mui/material/Box'
import MenuItem from '@mui/material/MenuItem'
import Select from '@mui/material/Select'
import Tab from '@mui/material/Tab'
import Tabs from '@mui/material/Tabs'
import Typography from '@mui/material/Typography'
import { useEffect, useState } from 'react'

import { useGroupe } from './adresse.ts'
import { lireGroupes, lireResultats, type Groupe, type Resultats } from './api.ts'
import { EcranResultats } from './ecrans/Resultats.tsx'
import { COULEURS } from './theme.ts'

/** Barre du haut et écran choisi. */
export function App() {
  const [groupe, changerGroupe] = useGroupe()
  const [groupes, setGroupes] = useState<Groupe[]>([])
  const [resultats, setResultats] = useState<Resultats | null>(null)
  const [erreur, setErreur] = useState('')
  const nom = groupe || groupes[0]?.nom || ''

  useEffect(() => {
    lireGroupes().then(setGroupes, (e: Error) => setErreur(e.message))
  }, [])

  useEffect(() => {
    if (!nom) return
    // Une réponse lente ne doit pas remplacer celle d'un groupe choisi après
    let actuel = true
    setErreur('')
    lireResultats(nom).then(
      (lus) => actuel && setResultats(lus),
      (e: Error) => actuel && setErreur(e.message),
    )
    return () => {
      actuel = false
    }
  }, [nom])

  return (
    <>
      <Box
        component="header"
        sx={{
          bgcolor: COULEURS.encre,
          color: '#fff',
          px: { xs: 2, md: 4 },
          display: 'flex',
          flexWrap: 'wrap',
          alignItems: 'center',
          columnGap: 4,
        }}
      >
        <Typography sx={{ fontSize: 19, fontWeight: 700 }}>ragwright</Typography>
        <Tabs
          value="resultats"
          variant="scrollable"
          aria-label="Écrans"
          slotProps={{ indicator: { sx: { display: 'none' } } }}
          sx={{
            '& .MuiTab-root': { color: '#c9d3dd', minHeight: 56 },
            '& .MuiTab-root.Mui-selected': { bgcolor: COULEURS.jaune, color: COULEURS.encre },
            '& .MuiTab-root.Mui-disabled': { color: '#8b98a5', opacity: 1, fontWeight: 400 },
          }}
        >
          <Tab value="resultats" label="Résultats" />
          <Tab value="questions" label="Questions (bientôt)" disabled />
          <Tab value="architecture" label="Architecture (bientôt)" disabled />
        </Tabs>
        {groupes.length > 0 && (
          <Select
            size="small"
            value={groupes.some((g) => g.nom === nom) ? nom : ''}
            onChange={(e) => changerGroupe(e.target.value)}
            inputProps={{ 'aria-label': 'Documents' }}
            sx={{ ml: { md: 'auto' }, my: 1, bgcolor: '#fff', minWidth: 230 }}
          >
            {groupes.map((g) => (
              <MenuItem key={g.nom} value={g.nom}>
                {g.titre}
              </MenuItem>
            ))}
          </Select>
        )}
      </Box>
      <Box component="main" sx={{ px: { xs: 2, md: 4 }, pt: 3.5, pb: 5 }}>
        {erreur && <Alert severity="error">{erreur}</Alert>}
        {!erreur && resultats?.nom === nom && (
          <EcranResultats key={resultats.nom} resultats={resultats} />
        )}
      </Box>
    </>
  )
}
