import Alert from '@mui/material/Alert'
import Box from '@mui/material/Box'
import Button from '@mui/material/Button'
import Checkbox from '@mui/material/Checkbox'
import FormControlLabel from '@mui/material/FormControlLabel'
import MenuItem from '@mui/material/MenuItem'
import Paper from '@mui/material/Paper'
import TextField from '@mui/material/TextField'
import Typography from '@mui/material/Typography'
import { useState, type ReactNode } from 'react'

import {
  agirSurProjet,
  deposerPdf,
  donnerAccord,
  ecrireObjectif,
  type EtapeProjet,
  type EtatProjet,
  type Travail,
} from '../api.ts'
import { COULEURS } from '../theme.ts'
import { Avancement } from './Avancement.tsx'

const ETAPES: { nom: EtapeProjet; titre: string }[] = [
  { nom: 'lecture', titre: 'Lire le PDF' },
  { nom: 'accord', titre: 'Donner ton accord' },
  { nom: 'questions', titre: 'Écrire les questions' },
  { nom: 'validation', titre: 'Valider les questions' },
  { nom: 'essai', titre: 'Faire un premier essai' },
  { nom: 'objectif', titre: "Écrire l'objectif" },
]

/** Lance une action, et garde son erreur pour la montrer. */
function useAction(apres: () => void): [string, boolean, (action: () => Promise<unknown>) => void] {
  const [erreur, setErreur] = useState('')
  const [attente, setAttente] = useState(false)
  const agir = async (action: () => Promise<unknown>) => {
    setAttente(true)
    setErreur('')
    try {
      await action()
      apres()
    } catch (e) {
      setErreur((e as Error).message)
    } finally {
      setAttente(false)
    }
  }
  return [erreur, attente, agir]
}

/** Formulaire où l'on dépose un PDF. */
function Depot({ occupe, cree }: { occupe: boolean; cree: (nom: string) => void }) {
  const [fichier, setFichier] = useState<File | null>(null)
  const [titre, setTitre] = useState('')
  const [langue, setLangue] = useState('french')
  const [questions, setQuestions] = useState(20)
  const [survol, setSurvol] = useState(false)
  const [erreur, attente, agir] = useAction(() => {})
  const choisir = (choisi?: File) => {
    if (!choisi) return
    setFichier(choisi)
    if (!titre) setTitre(choisi.name.replace(/\.pdf$/i, '').replace(/[-_]+/g, ' '))
  }
  const deposer = () =>
    agir(async () => {
      // Deux lots, et autant de tableaux que de textes dans chacun
      const moitie = questions / 4
      const travail = await deposerPdf(fichier!, { titre, langue, tableaux: Math.floor(moitie), textes: Math.ceil(moitie) })
      cree(travail.groupe)
    })
  return (
    <Paper sx={{ p: 3 }}>
      <Typography variant="h2">Nouveau projet</Typography>
      <Box
        onDragOver={(e) => {
          e.preventDefault()
          setSurvol(true)
        }}
        onDragLeave={() => setSurvol(false)}
        onDrop={(e) => {
          e.preventDefault()
          setSurvol(false)
          choisir(e.dataTransfer.files[0])
        }}
        sx={{
          mt: 2,
          p: 4,
          textAlign: 'center',
          border: `2px dashed ${survol ? COULEURS.encre : COULEURS.gris}`,
          bgcolor: survol ? COULEURS.jaunePale : undefined,
        }}
      >
        <Typography sx={{ mb: 1.5, overflowWrap: 'anywhere' }}>
          {fichier ? <b>{fichier.name}</b> : 'Glisse un PDF ici, ou choisis-le sur ton ordinateur.'}
        </Typography>
        <Button component="label" variant="outlined">
          {fichier ? 'Changer de PDF' : 'Choisir un PDF'}
          <input
            type="file"
            accept="application/pdf,.pdf"
            aria-label="PDF du projet"
            onChange={(e) => choisir(e.target.files?.[0])}
            style={{ position: 'absolute', opacity: 0, width: 1, height: 1 }}
          />
        </Button>
      </Box>
      <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: 2, mt: 2.5 }}>
        <TextField
          size="small"
          label="Nom du document"
          value={titre}
          onChange={(e) => setTitre(e.target.value)}
          helperText="Il est écrit devant chaque passage."
          slotProps={{ htmlInput: { maxLength: 80 } }}
          sx={{ flex: '2 1 260px' }}
        />
        <TextField select size="small" label="Langue" value={langue} onChange={(e) => setLangue(e.target.value)} sx={{ flex: '1 1 130px' }}>
          <MenuItem value="french">français</MenuItem>
          <MenuItem value="english">anglais</MenuItem>
        </TextField>
        <TextField
          select
          size="small"
          label="Questions à valider"
          value={questions}
          onChange={(e) => setQuestions(Number(e.target.value))}
          helperText={`Environ ${questions} minutes pour toi.`}
          sx={{ flex: '1 1 190px' }}
        >
          {[20, 40, 60].map((n) => (
            <MenuItem key={n} value={n}>
              {n} questions
            </MenuItem>
          ))}
        </TextField>
      </Box>
      <Typography color="textSecondary" sx={{ mt: 2 }}>
        Le PDF est lu sur ton ordinateur. À cette étape, rien n'est envoyé ailleurs.
      </Typography>
      {erreur && (
        <Alert severity="error" sx={{ mt: 2 }}>
          {erreur}
        </Alert>
      )}
      <Button
        variant="contained"
        color="secondary"
        size="large"
        disabled={!fichier || titre.trim().length < 2 || attente || occupe}
        onClick={deposer}
        sx={{ mt: 2 }}
      >
        {attente ? 'Envoi…' : 'Créer le projet et lire le PDF'}
      </Button>
    </Paper>
  )
}

