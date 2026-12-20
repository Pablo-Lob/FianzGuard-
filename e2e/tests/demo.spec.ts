import { expect, test } from '@playwright/test';
import { expectFits, shot, watchErrors } from './helpers.ts';

test('modo demo a 360 px: simular una manipulación', async ({ page }) => {
  const errors: string[] = [];
  watchErrors(page, errors);
  await page.goto('http://localhost:4174/');
  await page.getByRole('button', { name: 'Ver demo' }).click();
  await expect(page.getByRole('heading', { name: 'Mis viviendas' })).toBeVisible();
  await expectFits(page);
  await page.getByRole('link', { name: 'Piso compartido en Lavapiés' }).click();
  await page.getByRole('link', { name: 'Verificar' }).first().click();
  await expect(page.getByRole('heading', { name: 'Íntegra' })).toBeVisible();
  await expectFits(page);
  await page.getByRole('button', { name: 'Simular manipulación' }).click();
  await expect(page.getByRole('heading', { name: 'Manipulada' })).toBeVisible();
  await expect(page.getByText('PHOTO_HASH')).toBeVisible();
  await shot(page, '09-demo-manipulada');
  expect(errors).toEqual([]);
});
