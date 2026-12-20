import { execFileSync } from 'node:child_process';
import { createHash } from 'node:crypto';
import { readdirSync, readFileSync, writeFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { expect, type Page } from '@playwright/test';

export const COMPOSE = Boolean(process.env.E2E_BASE_URL);
export const ROOT = resolve(import.meta.dirname, '../..');
const SHOTS = resolve(ROOT, 'docs/manual/capturas');

export const demoPhoto = (name: string) => resolve(ROOT, 'shared/demo-photos', name);

/** Ninguna pantalla puede desbordar los 360 px. */
export async function expectFits(page: Page) {
  const width = await page.evaluate(() => document.documentElement.scrollWidth);
  expect(width, `desbordamiento horizontal en ${page.url()}`).toBeLessThanOrEqual(360);
}

/** Captura para el manual, con las imágenes ya cargadas. */
export async function shot(page: Page, name: string) {
  await page.waitForFunction(() => [...document.images].every((image) => image.complete && image.naturalWidth > 0));
  await expectFits(page);
  await page.screenshot({ path: resolve(SHOTS, `${name}.png`), fullPage: true, animations: 'disabled' });
}

/** Errores de la consola (CSP incluida) y respuestas 5xx; los de red por 4xx esperadas se ignoran. */
export function watchErrors(page: Page, errors: string[]) {
  page.on('response', (response) => {
    if (response.status() >= 500) errors.push(`${response.status()} en ${response.url()}`);
  });
  page.on('pageerror', (error) => errors.push(error.message));
  page.on('console', (message) => {
    if (message.type() === 'error' && !message.text().startsWith('Failed to load resource')) errors.push(message.text());
  });
}

export function compose(...args: string[]): string {
  return execFileSync('docker', ['compose', ...args], { cwd: ROOT, encoding: 'utf8', stdio: 'pipe' });
}

export function psql(sql: string): string {
  return compose('exec', '-T', 'db', 'psql', '-U', 'fianzaguard', '-d', 'fianzaguard', '-v', 'ON_ERROR_STOP=1', '-tAc', sql);
}

const TAMPER_PY = `
import hashlib, pathlib, sys
for path in pathlib.Path('/data/uploads/photos').iterdir():
    data = bytearray(path.read_bytes())
    if hashlib.sha256(data).hexdigest() == sys.argv[1]:
        data[-1] ^= 1
        path.write_bytes(data)
        break
else:
    sys.exit('no hay ninguna foto con ese hash')
`;

/** Cambia el último byte de la copia guardada de la foto con ese SHA-256. */
export function tamperStoredPhoto(sha256: string) {
  if (COMPOSE) {
    compose('exec', '-T', 'api', 'python', '-c', TAMPER_PY, sha256);
    return;
  }
  const folder = resolve(process.env.E2E_STORAGE_DIR as string, 'photos');
  for (const file of readdirSync(folder)) {
    const path = resolve(folder, file);
    const data = readFileSync(path);
    if (createHash('sha256').update(data).digest('hex') === sha256) {
      data[data.length - 1]! ^= 1;
      writeFileSync(path, data);
      return;
    }
  }
  throw new Error('no hay ninguna foto con ese hash');
}