/** Ce que ragwright a compris du PDF. */
function Lecture({ projet }: { projet: EtatProjet }) {
  return projet.documents.map((d) => (
    <Box key={d.nom} component="dl" sx={{ m: 0, mt: 1.5, display: 'flex', flexWrap: 'wrap', gap: 3 }}>
      {[
        ['Pages', d.pages],
        ['Titres', d.titres],
        ['Tableaux', d.tableaux],
        ['Mots introuvables', d.perdus],
      ].map(([nom, nombre]) => (
        <Box key={nom}>
          <Typography component="dt" color="textSecondary">
            {nom}
          </Typography>
          <Box component="dd" sx={{ m: 0, fontSize: 24, fontWeight: 700 }}>
            {nombre.toLocaleString('fr-FR')}
          </Box>
        </Box>
      ))}
    </Box>
  ))
}

/** Demande l'accord avant tout envoi au modèle qui écrit les questions. */
function DemandeAccord({ projet, occupe, accepter }: { projet: EtatProjet; occupe: boolean; accepter: () => void }) {
  const [coche, setCoche] = useState(false)
  return (
    <>
      <Typography sx={{ mt: 1 }}>
        <b>{projet.llm}</b>, le modèle d'Anthropic, va écrire {projet.voulues} questions. Pour cela, ragwright lui envoie des extraits du document : environ une
        page autour de chaque endroit tiré au sort, puis des passages qui ressemblent à chaque question. À la fin,{' '}
        <b>une grande partie du document peut avoir été envoyée.</b>
      </Typography>
      <Typography sx={{ mt: 1 }}>
        Le modèle n'a aucun outil : il lit ces extraits et répond, et ragwright vérifie. Les appels utilisent ton abonnement
        Claude. Leur bibliothèque confie aussi de petites tâches de fond à Haiku, un modèle moins cher d'Anthropic. N'accepte pas pour un document confidentiel, ou avec des données
        personnelles.
      </Typography>
      <FormControlLabel
        sx={{ mt: 1.5 }}
        control={<Checkbox checked={coche} onChange={(e) => setCoche(e.target.checked)} />}
        label={`J'accepte d'envoyer des passages de « ${projet.titre} » à ${projet.llm}, chez Anthropic`}
      />
      <Box>
        <Button variant="contained" color="secondary" disabled={!coche || occupe} onClick={accepter} sx={{ mt: 1 }}>
          Accepter et écrire les questions
        </Button>
      </Box>
    </>
  )
}

