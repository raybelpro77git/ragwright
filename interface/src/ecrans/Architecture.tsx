import Alert from '@mui/material/Alert'
import Autocomplete from '@mui/material/Autocomplete'
import Box from '@mui/material/Box'
import Button from '@mui/material/Button'
import MenuItem from '@mui/material/MenuItem'
import Paper from '@mui/material/Paper'
import TextField from '@mui/material/TextField'
import Typography from '@mui/material/Typography'
import { useState } from 'react'

import { lireQuestion, lireQuestions, type Essai, type Question, type Resultats } from '../api.ts'
import { COULEURS } from '../theme.ts'
import { useLecture } from '../useLecture.ts'
import { Barre } from './BarreLecture.tsx'
import { CheminPassages } from './CheminPassages.tsx'
import { DessinSchema } from './DessinSchema.tsx'
import { Passage } from './Passage.tsx'
import { essaiParDefaut, expliquer, majuscule, NOMS_ETATS } from './phrases.ts'
import { construireSchema, expliquerEtape, marquer } from './schema.ts'

/** Le parcours d'une question dans le schéma. Un passage est suivi du début à la fin. */
function Parcours({ essai, detail }: { essai: Essai; detail: Question }) {
  const { etapes, liens } = construireSchema(essai)
  const passages = detail.non_lu ? [...detail.lus, detail.non_lu] : detail.lus
  const [suivi, setSuivi] = useState(detail.meilleur)
  const [rang, setRang] = useState(etapes.length - 1)
  const [pasAPas, setPasAPas] = useState(false)
  const passage = passages.find((p) => p.place === suivi)!
  const etape = etapes[rang]
  const visibles = new Set(etapes.filter((_, i) => !pasAPas || i <= rang).map((e) => e.nom))
  const marques = new Map(etapes.map((e) => [e.nom, marquer(e.nom, passage, detail, essai.schema_rag.lecture > 0)]))
  const derniere = rang === etapes.length - 1

  return (
    <>
      <Paper sx={{ p: 3 }}>
        <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: 1.5, alignItems: 'center', mb: 2 }}>
          {!pasAPas ? (
            <Button variant="contained" color="secondary" onClick={() => { setPasAPas(true); setRang(0) }}>
              Suivre pas à pas
            </Button>
          ) : (
            <>
              <Button variant="outlined" disabled={rang === 0} onClick={() => setRang(rang - 1)}>
                Étape précédente
              </Button>
              <Button variant="contained" color="secondary" disabled={derniere} onClick={() => setRang(rang + 1)}>
                Étape suivante
              </Button>
              <Button onClick={() => { setPasAPas(false); setRang(etapes.length - 1) }}>Tout montrer</Button>
              <Typography color="textSecondary">Étape {rang + 1} sur {etapes.length}</Typography>
            </>
          )}
          {!pasAPas && <Typography color="textSecondary">Ou clique sur une étape du schéma pour l'ouvrir.</Typography>}
        </Box>
        <DessinSchema
          etapes={etapes}
          liens={liens}
          marques={marques}
          choisie={etape.nom}
          visibles={visibles}
          choisir={(nom) => setRang(etapes.findIndex((e) => e.nom === nom))}
        />
      </Paper>
      <Box
        sx={{
          display: 'grid',
          gap: 2.5,
          gridTemplateColumns: { xs: 'minmax(0, 1fr)', lg: 'repeat(2, minmax(0, 1fr))' },
          alignItems: 'start',
        }}
      >
        <Paper sx={{ p: 3 }} aria-live="polite">
          <Typography variant="h2" sx={{ mb: 1 }}>
            {etape.titre}
          </Typography>
          {expliquerEtape(etape.nom, passage, detail, essai).map((phrase) => (
            <Typography key={phrase} sx={{ mb: 1 }}>
              {phrase}
            </Typography>
          ))}
          {etape.nom === 'lecture' && (
            <Box sx={{ mt: 2 }}>
              <Barre passages={detail.lus} limite={detail.limite} />
            </Box>
          )}
          <Typography sx={{ fontWeight: 700, mt: 2 }}>Le passage suivi</Typography>
          <Passage key={passage.place} passage={passage} />
        </Paper>
        <Paper sx={{ p: 3 }}>
          <Typography variant="h2">Le chemin des passages</Typography>
          <Typography color="textSecondary" sx={{ mb: 1.5 }}>
            Plus une ligne est haute, mieux le passage est classé. Clique sur un nom pour le suivre.
          </Typography>
          <CheminPassages passages={passages} etapes={etapes} suivi={passage.place} suivre={setSuivi} />
        </Paper>
      </Box>
    </>
  )
}

