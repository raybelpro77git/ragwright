import Alert from '@mui/material/Alert'
import Box from '@mui/material/Box'
import MenuItem from '@mui/material/MenuItem'
import Select from '@mui/material/Select'
import Tab from '@mui/material/Tab'
import Tabs from '@mui/material/Tabs'
import Typography from '@mui/material/Typography'

import { useEndroit, type Ecran } from './adresse.ts'
import { lireGroupes, lireResultats } from './api.ts'
import { EcranArchitecture } from './ecrans/Architecture.tsx'
import { EcranQuestions } from './ecrans/Questions.tsx'
import { EcranResultats } from './ecrans/Resultats.tsx'
import { COULEURS } from './theme.ts'
import { useLecture } from './useLecture.ts'

/** Barre du haut et écran choisi. */
export function App() {
  const [endroit, aller] = useEndroit()
  const listeGroupes = useLecture('groupes', lireGroupes)
  const groupes = listeGroupes.donnees ?? []
  const nom = endroit.groupe || groupes[0]?.nom || ''
  const lecture = useLecture(nom, () => lireResultats(nom))
  const resultats = lecture.donnees
  const erreur = listeGroupes.erreur ?? lecture.erreur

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
          value={endroit.ecran}
          onChange={(_, ecran: Ecran) => aller({ groupe: nom, ecran })}
          variant="scrollable"
          aria-label="Écrans"
          slotProps={{ indicator: { sx: { display: 'none' } } }}
          sx={{
            '& .MuiTab-root': { color: '#c9d3dd', minHeight: 56 },
            '& .MuiTab-root.Mui-selected': { bgcolor: COULEURS.jaune, color: COULEURS.encre },
          }}
        >
          <Tab value="resultats" label="Résultats" />
          <Tab value="questions" label="Questions" />
          <Tab value="architecture" label="Architecture" />
        </Tabs>
        {groupes.length > 0 && (
          <Select
            size="small"
            value={groupes.some((g) => g.nom === nom) ? nom : ''}
            onChange={(e) => aller({ groupe: e.target.value, essai: null, question: '' })}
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
        {!erreur && resultats && endroit.ecran === 'resultats' && (
          <EcranResultats
            key={nom}
            resultats={resultats}
            voirQuestions={(essai) => aller({ groupe: nom, ecran: 'questions', essai, question: '' })}
          />
        )}
        {!erreur && resultats && endroit.ecran === 'questions' && (
          <EcranQuestions
            key={nom}
            resultats={resultats}
            essai={endroit.essai}
            question={endroit.question}
            aller={(changement) => aller({ groupe: nom, ...changement })}
            suivre={(essai, question) => aller({ groupe: nom, ecran: 'architecture', essai, question })}
          />
        )}
        {!erreur && resultats && endroit.ecran === 'architecture' && (
          <EcranArchitecture
            key={nom}
            resultats={resultats}
            essai={endroit.essai}
            question={endroit.question}
            aller={(changement) => aller({ groupe: nom, ...changement })}
          />
        )}
      </Box>
    </>
  )
}
