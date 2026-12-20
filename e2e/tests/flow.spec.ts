import { readFileSync } from 'node:fs';
import { expect, test, type Page } from '@playwright/test';
import { COMPOSE, demoPhoto, psql, shot, tamperStoredPhoto, watchErrors } from './helpers.ts';

const PASSWORD = 'Contrasena-E2E-2026';

async function register(page: Page, name: string, email: string) {
  await page.getByRole('button', { name: 'Crear cuenta' }).click();
  await page.getByLabel('Nombre visible').fill(name);
  await page.getByLabel('Correo').fill(email);
  await page.getByLabel('Contraseña').fill(PASSWORD);
  await page.locator('form').getByRole('button', { name: 'Crear cuenta' }).click();
}

async function setStatus(page: Page, status: 'BUENO' | 'DESGASTE_NORMAL' | 'DANADO') {
  await page.locator(`label.choice-${status}`).click();
  await expect(page.locator('p.saved')).toHaveText('Guardado');
  await expect(page.locator(`label.choice-${status} input`)).toBeChecked();
}

async function addPhoto(page: Page, file: string) {
  await page.locator('.step input[type=file]').setInputFiles(demoPhoto(file));
  await expect(page.locator('.step .photos img')).toHaveCount(1);
  await expect(page.locator('.step .photo-proof code')).toHaveAttribute('title', /^[0-9a-f]{64}$/);
}

async function sign(page: Page, fullName: string) {
  await page.getByLabel('Nombre y apellidos').fill(fullName);
  await page.getByLabel('He revisado el recorrido').check();
  await page.getByRole('button', { name: 'Firmar', exact: true }).click();
}

