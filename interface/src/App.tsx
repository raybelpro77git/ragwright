import Alert from '@mui/material/Alert'
import Box from '@mui/material/Box'
import Button from '@mui/material/Button'
import MenuItem from '@mui/material/MenuItem'
import Select from '@mui/material/Select'
import Tab from '@mui/material/Tab'
import Tabs from '@mui/material/Tabs'
import Typography from '@mui/material/Typography'
import { useState } from 'react'

import { useEndroit, type Ecran } from './adresse.ts'
import { lireGroupes, lireModeles, lireResultats } from './api.ts'
import { EcranArchitecture } from './ecrans/Architecture.tsx'
import { NOMS_ETAPES } from './ecrans/Avancement.tsx'
import { EcranNouvelEssai } from './ecrans/NouvelEssai.tsx'
import { EcranModeles } from './ecrans/Modeles.tsx'
import { EcranQuestions } from './ecrans/Questions.tsx'
import { EcranResultats } from './ecrans/Resultats.tsx'
import { COULEURS } from './theme.ts'
import { useLecture } from './useLecture.ts'
import { useTravail } from './useTravail.ts'

/** Barre du haut et écran choisi. */
/** Écran où l'on suit chaque sorte de travail. */
const ECRANS_TRAVAIL = { essai: 'nouvel-essai', modele: 'modeles' } as const

export function App() {
  const [endroit, aller] = useEndroit()
  const listeGroupes = useLecture('groupes', lireGroupes)
  const groupes = listeGroupes.donnees ?? []
  const nom = endroit.groupe || groupes[0]?.nom || ''
  // Un essai fini change les résultats : on les relit
  const [version, setVersion] = useState(0)
  const [travail, suivre] = useTravail(() => setVersion((n) => n + 1))
  const lecture = useLecture(nom, () => lireResultats(nom), version)
  const catalogue = useLecture('modeles', lireModeles, version)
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
          <Tab value="nouvel-essai" label="Nouvel essai" />
          <Tab value="modeles" label="Modèles" />
        </Tabs>
        {travail?.etat === 'en_cours' && endroit.ecran !== ECRANS_TRAVAIL[travail.sorte] && (
          <Button
            color="secondary"
            onClick={() => aller({ groupe: travail.groupe || nom, ecran: ECRANS_TRAVAIL[travail.sorte], essai: travail.depart, question: '' })}
          >
            {travail.sorte === 'modele' ? 'Modèle' : 'Essai'} en cours : {(NOMS_ETAPES[travail.etape] ?? travail.etape).toLowerCase()}
            {travail.total > 0 && ` ${Math.floor((100 * travail.fait) / travail.total)} %`}
          </Button>
        )}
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
            demande={endroit.essai}
            partirDe={(essai) => aller({ groupe: nom, ecran: 'nouvel-essai', essai, question: '' })}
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
        {!erreur && resultats && catalogue.donnees && endroit.ecran === 'nouvel-essai' && (
          <EcranNouvelEssai
            key={nom}
            resultats={resultats}
            modeles={catalogue.donnees.modeles}
            depart={endroit.essai}
            travail={travail}
            suivre={suivre}
            choisirDepart={(essai) => aller({ groupe: nom, essai, question: '' })}
            voirQuestion={(essai, question) => aller({ groupe: nom, ecran: 'questions', essai, question })}
            voirResultats={(essai) => aller({ groupe: nom, ecran: 'resultats', essai, question: '' })}
            voirModeles={() => aller({ ecran: 'modeles' })}
          />
        )}
        {endroit.ecran === 'modeles' && catalogue.erreur && <Alert severity="error">{catalogue.erreur}</Alert>}
        {endroit.ecran === 'modeles' && catalogue.donnees && (
          <EcranModeles
            {...catalogue.donnees}
            travail={travail}
            suivre={suivre}
            essayer={() => aller({ ecran: 'nouvel-essai' })}
          />
        )}
      </Box>
    </>
  )
}
