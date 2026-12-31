import Box from '@mui/material/Box'
import Paper from '@mui/material/Paper'
import ToggleButton from '@mui/material/ToggleButton'
import ToggleButtonGroup from '@mui/material/ToggleButtonGroup'
import Typography from '@mui/material/Typography'
import { useState } from 'react'

import type { Resultats } from '../api.ts'
import { ComparaisonFinale } from './ComparaisonFinale.tsx'
import { Conclusion } from './Conclusion.tsx'
import { DetailEssai } from './DetailEssai.tsx'
import { TableauEssais } from './TableauEssais.tsx'
import { choisirEssai, ecrireTitre, nommerLancement } from './phrases.ts'

const TOUS = 'tous'

/** Écran Résultats : les essais, le réglage choisi et la mesure finale. */
export function EcranResultats({ resultats }: { resultats: Resultats }) {
  const { lancements, essais, finales } = resultats
  const autos = lancements.filter((l) => l.mode === 'auto')
  const [vue, setVue] = useState((autos[0] ?? lancements[0])?.nom ?? TOUS)
  const [clique, setClique] = useState<number | null>(null)

  const lancement = lancements.find((l) => l.nom === vue)
  const changements = lancement?.changements ?? resultats.changements
  const lignes = essais.filter((e) => changements.some((c) => c.essai === e.numero))
  const choisi = choisirEssai(lignes, lancement)
  const montre = lignes.find((e) => e.numero === clique) ?? choisi

  if (!choisi || !montre) return <Typography>Aucun essai à comparer pour l'instant.</Typography>

  return (
    <Box sx={{ display: 'flex', flexDirection: 'column', gap: 2.5 }}>
      <Box>
        <Typography variant="h1">{ecrireTitre(resultats, choisi, lancement)}</Typography>
        <Typography color="textSecondary" sx={{ mt: 1, maxWidth: '75ch' }}>
          Ces questions servent à régler le système. Un bon score ici peut venir du hasard : seule la
          comparaison finale, sur des questions cachées, permet de conclure.
        </Typography>
      </Box>

      {lancements.length > 0 && (
        <ToggleButtonGroup
          exclusive
          size="small"
          value={vue}
          aria-label="Essais affichés"
          onChange={(_, nom: string | null) => {
            if (!nom) return
            setVue(nom)
            setClique(null)
          }}
          sx={{ bgcolor: '#fff', alignSelf: 'flex-start', flexWrap: 'wrap' }}
        >
          {lancements.map((l) => (
            <ToggleButton key={l.nom} value={l.nom}>
              {nommerLancement(l, lancements)}
            </ToggleButton>
          ))}
          <ToggleButton value={TOUS}>Tous les essais</ToggleButton>
        </ToggleButtonGroup>
      )}

      <Box
        sx={{
          display: 'grid',
          gap: 2.5,
          gridTemplateColumns: { xs: 'minmax(0, 1fr)', lg: 'minmax(0, 2.1fr) minmax(0, 1fr)' },
          alignItems: 'start',
        }}
      >
        <Box sx={{ display: 'flex', flexDirection: 'column', gap: 2.5 }}>
          <Paper sx={{ p: 3 }}>
            <TableauEssais
              essais={lignes}
              changements={changements}
              questions={resultats.questions}
              objectif={resultats.objectif}
              choisi={choisi.numero}
              choisiPar={lancement ? "Gardé par l'agent" : 'Meilleur score'}
              montre={montre.numero}
              surClic={setClique}
            />
            {!lancement && resultats.ecartes > 0 && (
              <Typography color="textSecondary" sx={{ mt: 2 }}>
                {resultats.ecartes} autres essais ne sont pas montrés : arrêtés, refaits depuis, ou
                mesurés avec d'autres questions. On ne peut pas les comparer.
              </Typography>
            )}
          </Paper>
          {lancement && <Conclusion key={lancement.nom} lancement={lancement} />}
        </Box>
        <DetailEssai essai={montre} />
      </Box>

      {finales.map((finale) => (
        <ComparaisonFinale key={String(finale.corrigee)} finale={finale} />
      ))}
    </Box>
  )
}
