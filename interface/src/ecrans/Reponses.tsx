import Alert from '@mui/material/Alert'
import Box from '@mui/material/Box'
import Button from '@mui/material/Button'
import ButtonBase from '@mui/material/ButtonBase'
import Link from '@mui/material/Link'
import Paper from '@mui/material/Paper'
import Table from '@mui/material/Table'
import TableBody from '@mui/material/TableBody'
import TableCell from '@mui/material/TableCell'
import TableContainer from '@mui/material/TableContainer'
import TableHead from '@mui/material/TableHead'
import TableRow from '@mui/material/TableRow'
import ToggleButton from '@mui/material/ToggleButton'
import ToggleButtonGroup from '@mui/material/ToggleButtonGroup'
import Typography from '@mui/material/Typography'
import { useState } from 'react'

import type { Endroit } from '../adresse.ts'
import { lireMesures, lireReponse, lireReponses, type LigneMesure, type LigneReponse, type Mesures } from '../api.ts'
import { COULEURS } from '../theme.ts'
import { useLecture } from '../useLecture.ts'
import { abreger, choisirMesure, conseiller, ecrireTokens, NOMS_CAS } from './cas.ts'
import { MesureFinale } from './MesureFinale.tsx'
import { DetailReponse } from './DetailReponse.tsx'

type Filtre = 'ratees' | 'justes' | 'pieges'

const garder = (reponses: LigneReponse[], filtre: Filtre) =>
  reponses.filter((r) => (filtre === 'pieges' ? r.piege : !r.piege && r.reussie === (filtre === 'justes')))