/** Objectif, écrit une seule fois après le premier essai. */
function Objectif({ projet, occupe, ecrire }: {
  projet: EtatProjet
  occupe: boolean
  ecrire: (objectif: { trouvees: number; essais: number; raison: string }) => void
}) {
  const premier = projet.premier ?? 0
  const [trouvees, setTrouvees] = useState(Math.min(projet.travail, premier + Math.max(1, Math.round(projet.travail / 10))))
  const [essais, setEssais] = useState(5)
  const [raison, setRaison] = useState('')
  return (
    <>
      <Typography sx={{ mt: 1 }}>
        Le premier essai trouve <b>{premier} questions sur {projet.travail}</b>. Choisis combien tu veux en trouver, avant de voir
        d'autres résultats. L'objectif ne changera plus.
      </Typography>
      <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: 2, mt: 2 }}>
        <TextField
          type="number"
          size="small"
          label={`Questions sur ${projet.travail}`}
          value={trouvees}
          onChange={(e) => setTrouvees(Number(e.target.value))}
          slotProps={{ htmlInput: { min: 1, max: projet.travail } }}
          sx={{ width: 150 }}
        />
        <TextField
          type="number"
          size="small"
          label="Essais de l'agent"
          value={essais}
          onChange={(e) => setEssais(Number(e.target.value))}
          slotProps={{ htmlInput: { min: 1, max: 20 } }}
          sx={{ width: 150 }}
        />
        <TextField size="small" label="Pourquoi ce nombre ?" value={raison} onChange={(e) => setRaison(e.target.value)} sx={{ flex: '1 1 260px' }} />
      </Box>
      <Button
        variant="contained"
        color="secondary"
        disabled={occupe || raison.trim().length < 3}
        onClick={() => ecrire({ trouvees, essais, raison })}
        sx={{ mt: 2 }}
      >
        Écrire l'objectif
      </Button>
    </>
  )
}

interface PropsParcours {
  projet: EtatProjet
  occupe: boolean
  suivre: () => void
  voirResultats: () => void
}

/** Les étapes d'un projet. Seule la prochaine a un bouton. */
function Parcours({ projet, occupe, suivre, voirResultats }: PropsParcours) {
  const [erreur, attente, agir] = useAction(suivre)
  const bloque = occupe || attente
  const { nom } = projet
  const bouton = (texte: string, action: () => Promise<unknown>) => (
    <Button variant="contained" color="secondary" disabled={bloque} onClick={() => agir(action)} sx={{ mt: 1.5 }}>
      {texte}
    </Button>
  )
  const remplacer = projet.refusees > 0 && (
    <Button variant="outlined" disabled={bloque} onClick={() => agir(() => agirSurProjet(nom, 'questions'))} sx={{ mt: 1.5 }}>
      {projet.refusees > 1 ? `Remplacer les ${projet.refusees} questions refusées` : 'Remplacer la question refusée'}
    </Button>
  )
  const valider = (
    <Button variant="contained" color="secondary" href={`/valider/${nom}/`} disabled={bloque} sx={{ mt: 1.5 }}>
      {projet.jugees ? 'Continuer la validation' : 'Commencer la validation'}
    </Button>
  )
  const contenus: Record<EtapeProjet, ReactNode> = {
    lecture: bouton('Lire le PDF', () => agirSurProjet(nom, 'lecture')),
    accord: (
      <DemandeAccord
        projet={projet}
        occupe={bloque}
        accepter={() =>
          agir(async () => {
            await donnerAccord(nom)
            await agirSurProjet(nom, 'questions')
          })
        }
      />
    ),
    questions: (
      <>
        <Typography sx={{ mt: 1 }}>Ton accord est noté. Un travail arrêté reprend où il en était.</Typography>
        {bouton('Écrire les questions', () => agirSurProjet(nom, 'questions'))}
      </>
    ),
    validation: (
      <>
        <Typography sx={{ mt: 1 }}>
          {projet.jugees} questions jugées sur {projet.ecrites}. Lis chaque question avec la page du PDF à côté, puis clique
          sur « J'ai fini ». La moitié des questions sera cachée : elle ne servira qu'à la mesure finale.
        </Typography>
        <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: 1 }}>
          {valider}
          {projet.jugees === projet.ecrites && remplacer}
        </Box>
      </>
    ),
    essai: (
      <>
        <Typography sx={{ mt: 1 }}>
          {projet.travail} questions pour régler le système, et {projet.cachees} cachées.
          {projet.a_revoir > 0 && ` Les ${projet.a_revoir} questions « à revoir » ne sont pas utilisées.`} Le premier essai
          utilise la recette fixe, la même pour tous les projets. Ensuite, les questions ne changent plus.
        </Typography>
        <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: 1 }}>
          {bouton('Lancer le premier essai', () => agirSurProjet(nom, 'essai'))}
          {remplacer}
          <Button href={`/valider/${nom}/`} disabled={bloque} sx={{ mt: 1.5 }}>
            Revoir mes avis
          </Button>
        </Box>
      </>
    ),
    objectif: <Objectif projet={projet} occupe={bloque} ecrire={(objectif) => agir(() => ecrireObjectif(nom, objectif))} />,
    pret: null,
  }
  const rang = projet.etape === 'pret' ? ETAPES.length : ETAPES.findIndex((e) => e.nom === projet.etape)
  return (
    <Paper sx={{ p: 3 }}>
      <Typography variant="h2">{projet.titre}</Typography>
      {projet.etape === 'pret' && (
        <Box sx={{ mt: 1 }}>
          <Typography>Le projet est prêt : tu peux comparer des réglages dans « Nouvel essai ».</Typography>
          <Button variant="contained" color="secondary" onClick={voirResultats} sx={{ mt: 1.5 }}>
            Voir les résultats
          </Button>
        </Box>
      )}
      <Box component="ol" sx={{ listStyle: 'none', m: 0, mt: 2, p: 0 }}>
        {ETAPES.map((etape, i) => (
          <Box
            component="li"
            key={etape.nom}
            aria-current={i === rang ? 'step' : undefined}
            sx={{
              px: 1.5,
              py: 1.5,
              borderTop: `1px solid ${COULEURS.trait}`,
              bgcolor: i === rang ? COULEURS.jaunePale : undefined,
              color: i > rang ? 'text.secondary' : undefined,
            }}
          >
            <Box sx={{ display: 'flex', justifyContent: 'space-between', gap: 2 }}>
              <b>
                {i + 1}. {etape.titre}
              </b>
              <span>{i < rang ? 'fait' : i > rang ? 'à venir' : 'maintenant'}</span>
            </Box>
            {etape.nom === 'lecture' && i < rang && <Lecture projet={projet} />}
            {i === rang && contenus[etape.nom]}
          </Box>
        ))}
      </Box>
      {erreur && (
        <Alert severity="error" sx={{ mt: 2 }}>
          {erreur}
        </Alert>
      )}
    </Paper>
  )
}

