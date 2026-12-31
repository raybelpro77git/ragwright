import Box from '@mui/material/Box'

import type { PassageLu } from '../api.ts'
import { COULEURS } from '../theme.ts'
import { ordinal } from './phrases.ts'
import type { Etape } from './schema.ts'

const LARGEUR = 620
const HAUT = 24
const BAS = 270
const GAUCHE = 60
const DROITE = 350
const ECART_NOMS = 21
const REPERES = [1, 2, 5, 10, 20, 50, 100, 200, 500, 1000]

/** Écarte les noms trop proches, sans changer leur ordre. */
export function ecarter(hauteurs: number[], ecart: number): number[] {
  const places: number[] = []
  for (const hauteur of hauteurs) places.push(Math.max(hauteur, (places.at(-1) ?? -Infinity) + ecart))
  return places
}

interface Props {
  passages: PassageLu[]
  etapes: Etape[]
  suivi: number
  suivre: (place: number) => void
}

/** Place de chaque passage à chaque classement. Plus une ligne est haute, mieux il est classé. */
export function CheminPassages({ passages, etapes, suivi, suivre }: Props) {
  const classements = etapes.filter((e) => passages.some((p) => p.rangs[e.nom]))
  const pire = Math.max(10, ...passages.flatMap((p) => Object.values(p.rangs)))
  // Échelle logarithmique : passer de 1er à 5e compte autant que de 10e à 50e
  const y = (rang: number) => HAUT + ((BAS - HAUT) * Math.log(rang)) / Math.log(pire)
  const x = (i: number) =>
    classements.length > 1 ? GAUCHE + (i * (DROITE - GAUCHE)) / (classements.length - 1) : DROITE
  const derniere = classements.at(-1)!
  const tries = [...passages].sort((a, b) => a.place - b.place)
  const noms = ecarter(tries.map((p) => y(p.rangs[derniere.nom] ?? pire)), ECART_NOMS)
  // Le passage suivi est dessiné en dernier, par-dessus les autres
  const dessines = [...tries].sort((a, b) => Number(a.place === suivi) - Number(b.place === suivi))
  const hauteur = Math.max(BAS, noms.at(-1)!) + 40
  return (
    <Box sx={{ overflowX: 'auto' }}>
      <Box sx={{ position: 'relative', minWidth: LARGEUR, maxWidth: LARGEUR }}>
        <svg
          viewBox={`0 0 ${LARGEUR} ${hauteur}`}
          width={LARGEUR}
          height={hauteur}
          role="img"
          aria-label={`Places du passage suivi : ${classements
            .map((e) => `${e.titre}, ${ordinal(passages.find((p) => p.place === suivi)?.rangs[e.nom] ?? 0)}`)
            .join(' ; ')}`}
          style={{ display: 'block', fontFamily: 'inherit' }}
        >
          {REPERES.filter((r) => r <= pire).map((r) => (
            <g key={r}>
              <path d={`M${GAUCHE - 20} ${y(r)}H${DROITE}`} stroke={COULEURS.trait} />
              <text x={GAUCHE - 26} y={y(r) + 5} fontSize={13} textAnchor="end" fill={COULEURS.texteDoux}>
                {ordinal(r)}
              </text>
            </g>
          ))}
          {dessines.map((p) => {
            const points = classements.flatMap((e, i) => (p.rangs[e.nom] ? [[x(i), y(p.rangs[e.nom])]] : []))
            const trace = points.map((point) => point.join(' ')).join(' L ')
            const fort = p.place === suivi
            return (
              <g key={p.place} fill="none" strokeLinejoin="round">
                {fort && <path d={`M ${trace}`} stroke={COULEURS.encre} strokeWidth={9} />}
                <path d={`M ${trace}`} stroke={fort ? COULEURS.jaune : COULEURS.gris} strokeWidth={fort ? 6 : 2} />
                {points.map(([px, py], i) => (
                  <circle key={i} cx={px} cy={py} r={fort ? 7 : 4} fill={fort ? COULEURS.jaune : COULEURS.gris} stroke={fort ? COULEURS.encre : 'none'} strokeWidth={2} />
                ))}
              </g>
            )
          })}
          {classements.map((e, i) => (
            <text key={e.nom} x={x(i)} y={hauteur - 8} fontSize={14} textAnchor="middle" fill={COULEURS.encre}>
              {e.titre}
            </text>
          ))}
        </svg>
        {tries.map((p, i) => (
          <Box
            key={p.place}
            component="button"
            type="button"
            aria-pressed={p.place === suivi}
            onClick={() => suivre(p.place)}
            title={p.titre}
            sx={{
              position: 'absolute',
              left: DROITE + 14,
              top: noms[i] - 11,
              width: LARGEUR - DROITE - 18,
              font: 'inherit',
              fontSize: 14,
              lineHeight: '20px',
              textAlign: 'left',
              color: COULEURS.encre,
              border: 0,
              px: 0.5,
              cursor: 'pointer',
              whiteSpace: 'nowrap',
              overflow: 'hidden',
              textOverflow: 'ellipsis',
              bgcolor: p.place === suivi ? COULEURS.jaune : '#fff',
              fontWeight: p.place === suivi ? 700 : 400,
              '&:hover': { textDecoration: 'underline' },
              '&:focus-visible': { outline: `2px solid ${COULEURS.encre}` },
            }}
          >
            {ordinal(p.place)} {p.titre}
          </Box>
        ))}
      </Box>
    </Box>
  )
}
