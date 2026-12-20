import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import { createApi } from './api/create.ts';
import { App } from './app/App.tsx';
import './styles.css';

const container = document.getElementById('root');
if (!container) throw new Error('Falta el elemento #root en index.html');
const root = createRoot(container);

createApi().then(
  (api) =>
    root.render(
      <StrictMode>
        <App api={api} />
      </StrictMode>,
    ),
  (error: unknown) => {
    console.error(error);
    root.render(<p role="alert">No se pudo arrancar FianzaGuard. Ábrelo en localhost o por HTTPS.</p>);
  },
);
