import Alert from '@mui/material/Alert'
import Box from '@mui/material/Box'
import Button from '@mui/material/Button'
import Checkbox from '@mui/material/Checkbox'
import FormControlLabel from '@mui/material/FormControlLabel'
import MenuItem from '@mui/material/MenuItem'
import Paper from '@mui/material/Paper'
import TextField from '@mui/material/TextField'
import ToggleButton from '@mui/material/ToggleButton'
import ToggleButtonGroup from '@mui/material/ToggleButtonGroup'
import Typography from '@mui/material/Typography'
import { useState } from 'react'

import { poserQuestion, type Limite, type NomLlm, type ReponseLibre, type Resultats, type Travail } from '../api.ts'
import { COULEURS } from '../theme.ts'
import { Avancement } from './Avancement.tsx'
import { abreger, ecrireTokens } from './cas.ts'
import { PassagesLus, TexteReponse } from './PassagesLus.tsx'
import { choisirEssai } from './phrases.ts'

const LLMS: Record<NomLlm, string> = { ministral: 'Ministral 3 8B', claude: 'Claude Sonnet 5.6' }
const LIMITES: Limite[] = [500, 1000, 2000, 4000]
/** Meilleur nombre de tokens mesuré pour chaque LLM. */
const CONSEILLEES: Record<NomLlm, Limite> = { ministral: 1000, claude: 4000 }

function Verification({ bonne, texte }: { bonne: boolean; texte: string }) {
  return (
    <Box component="li">
      <Box component="b" sx={{ color: bonne ? COULEURS.vert : COULEURS.rouge }}>
        {bonne ? 'Oui' : 'Non'}
      </Box>{' '}
      : {texte}
    </Box>
  )
}

/** Ce que le code peut vérifier sans connaître la bonne réponse. */
function Verifications({ reponse }: { reponse: ReponseLibre }) {
  const { probleme, nombres, absents } = reponse
  return (
    <Box sx={{ borderTop: `1px solid ${COULEURS.trait}`, pt: 2 }}>
      <Typography variant="h2" component="h3" sx={{ fontSize: 16 }}>
        Ce que le code a vérifié
      </Typography>
      <Box component="ul" sx={{ listStyle: 'none', m: 0, mt: 1, p: 0, display: 'grid', gap: 0.75 }}>
        <Verification bonne={!probleme} texte={probleme ? `la source citée existe. ${probleme}` : 'la source citée existe.'} />
        {nombres.length > 0 && (
          <Verification
            bonne={absents.length === 0}
            texte={
              absents.length === 0
                ? 'tous les nombres de la réponse sont dans cette source, ou dans ta question.'
                : `tous les nombres de la réponse sont dans cette source. Il manque ${absents.join(' et ')} : vérifie s'il est calculé ou inventé.`
            }
          />
        )}
      </Box>
    </Box>
  )
}

/** Une réponse et ce que le code en dit. */
function CarteReponse({ reponse, demander, occupe }: {
  reponse: ReponseLibre
  demander?: () => void
  occupe: boolean
}) {
  const autre = reponse.modele === 'claude' ? 'ministral' : 'claude'
  return (
    <Paper sx={{ p: 3, display: 'flex', flexDirection: 'column', gap: 2 }}>
      <Box>
        <Typography variant="h2">Réponse de {abreger(reponse.nom)}</Typography>
        <Typography sx={{ fontSize: 21, mt: 1, whiteSpace: 'pre-line' }}>
          <TexteReponse texte={reponse.reponse} passages={reponse.passages} />
        </Typography>
        <Typography color="textSecondary" sx={{ mt: 1 }}>
          {reponse.passages.length} passages lus, {ecrireTokens(reponse.limite)} au maximum. Réponse en{' '}
          {reponse.secondes.toLocaleString('fr-FR')} secondes
          {reponse.modele === 'ministral' && ', avec le chargement du modèle'}.
        </Typography>
      </Box>
      {reponse.trouve && <Verifications reponse={reponse} />}
      <Box sx={{ bgcolor: COULEURS.jaunePale, borderRadius: 1, p: 2 }}>
        <b>
          {reponse.trouve
            ? 'Personne ne sait encore si cette réponse est juste.'
            : 'Le LLM dit ne pas trouver. La réponse est peut-être quand même dans le document.'}
        </b>
        <Typography sx={{ mt: 0.5 }}>
          {reponse.trouve
            ? "Un nombre peut être dans la source et venir de la mauvaise colonne. Lis la source avant de t'en servir."
            : 'La recherche a pu la rater. Essaie avec plus de tokens, ou avec les mots du document.'}
        </Typography>
        {demander && (
          <Button variant="outlined" disabled={occupe} onClick={demander} sx={{ mt: 1.5, bgcolor: '#fff' }}>
            Demander aussi à {abreger(LLMS[autre])}
          </Button>
        )}
      </Box>
    </Paper>
  )
}

