import '@xyflow/react/dist/style.css'

import Box from '@mui/material/Box'
import {
  Handle,
  MarkerType,
  Position,
  ReactFlow,
  type Edge,
  type Node,
  type NodeProps,
  type BuiltInEdge,
} from '@xyflow/react'

import { COULEURS } from '../theme.ts'
import type { Etape, Lien, Marque, NomEtape } from './schema.ts'

const LARGEUR = 160
const HAUTEUR = 112
const PAS_COLONNE = 190
const PAS_LIGNE = 146

type Donnees = { etape: Etape; marque: Marque | null; choisie: boolean; cachee: boolean; choisir: (nom: NomEtape) => void }
type Noeud = Node<Donnees, 'etape'>

const FONDS = { suivi: COULEURS.jaune, bien: '#cfe8dc', mal: '#f6d3cf' }

/** Points où les flèches arrivent et partent. Ils sont invisibles. */
function Attaches() {
  const cache = { opacity: 0, pointerEvents: 'none' as const }
  return (
    <>
      <Handle id="gauche" type="target" position={Position.Left} style={cache} />
      <Handle id="haut" type="target" position={Position.Top} style={cache} />
      <Handle id="dessous" type="target" position={Position.Bottom} style={cache} />
      <Handle id="droite" type="source" position={Position.Right} style={cache} />
      <Handle id="bas" type="source" position={Position.Bottom} style={cache} />
      <Handle id="dessus" type="source" position={Position.Top} style={cache} />
    </>
  )
}

function CarteEtape({ data }: NodeProps<Noeud>) {
  const { etape, marque, choisie, cachee, choisir } = data
  return (
    <>
      <Attaches />
      <Box
        component="button"
        type="button"
        className="nodrag nopan"
        aria-pressed={choisie}
        onClick={() => choisir(etape.nom)}
        sx={{
          font: 'inherit',
          color: COULEURS.encre,
          textAlign: 'left',
          cursor: 'pointer',
          width: LARGEUR,
          height: HAUTEUR,
          p: 1.25,
          display: 'block',
          // React Flow coupe les clics sur une carte qu'on ne peut pas déplacer
          pointerEvents: 'all',
          bgcolor: '#fff',
          border: `${choisie ? 3 : 1}px solid ${choisie ? COULEURS.encre : COULEURS.gris}`,
          borderRadius: 1,
          opacity: cachee ? 0.35 : 1,
          transition: 'opacity 250ms',
          '&:hover': { bgcolor: COULEURS.fond },
          '&:focus-visible': { outline: `3px solid ${COULEURS.jaune}`, outlineOffset: 2 },
        }}
      >
        <b>{etape.titre}</b>
        <Box sx={{ fontSize: 14, color: COULEURS.texteDoux, lineHeight: 1.3 }}>{etape.resume}</Box>
        {marque && !cachee && (
          <Box component="span" sx={{ display: 'inline-block', mt: 0.75, px: 1, fontWeight: 700, bgcolor: FONDS[marque.ton] }}>
            {marque.texte}
          </Box>
        )}
      </Box>
    </>
  )
}

const TYPES = { etape: CarteEtape }

/** Choisit par où une flèche sort et entre, pour ne passer sur aucune carte. */
function relier(lien: Lien, places: Map<NomEtape, Etape>): Pick<Edge, 'sourceHandle' | 'targetHandle'> {
  const de = places.get(lien.de)!
  const vers = places.get(lien.vers)!
  if (lien.detour) return { sourceHandle: 'bas', targetHandle: 'dessous' }
  if (de.colonne === vers.colonne)
    return de.ligne < vers.ligne
      ? { sourceHandle: 'bas', targetHandle: 'haut' }
      : { sourceHandle: 'dessus', targetHandle: 'dessous' }
  if (de.nom === 'decoupage' && vers.ligne > de.ligne) return { sourceHandle: 'bas', targetHandle: 'gauche' }
  return { sourceHandle: 'droite', targetHandle: 'gauche' }
}

interface Props {
  etapes: Etape[]
  liens: Lien[]
  marques: Map<NomEtape, Marque | null>
  choisie: NomEtape
  visibles: Set<NomEtape>
  choisir: (nom: NomEtape) => void
}

/** Le schéma du RAG de cet essai. Chaque carte s'ouvre au clic. */
export function DessinSchema({ etapes, liens, marques, choisie, visibles, choisir }: Props) {
  const places = new Map(etapes.map((e) => [e.nom, e]))
  const noeuds: Noeud[] = etapes.map((etape) => ({
    id: etape.nom,
    type: 'etape',
    position: { x: etape.colonne * PAS_COLONNE, y: etape.ligne * PAS_LIGNE },
    data: { etape, marque: marques.get(etape.nom) ?? null, choisie: etape.nom === choisie, cachee: !visibles.has(etape.nom), choisir },
  }))
  const aretes: BuiltInEdge[] = liens.map((lien) => {
    const visible = visibles.has(lien.de) && visibles.has(lien.vers)
    const couleur = visible ? COULEURS.texteDoux : COULEURS.trait
    return {
      id: `${lien.de}-${lien.vers}`,
      source: lien.de,
      target: lien.vers,
      ...relier(lien, places),
      type: 'smoothstep',
      // La question tourne près de la recherche : sinon son trait se confond avec celui
      // du découpage, qui descend au milieu
      pathOptions: lien.de === 'question' ? { offset: 8, stepPosition: 0.9 } : { offset: lien.detour ? 22 : 8 },
      style: { stroke: couleur, strokeWidth: 2 },
      markerEnd: { type: MarkerType.ArrowClosed, color: couleur },
    }
  })
  const colonnes = Math.max(...etapes.map((e) => e.colonne)) + 1
  const lignes = Math.max(...etapes.map((e) => e.ligne))
  const largeur = (colonnes - 1) * PAS_COLONNE + LARGEUR
  const hauteur = lignes * PAS_LIGNE + HAUTEUR + 44
  return (
    // Le dessin garde sa taille : sur un petit écran, on le fait défiler
    <Box sx={{ overflowX: 'auto' }} tabIndex={0} role="region" aria-label="Schéma du RAG">
      <Box sx={{ width: largeur + 8, height: hauteur, mx: 'auto' }}>
        <ReactFlow
          nodes={noeuds}
          edges={aretes}
          nodeTypes={TYPES}
          defaultViewport={{ x: 4, y: 4, zoom: 1 }}
          nodesDraggable={false}
          nodesConnectable={false}
          nodesFocusable={false}
          edgesFocusable={false}
          elementsSelectable={false}
          panOnDrag={false}
          zoomOnScroll={false}
          zoomOnPinch={false}
          zoomOnDoubleClick={false}
          preventScrolling={false}
        />
      </Box>
    </Box>
  )
}
