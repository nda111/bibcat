import { transitions } from '@bibcat/ui/motion'
import { MotionConfig } from 'motion/react'
import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import icon from '../../assets/icons/cat-32.svg' // (made by apps/assets/icons/make.py)
import { App } from './App'
import { NO_EXTENSIONS } from './compact'
import './app.css'
import './install' // (the browser may say at once that it can be)

document.querySelector<HTMLLinkElement>('link[rel=icon]')!.href = icon
// (a phone or a tablet, which may say it hovers: nothing's lit by a finger passing over it (see the hover variant in @bibcat/ui))
if (NO_EXTENSIONS) document.documentElement.dataset.touch = ''

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <MotionConfig reducedMotion="user" transition={transitions.base}>
      <App />
    </MotionConfig>
  </StrictMode>,
)

// (the published one works without a network once it has been here: see offline.js)
if (import.meta.env.PROD && 'serviceWorker' in navigator) window.addEventListener('load', () => void navigator.serviceWorker.register('./offline.js').catch(console.error))