function CartePassages({ reponse, aussi }: { reponse: ReponseLibre; aussi?: ReponseLibre }) {
  const qui = [reponse, aussi].flatMap((r) => (r ? [abreger(r.nom)] : []))
  // Chaque passage cité par l'un ou l'autre est ouvert
  const passages = reponse.passages.map((p, i) => ({ ...p, cite: p.cite || (aussi?.passages[i].cite ?? false) }))
  return (
    <Paper sx={{ p: 3 }}>
      <Typography variant="h2">
        Ce que {qui.join(' et ')} {qui.length > 1 ? 'ont' : 'a'} lu
      </Typography>
      <Typography color="textSecondary">
        Les sources citées sont ouvertes. Clique sur un autre passage pour le lire.
      </Typography>
      <PassagesLus passages={passages} />
    </Paper>
  )
}

interface Props {
  resultats: Resultats
  travail: Travail | null
  suivre: () => void
}

/** Écran Poser une question : une question libre, sa réponse et ce qui permet de la vérifier. */
export function EcranPoser({ resultats, travail, suivre }: Props) {
  const actuel = travail?.sorte === 'reponse' && travail.groupe === resultats.nom ? travail : null
  const reponse = actuel?.etat === 'fini' ? actuel.reponse : null
  const [texte, setTexte] = useState(reponse?.texte ?? '')
  const [modele, setModele] = useState<NomLlm>(reponse?.modele ?? 'ministral')
  const [limite, setLimite] = useState<Limite>(reponse?.limite ?? CONSEILLEES.ministral)
  const [essai, setEssai] = useState(reponse?.essai ?? choisirEssai(resultats.essais)!.numero)
  const [accord, setAccord] = useState(false)
  // Réponse de l'autre LLM à la même question
  const [autre, setAutre] = useState<ReponseLibre | null>(null)
  const [envoi, setEnvoi] = useState(false)
  const [erreur, setErreur] = useState('')
  const occupe = travail?.etat === 'en_cours' || envoi
  // Avec autant de tokens, les deux LLM ont lu les mêmes passages
  const memes = autre !== null && autre.limite === reponse?.limite
  const manque = modele === 'claude' && !accord

  const demander = (choix: { texte: string; modele: NomLlm; limite: Limite; essai: number }, garder: ReponseLibre | null) => {
    setEnvoi(true)
    setErreur('')
    poserQuestion(resultats.nom, { ...choix, accord })
      .then(() => {
        setAutre(garder)
        suivre()
      })
      .catch((e: Error) => setErreur(e.message))
      .finally(() => setEnvoi(false))
  }
  const demanderAutre = (premiere: ReponseLibre) => {
    const suivant = premiere.modele === 'claude' ? 'ministral' : 'claude'
    setTexte(premiere.texte)
    setEssai(premiere.essai)
    setLimite(premiere.limite)
    setModele(suivant)
    if (suivant === 'claude' && !accord) {
      setErreur("Coche d'abord la case au-dessus pour envoyer les passages à Claude, puis clique sur « Répondre ».")
      return
    }
    demander({ texte: premiere.texte, modele: suivant, limite: premiere.limite, essai: premiere.essai }, premiere)
  }

  return (
    <Box sx={{ display: 'flex', flexDirection: 'column', gap: 2.5 }}>
      <Paper
        component="form"
        onSubmit={(e) => {
          e.preventDefault()
          const propre = texte.trim()
          // Même question à l'autre LLM : la première réponse reste, pour comparer
          const pareille = reponse?.texte === propre && reponse.essai === essai && reponse.modele !== modele
          demander({ texte: propre, modele, limite, essai }, pareille ? reponse : null)
        }}
        sx={{ p: 3, display: 'flex', flexDirection: 'column', gap: 2 }}
      >
        <Typography variant="h1">Pose ta question sur « {resultats.titre} »</Typography>
        <TextField
          fullWidth
          multiline
          minRows={2}
          label="Ta question"
          value={texte}
          onChange={(e) => setTexte(e.target.value)}
          slotProps={{ htmlInput: { maxLength: 500 } }}
        />
        <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: 3, alignItems: 'flex-end' }}>
          <Box>
            <Typography color="textSecondary" sx={{ mb: 0.5 }}>Qui répond</Typography>
            <ToggleButtonGroup
              exclusive
              size="small"
              value={modele}
              aria-label="Qui répond"
              onChange={(_, choix: NomLlm | null) => {
                if (!choix) return
                setModele(choix)
                setLimite(CONSEILLEES[choix])
              }}
            >
              {(Object.keys(LLMS) as NomLlm[]).map((nom) => (
                <ToggleButton key={nom} value={nom}>{LLMS[nom]}</ToggleButton>
              ))}
            </ToggleButtonGroup>
          </Box>
          <Box>
            <Typography color="textSecondary" sx={{ mb: 0.5 }}>Tokens lus</Typography>
            <ToggleButtonGroup
              exclusive
              size="small"
              value={limite}
              aria-label="Tokens lus"
              onChange={(_, choix: Limite | null) => choix && setLimite(choix)}
            >
              {LIMITES.map((l) => (
                <ToggleButton key={l} value={l}>{l.toLocaleString('fr-FR')}</ToggleButton>
              ))}
            </ToggleButtonGroup>
          </Box>
          <TextField
            select
            size="small"
            label="Recherche"
            value={essai}
            onChange={(e) => setEssai(Number(e.target.value))}
            sx={{ minWidth: 220 }}
          >
            {resultats.essais.map((e) => (
              <MenuItem key={e.numero} value={e.numero}>
                Essai {e.numero} : {e.trouvees[1000]} trouvées
              </MenuItem>
            ))}
          </TextField>
          <Button
            type="submit"
            variant="contained"
            color="secondary"
            size="large"
            disabled={occupe || manque || texte.trim().length < 5}
          >
            Répondre
          </Button>
        </Box>
        {modele === 'claude' ? (
          <FormControlLabel
            control={<Checkbox checked={accord} onChange={(e) => setAccord(e.target.checked)} />}
            label="J'accepte d'envoyer ma question et les passages trouvés à Anthropic, avec mon abonnement. Ces documents ne sont pas confidentiels."
          />
        ) : (
          <Typography color="textSecondary">Ministral fonctionne sur ton ordinateur : rien ne part sur internet.</Typography>
        )}
        {erreur && <Alert severity="error">{erreur}</Alert>}
      </Paper>
      {travail?.etat === 'en_cours' && !actuel && (
        <Alert severity="info">Un autre travail est en cours : attends sa fin pour poser une question.</Alert>
      )}
      {actuel && !reponse && <Avancement key={actuel.etat} travail={actuel} />}
      {reponse && (
        <Box
          key={`${reponse.modele}/${reponse.texte}/${reponse.limite}`}
          sx={{
            display: 'grid',
            gap: 2.5,
            gridTemplateColumns: { xs: 'minmax(0, 1fr)', lg: 'repeat(2, minmax(0, 1fr))' },
            alignItems: 'start',
          }}
        >
          <Box sx={{ display: 'grid', gap: 2.5 }}>
            <CarteReponse
              reponse={reponse}
              occupe={occupe}
              demander={autre ? undefined : () => demanderAutre(reponse)}
            />
            {autre && <CarteReponse reponse={autre} occupe={occupe} />}
          </Box>
          <Box sx={{ display: 'grid', gap: 2.5 }}>
            <CartePassages reponse={reponse} aussi={memes ? autre : undefined} />
            {autre && !memes && <CartePassages reponse={autre} />}
          </Box>
        </Box>
      )}
    </Box>
  )
}
