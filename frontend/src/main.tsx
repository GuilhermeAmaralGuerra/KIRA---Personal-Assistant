import './styles/base.css';
import './styles/island.css';
import './styles/components.css';
import './styles/menus.css';
import './styles/assistant.css';
import './styles/tasks.css';
import './styles/memory.css';
import './styles/agenda.css';
import './styles/kira.css';

import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';

import { App } from './App';

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
