import { createTheme } from '@mui/material/styles';

export const theme = createTheme({
  cssVariables: { colorSchemeSelector: 'data' },
  colorSchemes: {
    light: {
      palette: {
        primary: { main: '#0b5563' },
        background: { default: '#f3f6f7', paper: '#ffffff' },
      },
    },
    dark: {
      palette: {
        primary: { main: '#6cc5d3' },
        background: { default: '#0e1619', paper: '#152024' },
      },
    },
  },
  shape: { borderRadius: 10 },
  typography: {
    fontFamily: '"Inter Variable", system-ui, sans-serif',
    h1: { fontSize: '1.125rem', fontWeight: 700, letterSpacing: '-0.01em' },
    h2: { fontSize: '1.375rem', fontWeight: 650, letterSpacing: '-0.015em' },
    button: { textTransform: 'none', fontWeight: 600 },
  },
});