interface Props {
  /** Projet choisi, ou null si le groupe est fourni avec ragwright. */
  projet: EtatProjet | null
  travail: Travail | null
  suivre: () => void
  ouvrir: (nom: string) => void
  voirResultats: () => void
}

/** Écran Projets : déposer un PDF, puis avancer jusqu'au premier essai. */
export function EcranProjets({ projet, travail, suivre, ouvrir, voirResultats }: Props) {
  const [nouveau, setNouveau] = useState(!projet)
  const occupe = travail?.etat === 'en_cours'
  const sien = travail && travail.groupe === projet?.nom && travail.sorte !== 'modele' ? travail : null
  // « À toi de les valider » n'a plus de sens une fois la validation finie
  const depasse = sien?.sorte === 'questions' && sien.etat === 'fini' && projet?.etape !== 'validation'
  return (
    <Box sx={{ display: 'flex', flexDirection: 'column', gap: 2.5 }}>
      <Box sx={{ display: 'flex', flexWrap: 'wrap', justifyContent: 'space-between', alignItems: 'start', gap: 2 }}>
        <Box>
          <Typography variant="h1">Tes documents</Typography>
          <Typography color="textSecondary" sx={{ mt: 1, maxWidth: '75ch' }}>
            Dépose un PDF, fais écrire des questions, valide-les, puis mesure un premier réglage.
          </Typography>
        </Box>
        {projet && (
          <Button variant="outlined" onClick={() => setNouveau(!nouveau)}>
            {nouveau ? `Revenir à « ${projet.titre} »` : 'Nouveau projet'}
          </Button>
        )}
      </Box>
      <Box
        sx={{
          display: 'grid',
          gap: 2.5,
          gridTemplateColumns: { xs: 'minmax(0, 1fr)', lg: 'minmax(0, 1.7fr) minmax(0, 1fr)' },
          alignItems: 'start',
        }}
      >
        {nouveau || !projet ? (
          <Depot
            occupe={occupe}
            cree={(nom) => {
              suivre()
              ouvrir(nom)
            }}
          />
        ) : (
          <Parcours key={projet.etape} projet={projet} occupe={occupe} suivre={suivre} voirResultats={voirResultats} />
        )}
        <Box>
          {sien && !nouveau && !depasse && <Avancement key={sien.etat} travail={sien} voirResultats={voirResultats} />}
          {occupe && !sien && <Alert severity="info">Un autre travail est en cours. Attends sa fin pour continuer.</Alert>}
        </Box>
      </Box>
    </Box>
  )
}
