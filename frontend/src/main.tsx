import Session from './Session'
import { createRoot } from 'react-dom/client'
import App from './App'
import './index.css'

createRoot(document.getElementById('root')!).render(
  <Session>
    <App />
  </Session>,
)