/** Une ligne par LLM et par limite de tokens. */
function TableauMesures({ mesures, choisie, choisir }: {
  mesures: Mesures
  choisie: LigneMesure
  choisir: (ligne: LigneMesure) => void
}) {
  return (
    <Paper sx={{ p: 3 }}>
      <Typography variant="h2">Qui répond, et avec combien de texte</Typography>
      <Typography color="textSecondary" sx={{ mb: 1 }}>
        Clique sur une ligne pour voir ses réponses. Les passages viennent de l'essai {mesures.essai}.
      </Typography>
      <TableContainer>
        <Table sx={{ minWidth: 680 }}>
          <TableHead>
            <TableRow>
              <TableCell>Modèle</TableCell>
              <TableCell>Tokens lus</TableCell>
              <TableCell>Preuve lue</TableCell>
              <TableCell sx={{ width: '34%' }}>Réponses justes sur {mesures.questions}</TableCell>
              <TableCell>Pièges évités</TableCell>
              <TableCell>Temps</TableCell>
            </TableRow>
          </TableHead>
          <TableBody>
            {mesures.lignes.map((l) => (
              <TableRow
                key={`${l.modele}/${l.limite}`}
                hover
                onClick={() => choisir(l)}
                sx={{ cursor: 'pointer', bgcolor: l === choisie ? COULEURS.jaunePale : undefined }}
              >
                <TableCell component="th" scope="row">
                  <Link
                    component="button"
                    aria-label={`Voir les réponses de ${l.nom} avec ${ecrireTokens(l.limite)}`}
                    aria-pressed={l === choisie}
                    underline={l === choisie ? 'always' : 'hover'}
                    sx={{ fontSize: 15, fontWeight: 700, textAlign: 'left' }}
                  >
                    {l.nom}
                  </Link>
                </TableCell>
                <TableCell>{l.limite.toLocaleString('fr-FR')}</TableCell>
                <TableCell>{l.lues}</TableCell>
                <TableCell>
                  <Box sx={{ display: 'flex', alignItems: 'center', gap: 1.25 }}>
                    <Box component="b" sx={{ width: 24 }}>
                      {l.justes}
                    </Box>
                    <Box sx={{ flex: 1, height: 14, bgcolor: '#e3e8ed' }}>
                      <Box
                        sx={{
                          width: `${(100 * l.justes) / mesures.questions}%`,
                          height: '100%',
                          bgcolor: l === choisie ? COULEURS.encre : COULEURS.gris,
                        }}
                      />
                    </Box>
                  </Box>
                </TableCell>
                <TableCell>
                  {l.pieges_evites} sur {l.pieges}
                </TableCell>
                <TableCell>{l.secondes.toLocaleString('fr-FR', { minimumFractionDigits: 1 })} s</TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </TableContainer>
      <Typography color="textSecondary" sx={{ mt: 2 }}>
        <b>Piège :</b> une question dont la réponse n'est pas dans le document. Le LLM doit dire qu'il ne trouve pas.
      </Typography>
    </Paper>
  )
}

function Compte({ nombre, titre, detail, bon = false }: { nombre: number; titre: string; detail: string; bon?: boolean }) {
  return (
    <Box sx={{ display: 'flex', gap: 2 }}>
      <Box component="b" sx={{ fontSize: 30, lineHeight: 1, flex: '0 0 46px', color: bon ? COULEURS.vert : COULEURS.rouge }}>
        {nombre}
      </Box>
      <Box>
        <b>{titre}</b>
        {detail && <Box sx={{ color: COULEURS.texteDoux }}>{detail}</Box>}
      </Box>
    </Box>
  )
}

/** Range les réponses entre la recherche et le LLM. */
function QuiSEstTrompe({ mesure }: { mesure: LigneMesure }) {
  const reserves = [
    mesure.sans_contexte > 0 && `${mesure.sans_contexte} sans tout le contexte`,
    mesure.a_verifier > 0 && `${mesure.a_verifier} à vérifier`,
  ].filter(Boolean)
  return (
    <Paper sx={{ p: 3 }}>
      <Typography variant="h2">Qui s'est trompé ?</Typography>
      <Typography color="textSecondary" sx={{ mb: 2 }}>
        {mesure.nom}, {ecrireTokens(mesure.limite)} lus
      </Typography>
      <Box sx={{ display: 'grid', gap: 1.5 }}>
        <Compte
          bon
          nombre={mesure.justes}
          titre="Réponses justes"
          detail={reserves.length ? `dont ${reserves.join(' et ')}` : ''}
        />
        <Compte
          nombre={mesure.fausses + mesure.prudentes}
          titre="Erreurs du LLM"
          detail={`La preuve est lue : ${mesure.fausses} pas justes, ${mesure.prudentes} trop prudentes.`}
        />
        <Compte
          nombre={mesure.recherche}
          titre="Erreurs de la recherche"
          detail="La preuve n'était pas dans les passages."
        />
      </Box>
      <Typography sx={{ mt: 2.5, bgcolor: COULEURS.jaunePale, borderRadius: 1, p: 1.5 }}>
        <b>À améliorer d'abord :</b> {conseiller(mesure)}
      </Typography>
    </Paper>
  )
}

interface Props {
  groupe: string
  endroit: Endroit
  version: number
  aller: (changement: Partial<Endroit>) => void
  poser: () => void
}

/** Écran Réponses : les totaux, puis chaque réponse avec sa source. */
export function EcranReponses({ groupe, endroit, version, aller, poser }: Props) {
  const mesures = useLecture(groupe, () => lireMesures(groupe), version)
  if (mesures.erreur) return <Alert severity="error">{mesures.erreur}</Alert>
  if (!mesures.donnees) return <Typography>Chargement…</Typography>
  if (mesures.donnees.finale.length > 0) return <MesureFinale lignes={mesures.donnees.finale} poser={poser} />
  if (mesures.donnees.lignes.length === 0)
    return (
      <Alert severity="info" action={<Button color="inherit" onClick={poser}>Poser une question</Button>}>
        Ces documents n'ont pas encore de réponses notées. Tu peux déjà leur poser une question.
      </Alert>
    )
  return <Contenu groupe={groupe} endroit={endroit} mesures={mesures.donnees} aller={aller} />
}

function Contenu({ groupe, endroit, mesures, aller }: Pick<Props, 'groupe' | 'endroit' | 'aller'> & { mesures: Mesures }) {
  const [filtre, setFiltre] = useState<Filtre>('ratees')
  const mesure = choisirMesure(mesures.lignes, endroit.modele, endroit.limite)
  const cle = `${groupe}/${mesure.modele}/${mesure.limite}`
  const liste = useLecture(cle, () => lireReponses(groupe, mesure))
  const montrees = garder(liste.donnees ?? [], filtre)
  const choisie = endroit.question || montrees[0]?.id || ''
  const detail = useLecture(choisie && `${cle}/${choisie}`, () => lireReponse(groupe, mesure, choisie))
  const erreur = liste.erreur ?? detail.erreur
  const ouvrir = (question: string, { modele, limite }: Pick<LigneMesure, 'modele' | 'limite'> = mesure) =>
    aller({ modele, limite, question })
  const nommer = (modele: string) => abreger(mesures.lignes.find((l) => l.modele === modele)?.nom ?? modele)

  return (
    <Box sx={{ display: 'flex', flexDirection: 'column', gap: 2.5 }}>
      <Box>
        <Typography variant="h1">
          {abreger(mesure.nom)} répond juste à {mesure.justes} questions sur {mesures.questions}, avec{' '}
          {ecrireTokens(mesure.limite)}.
        </Typography>
        <Typography color="textSecondary" sx={{ mt: 1, maxWidth: '75ch' }}>
          Ces questions ont déjà servi à régler la recherche : les résultats sont un peu trop bons. Les notes viennent de
          l'agent juge. Il était d'accord avec une personne sur 39 réponses sur 40.
        </Typography>
      </Box>
      <Box
        sx={{
          display: 'grid',
          gap: 2.5,
          gridTemplateColumns: { xs: 'minmax(0, 1fr)', lg: 'minmax(0, 1.9fr) minmax(0, 1fr)' },
          alignItems: 'start',
        }}
      >
        <TableauMesures mesures={mesures} choisie={mesure} choisir={(l) => ouvrir('', l)} />
        <QuiSEstTrompe mesure={mesure} />
      </Box>
      <Box
        sx={{
          display: 'grid',
          gap: 2.5,
          gridTemplateColumns: { xs: 'minmax(0, 1fr)', md: '340px minmax(0, 1fr)' },
          alignItems: 'start',
        }}
      >
        <Paper component="nav" aria-label="Réponses" sx={{ p: 2, position: { md: 'sticky' }, top: 16 }}>
          <Typography variant="h2">
            Réponses de {abreger(mesure.nom)}, {ecrireTokens(mesure.limite)}
          </Typography>
          <ToggleButtonGroup
            exclusive
            fullWidth
            size="small"
            value={filtre}
            aria-label="Réponses affichées"
            onChange={(_, choix: Filtre | null) => {
              if (!choix) return
              setFiltre(choix)
              ouvrir('')
            }}
            sx={{ my: 1.5 }}
          >
            <ToggleButton value="ratees">Pas justes</ToggleButton>
            <ToggleButton value="justes">Justes</ToggleButton>
            <ToggleButton value="pieges">Pièges</ToggleButton>
          </ToggleButtonGroup>
          <Typography color="textSecondary" sx={{ mb: 1 }}>
            {liste.donnees ? `${montrees.length} question${montrees.length > 1 ? 's' : ''}` : liste.erreur ? '' : 'Chargement…'}
          </Typography>
          <Box sx={{ maxHeight: { xs: 260, md: 'calc(100vh - 220px)' }, overflowY: 'auto' }}>
            {montrees.map((r) => (
              <ButtonBase
                key={r.id}
                onClick={() => ouvrir(r.id)}
                aria-current={r.id === choisie}
                sx={{
                  display: 'block',
                  width: '100%',
                  textAlign: 'left',
                  p: 1.25,
                  borderTop: `1px solid ${COULEURS.trait}`,
                  bgcolor: r.id === choisie ? COULEURS.jaune : undefined,
                  '&:hover': { bgcolor: r.id === choisie ? COULEURS.jaune : COULEURS.fond },
                  '&:focus-visible': { outline: `2px solid ${COULEURS.encre}`, outlineOffset: -2 },
                }}
              >
                <Box sx={{ display: 'flex', justifyContent: 'space-between', gap: 1 }}>
                  <b>{r.id}</b>
                  <Box component="span" sx={{ fontWeight: 600, color: r.reussie ? COULEURS.vert : COULEURS.rouge }}>
                    {NOMS_CAS[r.cas]}
                  </Box>
                </Box>
                {r.texte}
              </ButtonBase>
            ))}
          </Box>
        </Paper>
        <Box sx={{ minWidth: 0 }}>
          {erreur && <Alert severity="error">{erreur}</Alert>}
          {!erreur && choisie && !detail.donnees && <Typography>Chargement…</Typography>}
          {!erreur && detail.donnees && (
            <DetailReponse
              key={`${cle}/${detail.donnees.id}`}
              groupe={groupe}
              detail={detail.donnees}
              nom={abreger(mesure.nom)}
              nommer={nommer}
              comparer={(modele) => ouvrir(choisie, { modele, limite: mesure.limite })}
            />
          )}
        </Box>
      </Box>
    </Box>
  )
}
