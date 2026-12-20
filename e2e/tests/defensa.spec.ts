import { readFileSync } from 'node:fs';
import { expect, test, type Page } from '@playwright/test';
import { expectFits, watchErrors } from './helpers.ts';

/** Reproduce el guion de docs/defensa.md en modo demo: si falla, la presentación también fallaría. */
async function sign(page: Page, fullName: string) {
  await page.getByLabel('Nombre y apellidos').fill(fullName);
  await page.getByLabel('He revisado el recorrido').check();
  await page.getByRole('button', { name: 'Firmar', exact: true }).click();
}

test('guion de la defensa en modo demo a 360 px', async ({ page }) => {
  const errors: string[] = [];
  watchErrors(page, errors);
  const openFlat = async () => {
    await page.getByRole('link', { name: 'Mis viviendas' }).first().click();
    await page.getByRole('link', { name: 'Piso compartido en Lavapiés' }).click();
    await expect(page.getByRole('heading', { name: 'Piso compartido en Lavapiés' })).toBeVisible();
  };
  let pdf: Buffer;

  await test.step('preparación: PDF sellado de la entrada', async () => {
    await page.goto('http://localhost:4174/');
    await page.getByRole('button', { name: 'Ver demo' }).click();
    await page.getByRole('link', { name: 'Piso compartido en Lavapiés' }).click();
    await page.getByRole('link', { name: 'Informe' }).first().click();
    const link = page.getByRole('link', { name: 'Descargar PDF sellado' });
    const [download] = await Promise.all([page.waitForEvent('download'), link.click()]);
    expect(download.suggestedFilename()).toBe('entrada.pdf');
    pdf = readFileSync(await download.path());
  });

  await test.step('comparativa: tres elementos empeoran y el coste se descuenta', async () => {
    await openFlat();
    await page.getByRole('link', { name: 'Comparar entrada y salida' }).click();
    await expect(page.getByLabel(/^Coste estimado/)).toHaveCount(3);
    await page.getByLabel(/^Coste estimado.*[Ee]ncimera/).fill('120');
    await expect(page.locator('.calc dd').nth(1)).toContainText('120,00');
    await expectFits(page);
  });

  await test.step('firma por turnos y sellado', async () => {
    await openFlat();
    await page.getByRole('link', { name: 'Revisar y firmar' }).last().click();
    await sign(page, 'Lucía Ejemplo');
    await expect(page.getByText('Ahora firma: Casero o casera.')).toBeVisible();
    await page.getByLabel('Ver como').selectOption({ label: 'Andrés (casero)' });
    await sign(page, 'Andrés Ejemplo');
    await page.getByRole('button', { name: 'Cerrar y sellar' }).click();
    await expect(page.getByRole('heading', { name: /^Sellada el/ })).toBeVisible();
    await expectFits(page);
  });

  await test.step('verificar, manipular y restaurar', async () => {
    await page.getByRole('main').getByRole('link', { name: 'Verificar' }).click();
    await expect(page.getByRole('heading', { name: 'Íntegra' })).toBeVisible();
    await expect(page.getByText('La raíz del enlace coincide.')).toBeVisible();
    await page.getByRole('button', { name: 'Simular manipulación' }).click();
    await expect(page.getByRole('heading', { name: 'Manipulada' })).toBeVisible();
    await expect(page.getByText('PHOTO_HASH')).toBeVisible();
    await expectFits(page);
    await page.getByRole('button', { name: 'Restaurar la demo' }).click();
    await expect(page.getByRole('heading', { name: 'Sin sellar' })).toBeVisible();
  });

  await test.step('comprobar el PDF original y la copia alterada', async () => {
    await openFlat();
    await page.getByRole('link', { name: 'Verificar' }).first().click();
    await expect(page.getByRole('heading', { name: 'Íntegra' })).toBeVisible();
    const upload = (name: string, buffer: Buffer) =>
      page.getByLabel('Comprobar un PDF').setInputFiles({ name, mimeType: 'application/pdf', buffer });
    await upload('entrada.pdf', pdf);
    await expect(page.getByText('Documento auténtico')).toBeVisible();
    await upload('entrada-alterada.pdf', Buffer.concat([pdf, Buffer.from('x\r\n')]));
    await expect(page.getByText('Sin confirmar')).toBeVisible();
  });

  expect(errors).toEqual([]);
});
