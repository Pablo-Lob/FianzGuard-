import { existsSync } from 'node:fs';
import { resolve } from 'node:path';
import { defineConfig } from '@playwright/test';

/**
 * Dos modos:
 * - Local (por defecto): arranca la API con SQLite en .data/, el front http (4175) y la demo (4174).
 * - Compose (E2E_BASE_URL): usa la pila de docker compose ya levantada; COMPOSE_ENV_FILES si no hay .env.
 */
const root = resolve(import.meta.dirname, '..');
const composeUrl = process.env.E2E_BASE_URL;
const webUrl = composeUrl ?? 'http://localhost:4175';

// La configuración se evalúa también en los workers: heredan la carpeta elegida por el proceso principal.
process.env.E2E_STORAGE_DIR ??= resolve(import.meta.dirname, '.data', String(Date.now()), 'uploads');
const dataDir = resolve(process.env.E2E_STORAGE_DIR, '..');

const venvPython = resolve(root, 'backend/.venv', process.platform === 'win32' ? 'Scripts/python.exe' : 'bin/python');
const python = process.env.E2E_PYTHON ?? (existsSync(venvPython) ? venvPython : 'python');

const front = (mode: 'http' | 'demo', port: number) => {
  const out = `../e2e/.build/${mode}`;
  const flag = mode === 'demo' ? ' --mode demo' : '';
  return {
    command: `npx vite build${flag} --outDir ${out} --emptyOutDir && npx vite preview --outDir ${out} --port ${port} --strictPort --bypass-lock`,
    cwd: resolve(root, 'frontend'),
    url: `http://localhost:${port}`,
    timeout: 120_000,
  };
};

const api = {
  command: `"${python}" -m uvicorn app.main:app --port 8000`,
  cwd: resolve(root, 'backend'),
  url: 'http://127.0.0.1:8000/api/health',
  env: {
    FG_ENV: 'test',
    FG_DATABASE_URL: `sqlite:///${resolve(dataDir, 'e2e.db').replaceAll('\\', '/')}`,
    FG_STORAGE_DIR: process.env.E2E_STORAGE_DIR,
    FG_PUBLIC_BASE_URL: webUrl,
  },
};

export default defineConfig({
  testDir: './tests',
  workers: 1,
  timeout: 120_000,
  expect: { timeout: 15_000 },
  forbidOnly: !!process.env.CI,
  reporter: process.env.CI ? [['list'], ['html', { open: 'never' }]] : 'list',
  use: {
    baseURL: webUrl,
    locale: 'es-ES',
    timezoneId: 'Europe/Madrid',
    viewport: { width: 360, height: 780 },
    deviceScaleFactor: 2,
    hasTouch: true,
    trace: 'retain-on-failure',
    screenshot: 'only-on-failure',
  },
  webServer: composeUrl ? [front('demo', 4174)] : [api, front('http', 4175), front('demo', 4174)],
});