interface Props {
  resultats: Resultats
  essai: number | null
  question: string
  aller: (changement: { essai?: number; question?: string }) => void
}

/** Écran Architecture : le schéma du RAG, où l'on suit une question étape par étape. */
export function EcranArchitecture({ resultats, essai, question, aller }: Props) {
  const numero = essai ?? essaiParDefaut(resultats)
  const liste = useLecture(`${resultats.nom}/${numero}`, () => lireQuestions(resultats.nom, numero))
  const questions = liste.donnees ?? []
  const choisie = question || questions.find((q) => q.etat !== 'trouvee')?.id || questions[0]?.id || ''
  const detail = useLecture(choisie && `${resultats.nom}/${numero}/${choisie}`, () =>
    lireQuestion(resultats.nom, numero, choisie),
  )
  const fiche = resultats.essais.find((e) => e.numero === numero)
  const erreur = liste.erreur ?? detail.erreur
  const place = questions.findIndex((q) => q.id === choisie)
  const deplacer = (pas: number) => aller({ essai: numero, question: questions[place + pas].id })
  const trouvee = detail.donnees?.etat === 'trouvee'

  return (
    <Box sx={{ display: 'flex', flexDirection: 'column', gap: 2.5 }}>
      <Paper sx={{ p: 3 }}>
        <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: 1.5, alignItems: 'center' }}>
          <TextField
            select
            size="small"
            label="Essai"
            value={fiche ? numero : ''}
            onChange={(e) => aller({ essai: Number(e.target.value), question: choisie })}
            sx={{ minWidth: 200 }}
          >
            {resultats.essais.map((e) => (
              <MenuItem key={e.numero} value={e.numero}>
                Essai {e.numero} : {e.trouvees[1000]} trouvées
              </MenuItem>
            ))}
          </TextField>
          <Autocomplete
            size="small"
            disableClearable
            options={questions}
            value={questions[place] ?? null!}
            getOptionLabel={(q) => `${q.id} (${NOMS_ETATS[q.etat]}) : ${q.texte}`}
            isOptionEqualToValue={(a, b) => a.id === b.id}
            onChange={(_, q) => aller({ essai: numero, question: q.id })}
            renderInput={(parametres) => <TextField {...parametres} label="Question" />}
            sx={{ flex: '1 1 320px' }}
          />
          <Button variant="outlined" disabled={place <= 0} onClick={() => deplacer(-1)}>
            Précédente
          </Button>
          <Button variant="outlined" disabled={place < 0 || place >= questions.length - 1} onClick={() => deplacer(1)}>
            Suivante
          </Button>
        </Box>
        {detail.donnees && (
          <>
            <Typography variant="h1" sx={{ fontSize: 23, mt: 2.5 }}>
              {detail.donnees.texte}
            </Typography>
            <Typography sx={{ mt: 1 }}>
              <Box component="b" sx={{ color: trouvee ? COULEURS.vert : COULEURS.rouge }}>
                {majuscule(NOMS_ETATS[detail.donnees.etat])} :
              </Box>{' '}
              {expliquer(detail.donnees)}
            </Typography>
          </>
        )}
      </Paper>
      {erreur && <Alert severity="error">{erreur}</Alert>}
      {!erreur && fiche && detail.donnees && (
        <Parcours key={`${numero}/${detail.donnees.id}`} essai={fiche} detail={detail.donnees} />
      )}
    </Box>
  )
}
