import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import App from './App.tsx'
import { Popup } from './Popup.tsx'
import './index.css'

// The small reminder window opens the same page with ?popup at the end.
const Page = location.search === '?popup' ? Popup : App

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <Page />
  </StrictMode>,
)
