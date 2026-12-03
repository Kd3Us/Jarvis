import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
// Fonts are bundled from node_modules: nothing is loaded from the Internet at run time
// 1. Body text: DM Sans
import '@fontsource/dm-sans/400.css'
import '@fontsource/dm-sans/500.css'
import '@fontsource/dm-sans/600.css'
import '@fontsource/dm-sans/700.css'
// 2. Large titles: Newsreader, upright and italic (« Jarvis vous l'explique. »)
import '@fontsource/newsreader/500.css'
import '@fontsource/newsreader/500-italic.css'
// 3. Small labels (ÉTAPE 01, sources): IBM Plex Mono
import '@fontsource/ibm-plex-mono/500.css'
import '@fontsource/ibm-plex-mono/600.css'
import './styles/tokens.css'
import './styles/base.css'
import './styles/layout.css'
import './styles/components.css'
import App from './App.tsx'
import { LanguageProvider } from './i18n/LanguageProvider'

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <LanguageProvider>
      <App />
    </LanguageProvider>
  </StrictMode>,
)
