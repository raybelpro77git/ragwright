import Alert from '@mui/material/Alert'
import Box from '@mui/material/Box'
import Button from '@mui/material/Button'
import Link from '@mui/material/Link'
import Paper from '@mui/material/Paper'
import Table from '@mui/material/Table'
import TableBody from '@mui/material/TableBody'
import TableCell from '@mui/material/TableCell'
import TableContainer from '@mui/material/TableContainer'
import TableHead from '@mui/material/TableHead'
import TableRow from '@mui/material/TableRow'
import TextField from '@mui/material/TextField'
import Typography from '@mui/material/Typography'
import { useState } from 'react'

import { ajouterModele, examinerModele, type Carte, type Examen, type ModeleEmbeddings, type Travail } from '../api.ts'
import { COULEURS } from '../theme.ts'
import { Avancement } from './Avancement.tsx'
import { ecrireGo } from './phrases.ts'

/** Mémoire à prévoir, comparée à celle de la carte. */
function Memoire({ examen, carte }: { examen: Examen; carte: Carte }) {
  const { poids } = examen.modele
  const part = (octets: number) => `${Math.min(100, (100 * octets) / carte.totale)}%`
  return (
    <Box sx={{ mt: 2 }}>
      <b>Place sur ta carte : {ecrireGo(carte.totale)}</b>
      <Box sx={{ display: 'flex', height: 18, mt: 0.75, bgcolor: '#e3e8ed', overflow: 'hidden' }}>
        <Box sx={{ width: part(poids), bgcolor: COULEURS.encre }} />
        <Box sx={{ width: part(examen.place - poids), bgcolor: COULEURS.jaune }} />
      </Box>
      <Typography color="textSecondary" sx={{ mt: 0.75 }}>
        En noir, le modèle : {ecrireGo(poids)}. En jaune, la place gardée pour la relecture et les calculs :{' '}
        {ecrireGo(examen.place - poids)}. C'est une estimation : la vraie mémoire est mesurée après le téléchargement.
      </Typography>
    </Box>
  )
}

/** Ce qu'on sait d'un modèle avant de le télécharger. */
function FicheExamen({ examen, carte, occupe, ajouter }: {
  examen: Examen
  carte: Carte | null
  occupe: boolean
  ajouter: () => void
}) {
  const { modele } = examen
  const lignes = [
    ['Téléchargement', ecrireGo(examen.telechargement)],
    ['Licence', modele.licence || 'non précisée'],
    ['Lit au plus', `${modele.longueur.toLocaleString('fr-FR')} tokens`],
    ['Écrit devant chaque question', examen.texte_question.trim() || 'rien'],
    ['Écrit devant chaque passage', examen.texte_passage.trim() || 'rien'],
  ]
  return (
    <Box sx={{ mt: 2.5, pt: 2.5, borderTop: `1px solid ${COULEURS.trait}` }} aria-live="polite">
      <Typography variant="h2" sx={{ overflowWrap: 'anywhere' }}>
        {modele.nom}
      </Typography>
      <Link href={`https://huggingface.co/${modele.nom}`} target="_blank" rel="noreferrer">
        Lire sa page sur Hugging Face
      </Link>
      <Box component="dl" sx={{ m: 0, mt: 1.5, display: 'grid', gridTemplateColumns: { sm: '230px 1fr' }, gap: 0.75, columnGap: 2 }}>
        {lignes.map(([nom, valeur]) => (
          <Box key={nom} sx={{ display: 'contents' }}>
            <Typography component="dt" color="textSecondary">
              {nom}
            </Typography>
            <Box component="dd" sx={{ m: 0, whiteSpace: 'pre-line', overflowWrap: 'anywhere' }}>
              {valeur}
            </Box>
          </Box>
        ))}
      </Box>
      {carte && <Memoire examen={examen} carte={carte} />}
      {examen.refus.map((texte) => (
        <Alert key={texte} severity="error" sx={{ mt: 1.5 }}>
          {texte}
        </Alert>
      ))}
      {examen.avertissements.map((texte) => (
        <Alert key={texte} severity="warning" sx={{ mt: 1.5 }}>
          {texte}
        </Alert>
      ))}
      {examen.refus.length === 0 ? (
        <Button variant="contained" color="secondary" size="large" disabled={occupe} onClick={ajouter} sx={{ mt: 2 }}>
          Télécharger et vérifier ({ecrireGo(examen.telechargement)})
        </Button>
      ) : (
        <Typography sx={{ mt: 1.5 }}>
          <b>Ce modèle ne peut pas être ajouté.</b>
        </Typography>
      )}
    </Box>
  )
}

interface Props {
  carte: Carte | null
  modeles: ModeleEmbeddings[]
  travail: Travail | null
  suivre: () => void
  essayer: () => void
}

