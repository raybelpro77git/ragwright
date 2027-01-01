import Box from '@mui/material/Box'
import Button from '@mui/material/Button'
import ButtonBase from '@mui/material/ButtonBase'
import { useState } from 'react'

import { lirePagesPassage, type PassageMontre } from '../api.ts'
import { COULEURS } from '../theme.ts'
import { Pages } from './Pages.tsx'
import { TexteLu } from './TexteLu.tsx'

/** Un passage donné au LLM. Il est ouvert au début s'il est cité. */
function PassageDonne({ passage }: { passage: PassageMontre }) {
  const { numero, titre, document, cite, preuve, morceaux, pages } = passage
  const [ouvert, setOuvert] = useState(cite)
  const [pdf, setPdf] = useState(false)
  const notes = [cite && 'cité', preuve && 'contient la preuve'].filter(Boolean).join(', ')
  return (
    <Box
      sx={{
        mt: 1,
        borderRadius: 1,
        bgcolor: cite ? COULEURS.jaunePale : COULEURS.fond,
        outline: cite ? `2px solid ${COULEURS.encre}` : undefined,
      }}
    >
      <ButtonBase
        aria-expanded={ouvert}
        onClick={() => setOuvert(!ouvert)}
        sx={{ display: 'block', width: '100%', textAlign: 'left', p: 1.5, borderRadius: 1 }}
      >
        <b>
          {numero}. {titre}
        </b>
        <Box sx={{ color: COULEURS.texteDoux }}>
          {document}
          {notes && `, ${notes}`}
        </Box>
      </ButtonBase>
      {ouvert && (
        <Box sx={{ px: 1.5, pb: 1.5 }}>
          <TexteLu morceaux={morceaux} />
          {pages && (
            <Button variant="outlined" onClick={() => setPdf(!pdf)} aria-expanded={pdf} sx={{ my: 1.5, bgcolor: '#fff' }}>
              {pdf ? 'Cacher la page du PDF' : 'Voir la page du PDF'}
            </Button>
          )}
          {pdf && (
            <Pages cle={pages} lire={() => lirePagesPassage(pages)} document={document} surligne="le passage" />
          )}
        </Box>
      )}
    </Box>
  )
}

/** Les passages donnés au LLM, dans l'ordre où il les a lus. */
export function PassagesLus({ passages }: { passages: PassageMontre[] }) {
  return passages.map((p) => <PassageDonne key={p.numero} passage={p} />)
}

/** Texte d'une réponse, suivi des numéros de ses sources. */
export function TexteReponse({ texte, passages }: { texte: string; passages: PassageMontre[] }) {
  return (
    <>
      {texte}{' '}
      {passages
        .filter((p) => p.cite)
        .map((p) => (
          <Box
            key={p.numero}
            component="b"
            aria-label={`Source ${p.numero}`}
            sx={{ bgcolor: COULEURS.jaune, borderRadius: 0.5, px: 0.75, mr: 0.5 }}
          >
            {p.numero}
          </Box>
        ))}
    </>
  )
}
