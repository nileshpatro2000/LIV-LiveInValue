import { createTheme } from '@mui/material/styles'

export const livTheme = createTheme({
  palette: {
    mode: 'light',
    primary: { main: '#244c3c', dark: '#17382c', contrastText: '#ffffff' },
    secondary: { main: '#d78d69' },
    background: { default: '#f6f7f2', paper: '#ffffff' },
    text: { primary: '#24352d', secondary: '#77837b' },
    error: { main: '#b44b42' },
  },
  shape: { borderRadius: 14 },
  typography: {
    fontFamily: '"Aptos", "Segoe UI", "Helvetica Neue", sans-serif',
    button: { textTransform: 'none', fontWeight: 650 },
  },
  components: {
    MuiButton: {
      styleOverrides: {
        root: { borderRadius: 12, minHeight: 50, boxShadow: 'none' },
        contained: { '&:hover': { boxShadow: 'none' } },
      },
    },
    MuiTextField: {
      defaultProps: { variant: 'outlined', size: 'medium' },
    },
    MuiOutlinedInput: {
      styleOverrides: {
        root: {
          borderRadius: 12,
          backgroundColor: '#ffffff',
          '& fieldset': { borderColor: '#e1e7e1' },
          '&:hover fieldset': { borderColor: '#9eafa2' },
        },
      },
    },
  },
})