test('de la vivienda nueva a la manipulación detectada', async ({ browser }) => {
  const errors: string[] = [];
  const run = `${Date.now()}`;
  const tenant = await (await browser.newContext()).newPage();
  const landlord = await (await browser.newContext()).newPage();
  watchErrors(tenant, errors);
  watchErrors(landlord, errors);
  let inspectionId = '';

  await test.step('portada y registro', async () => {
    await tenant.goto('/');
    await expect(tenant.getByRole('heading', { level: 1 })).toBeVisible();
    await shot(tenant, '01-portada');
    await tenant.getByRole('main').getByRole('link', { name: 'Crear cuenta' }).click();
    await register(tenant, 'Inés', `ines-${run}@example.test`);
    await expect(tenant.getByRole('heading', { name: 'Mis viviendas' })).toBeVisible();
  });

  await test.step('vivienda e invitación', async () => {
    await tenant.getByLabel('Nombre corto').fill('Piso de prueba');
    await tenant.getByLabel('Dirección').fill('Calle Inventada 0, Madrid');
    await tenant.getByLabel('Inicio del contrato').fill('2026-09-01');
    await tenant.getByLabel('Fianza (€)').fill('850');
    await tenant.getByRole('button', { name: 'Crear vivienda' }).click();
    await tenant.getByRole('button', { name: 'Invitar a la otra parte' }).click();
    const invitation = await tenant.locator('.invite code').innerText();

    await landlord.goto(invitation);
    await expect(landlord.getByText('Entra o crea una cuenta')).toBeVisible();
    await landlord.getByRole('main').getByRole('link', { name: 'Entrar' }).click();
    await register(landlord, 'Mario', `mario-${run}@example.test`);
    await landlord.getByRole('button', { name: 'Aceptar invitación' }).click();
    await expect(landlord.getByRole('heading', { name: 'Piso de prueba' })).toBeVisible();
  });

  await test.step('recorrido de entrada con dos fotos', async () => {
    await tenant.reload();
    await tenant.getByRole('button', { name: 'Empezar la entrada' }).click();
    await expect(tenant.getByRole('heading', { name: 'Recorrido de entrada' })).toBeVisible();
    inspectionId = /inspecciones\/([^/]+)/.exec(tenant.url())![1]!;
    await setStatus(tenant, 'BUENO');
    await addPhoto(tenant, 'entrada-dormitorio-paredes.png');
    await tenant.getByRole('button', { name: 'Siguiente' }).click();
    await setStatus(tenant, 'DESGASTE_NORMAL');
    await addPhoto(tenant, 'entrada-salon-suelo.png');
    await tenant.getByLabel('Nota (opcional)').fill('Marcas leves de uso junto a la puerta.');
    await tenant.getByRole('button', { name: 'Guardar nota' }).click();
    await expect(tenant.getByRole('button', { name: 'Guardar nota' })).toHaveCount(0);
    await expect(tenant.locator('p.saved')).toHaveText('Guardado');
    await shot(tenant, '02-recorrido');
  });

  await test.step('firma con la pantalla desactualizada y firma de ambas partes', async () => {
    await tenant.goto(`/#/inspecciones/${inspectionId}/firma`);
    await expect(tenant.getByLabel('Nombre y apellidos')).toBeVisible();

    await landlord.goto(`/#/inspecciones/${inspectionId}`);
    await setStatus(landlord, 'BUENO'); // cambia el contenido que la inquilina tiene delante
    await sign(tenant, 'Inés Ejemplo Prueba');
    await expect(tenant.getByRole('alert')).toBeVisible();
    await expect(tenant.getByText('Ahora firma')).toHaveCount(0);

    await tenant.reload(); // captura limpia, sin el aviso de conflicto
    await tenant.getByLabel('Nombre y apellidos').fill('Inés Ejemplo Prueba');
    await shot(tenant, '03-firma');
    await sign(tenant, 'Inés Ejemplo Prueba');
    await expect(tenant.getByText('Ahora firma: Casero o casera.')).toBeVisible();

    await landlord.goto(`/#/inspecciones/${inspectionId}/firma`);
    await landlord.getByLabel('Comentario sobre').selectOption({ index: 1 });
    await landlord.getByLabel('Comentario', { exact: true }).fill('No estoy conforme con este elemento.');
    await landlord.getByRole('button', { name: 'Añadir comentario' }).click();
    await expect(landlord.locator('li', { hasText: 'No estoy conforme' })).toContainText(' · ');
    await sign(landlord, 'Mario Ejemplo Prueba');
    await landlord.getByRole('button', { name: 'Cerrar y sellar' }).click();
    await expect(landlord.getByRole('heading', { name: /^Sellada el/ })).toBeVisible();
    await shot(landlord, '04-sellada');
  });

  await test.step('informe, descarga del PDF y verificación', async () => {
    await tenant.goto(`/#/informe/${inspectionId}`);
    const link = tenant.getByRole('link', { name: 'Descargar PDF sellado' });
    await expect(link).toBeVisible();
    await shot(tenant, '05-informe');
    const [download] = await Promise.all([tenant.waitForEvent('download'), link.click()]);
    const pdf = readFileSync(await download.path());
    expect(pdf.subarray(0, 5).toString()).toBe('%PDF-');

    await tenant.goto(`/#/verify/${inspectionId}`);
    await expect(tenant.getByRole('heading', { name: 'Íntegra' })).toBeVisible();
    const upload = (buffer: Buffer) =>
      tenant.getByLabel('Comprobar un PDF').setInputFiles({ name: 'informe.pdf', mimeType: 'application/pdf', buffer });
    await upload(pdf);
    await expect(tenant.getByText('Documento auténtico')).toBeVisible();
    await shot(tenant, '06-verificacion');
    await upload(Buffer.concat([pdf, Buffer.from('\n% cambiado')]));
    await expect(tenant.getByText('Sin confirmar')).toBeVisible();
  });

  await test.step('salida y comparativa', async () => {
    await tenant.goto('/#/viviendas');
    await tenant.getByRole('link', { name: 'Piso de prueba' }).click();
    await tenant.getByRole('button', { name: 'Empezar la salida' }).click();
    await expect(tenant.getByRole('heading', { name: 'Recorrido de salida' })).toBeVisible();
    await setStatus(tenant, 'DANADO');
    await addPhoto(tenant, 'salida-dormitorio-paredes.png');
    const exitId = /inspecciones\/([^/]+)/.exec(tenant.url())![1]!;
    await tenant.goto(`/#/inspecciones/${exitId}/comparativa`);
    await tenant.getByLabel(/^Coste estimado/).fill('120');
    await shot(tenant, '07-comparativa');
  });

  if (COMPOSE) {
    await test.step('PostgreSQL no deja tocar lo sellado', async () => {
      const where = `inspection_id = '${inspectionId}'`;
      const forbidden: [string, RegExp][] = [
        [`UPDATE audit_events SET type = type WHERE ${where}`, /registro inmutable/],
        [`DELETE FROM audit_events WHERE ${where}`, /append-only/],
        [`UPDATE inspections SET version = version WHERE id = '${inspectionId}'`, /registro inmutable/],
        [`DELETE FROM inspections WHERE id = '${inspectionId}'`, /registro inmutable/],
        [`UPDATE seals SET pdf_sha256 = repeat('0', 64) WHERE ${where}`, /registro inmutable/],
        [`DELETE FROM seals WHERE ${where}`, /registro inmutable/],
      ];
      for (const [sql, message] of forbidden) expect(() => psql(sql), sql).toThrow(message);
    });
  }

  await test.step('la baja de cuenta borra su borrador y lo sellado sigue íntegro', async () => {
    await tenant.goto('/#/viviendas');
    await tenant.getByText('Borrar mi cuenta').click();
    await tenant.getByLabel('Contraseña').fill(PASSWORD);
    await tenant.getByRole('button', { name: 'Borrar definitivamente' }).click();
    await expect(tenant.getByRole('main').getByRole('link', { name: 'Crear cuenta' })).toBeVisible();
    if (COMPOSE) {
      expect(psql(`SELECT count(*) FROM inspections WHERE kind = 'SALIDA' AND created_by IN (SELECT id FROM users WHERE anonymized_at IS NOT NULL)`).trim()).toBe('0');
    }
    await landlord.goto(`/#/verify/${inspectionId}`);
    await expect(landlord.getByRole('heading', { name: 'Íntegra' })).toBeVisible();
  });

  await test.step('cambiar un byte de una foto en disco se detecta', async () => {
    const response = await landlord.request.get(`/api/public/verify/${inspectionId}`);
    const { photos } = (await response.json()) as { photos: { id: string; sha256_stored: string }[] };
    expect(photos).toHaveLength(2);
    tamperStoredPhoto(photos[0]!);
    await landlord.reload();
    await expect(landlord.getByRole('heading', { name: 'Manipulada' })).toBeVisible();
    await expect(landlord.getByText('PHOTO_HASH')).toBeVisible();
    await shot(landlord, '08-manipulada');
  });

  expect(errors).toEqual([]);
});
