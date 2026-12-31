import { createTheme } from '@mui/material/styles'

/** Couleurs de la maquette. Le jaune montre toujours ce qui compte : la bonne réponse ou le choix. */
export const COULEURS = {
  encre: '#15202b',
  texteDoux: '#4a5663',
  fond: '#eef1f4',
  trait: '#d5dce3',
  gris: '#8b98a5',
  jaune: '#ffd84d',
  jaunePale: '#fff6cf',
  bleu: '#c3dafb',
  rouge: '#8f1d14',
  vert: '#145c43',
}

export const theme = createTheme({
  palette: {
    primary: { main: COULEURS.encre },
    secondary: { main: COULEURS.jaune },
    background: { default: COULEURS.fond, paper: '#ffffff' },
    text: { primary: COULEURS.encre, secondary: COULEURS.texteDoux },
    divider: COULEURS.trait,
  },
  shape: { borderRadius: 8 },
  typography: {
    fontFamily: '"IBM Plex Sans", system-ui, sans-serif',
    fontSize: 15,
    h1: { fontSize: 28, fontWeight: 700, lineHeight: 1.2 },
    h2: { fontSize: 19, fontWeight: 700, lineHeight: 1.3 },
    body1: { fontSize: 15 },
    body2: { fontSize: 15 },
    button: { textTransform: 'none', fontWeight: 600 },
  },
  components: {
    MuiButtonBase: {
      styleOverrides: { root: { fontFamily: 'inherit', fontSize: 15, lineHeight: 1.45 } },
    },
    MuiPaper: { defaultProps: { elevation: 0 } },
    MuiTableCell: {
      styleOverrides: {
        root: { fontSize: 15, padding: '12px', verticalAlign: 'top' },
        head: { color: COULEURS.texteDoux, fontWeight: 500, verticalAlign: 'bottom' },
      },
    },
  },
})
