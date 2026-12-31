import Box from '@mui/material/Box'
import { useEffect, useRef } from 'react'

import type { Morceau } from '../api.ts'
import { COULEURS } from '../theme.ts'
import { rangerLignes } from './lignes.ts'

const FONDS = { reponse: COULEURS.jaune, contexte: COULEURS.bleu, texte: undefined }

function Morceaux({ morceaux, titre = false }: { morceaux: Morceau[]; titre?: boolean }) {
  return morceaux.map(({ texte, sorte }, i) => {
    const propre = titre && i === 0 ? texte.replace(/^\s*#+\s*/, '') : texte
    return sorte === 'texte' ? (
      <span key={i}>{propre}</span>
    ) : (
      <Box key={i} component="mark" data-sorte={sorte} sx={{ bgcolor: FONDS[sorte], color: 'inherit' }}>
        {propre}
      </Box>
    )
  })
}

/** Texte exact d'un passage. Jaune : la réponse. Bleu : ce qu'il faut pour la comprendre. */
export function TexteLu({ morceaux }: { morceaux: Morceau[] }) {
  const cadre = useRef<HTMLDivElement>(null)
  // Dans un long passage, la réponse peut être plus bas : on y va tout de suite. Seul le
  // cadre défile, pas la page
  useEffect(() => {
    const boite = cadre.current
    const reponse = boite?.querySelector('mark[data-sorte="reponse"]')
    if (!boite || !reponse) return
    const ecart = reponse.getBoundingClientRect().top - boite.getBoundingClientRect().top
    if (ecart > boite.clientHeight - 60) boite.scrollTop = ecart - boite.clientHeight / 3
  }, [])
  return (
    <Box
      ref={cadre}
      tabIndex={0}
      role="region"
      aria-label="Texte du passage"
      sx={{ bgcolor: '#fff', p: 1.5, borderRadius: 1, maxHeight: 420, overflow: 'auto', wordBreak: 'break-word' }}
    >
      {rangerLignes(morceaux).map((ligne, i) =>
        ligne.sorte === 'tableau' ? (
          <Box
            key={i}
            component="table"
            sx={{
              my: 1,
              borderCollapse: 'collapse',
              fontSize: 14,
              wordBreak: 'normal',
              '& td': { border: `1px solid ${COULEURS.trait}`, p: 0.75, verticalAlign: 'top' },
            }}
          >
            <tbody>
              {ligne.rangees.map((rangee, r) => (
                <tr key={r}>
                  {rangee.map((cellule, c) => (
                    <td key={c}>
                      <Morceaux morceaux={cellule} />
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </Box>
        ) : (
          <Box key={i} sx={{ fontWeight: ligne.sorte === 'titre' ? 700 : 400, mt: ligne.sorte === 'titre' ? 1 : 0.25 }}>
            <Morceaux morceaux={ligne.morceaux} titre={ligne.sorte === 'titre'} />
          </Box>
        ),
      )}
    </Box>
  )
}