/** Écran Modèles : vérifier un modèle de Hugging Face, l'ajouter, et voir ceux qu'on a. */
export function EcranModeles({ carte, modeles, travail, suivre, essayer }: Props) {
  const [nom, setNom] = useState('')
  const [examen, setExamen] = useState<Examen | null>(null)
  const [erreur, setErreur] = useState('')
  const [attente, setAttente] = useState(false)
  const occupe = travail?.etat === 'en_cours'

  const attendre = async (action: () => Promise<void>) => {
    setAttente(true)
    setErreur('')
    try {
      await action()
    } catch (e) {
      setErreur((e as Error).message)
    } finally {
      setAttente(false)
    }
  }
  const verifier = () => {
    setExamen(null)
    return attendre(async () => setExamen(await examinerModele(nom)))
  }
  const ajouter = () =>
    attendre(async () => {
      await ajouterModele(examen!.modele)
      setExamen(null)
      setNom('')
      suivre()
    })

  return (
    <Box sx={{ display: 'flex', flexDirection: 'column', gap: 2.5 }}>
      <Box>
        <Typography variant="h1">Modèles qui cherchent par le sens</Typography>
        <Typography color="textSecondary" sx={{ mt: 1, maxWidth: '75ch' }}>
          Ils transforment les textes en vecteurs. Ajoute un modèle, puis choisis-le dans « Nouvel essai » pour le comparer.
        </Typography>
      </Box>
      <Box
        sx={{
          display: 'grid',
          gap: 2.5,
          gridTemplateColumns: { xs: 'minmax(0, 1fr)', lg: 'minmax(0, 1.4fr) minmax(0, 1fr)' },
          alignItems: 'start',
        }}
      >
        <Paper sx={{ p: 3 }}>
          <Typography variant="h2">Ajouter un modèle</Typography>
          <Box
            component="form"
            onSubmit={(e) => {
              e.preventDefault()
              verifier()
            }}
            sx={{ display: 'flex', flexWrap: 'wrap', gap: 1, mt: 1.5 }}
          >
            <TextField
              size="small"
              label="Nom ou adresse sur Hugging Face"
              placeholder="Qwen/Qwen3-Embedding-0.6B"
              value={nom}
              onChange={(e) => setNom(e.target.value)}
              sx={{ flex: '1 1 280px' }}
            />
            <Button type="submit" variant="contained" disabled={attente || !nom.trim()}>
              {attente ? 'Attends…' : 'Vérifier'}
            </Button>
          </Box>
          <Typography color="textSecondary" sx={{ mt: 1 }}>
            La vérification lit seulement sa fiche. Rien n'est téléchargé avant ton accord.
          </Typography>
          {erreur && (
            <Alert severity="error" sx={{ mt: 2 }}>
              {erreur}
            </Alert>
          )}
          {examen && <FicheExamen examen={examen} carte={carte} occupe={occupe || attente} ajouter={ajouter} />}
        </Paper>
        <Box sx={{ display: 'flex', flexDirection: 'column', gap: 2.5 }}>
          {travail?.sorte === 'modele' && <Avancement key={travail.etat} travail={travail} />}
          <Paper sx={{ p: 3 }}>
            <Typography variant="h2">Ce que ragwright refuse</Typography>
            <Typography sx={{ mt: 1 }}>
              Un modèle vient d'un inconnu. ragwright refuse ceux qui demandent d'exécuter leur propre code, ceux dont les
              poids ne sont pas au format safetensors, et ceux qui sont trop grands pour ta carte.
            </Typography>
          </Paper>
        </Box>
      </Box>
      <Paper sx={{ p: 3 }}>
        <Typography variant="h2">Tes modèles</Typography>
        <TableContainer sx={{ mt: 1 }}>
          <Table>
            <TableHead>
              <TableRow>
                <TableCell>Modèle</TableCell>
                <TableCell>Licence</TableCell>
                <TableCell align="right">Poids</TableCell>
                <TableCell align="right">Mémoire mesurée</TableCell>
                <TableCell align="right">Passages longs par seconde</TableCell>
              </TableRow>
            </TableHead>
            <TableBody>
              {modeles.map((m) => (
                <TableRow key={m.nom}>
                  <TableCell>
                    <b>{m.nom}</b>
                    {!m.ajoute && <Box color="text.secondary">Le modèle d'origine de ragwright</Box>}
                  </TableCell>
                  <TableCell>{m.licence || 'non précisée'}</TableCell>
                  <TableCell align="right">{ecrireGo(m.poids)}</TableCell>
                  <TableCell align="right">{m.memoire ? ecrireGo(m.memoire) : 'pas mesurée'}</TableCell>
                  <TableCell align="right">{m.vitesse ? m.vitesse.toLocaleString('fr-FR') : 'pas mesurée'}</TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </TableContainer>
        {modeles.length > 1 && (
          <Button variant="contained" color="secondary" onClick={essayer} sx={{ mt: 2 }}>
            En essayer un
          </Button>
        )}
      </Paper>
    </Box>
  )
}
