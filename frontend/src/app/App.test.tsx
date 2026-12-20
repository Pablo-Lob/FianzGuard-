import { cleanup, render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it } from 'vitest';
import seed from '../../../shared/demo-data.json';
import type { DemoApi } from '../api/demo/DemoApi.ts';
import { createTestApi, TENANT } from '../test/demo.ts';
import { App } from './App.tsx';

const entry = seed.inspections[0]!;
const exit = seed.inspections[1]!;
let api: DemoApi;

beforeEach(() => {
  api = createTestApi();
  localStorage.clear();
});
afterEach(() => {
  cleanup();
  window.location.hash = '';
});

const open = (hash: string) => {
  window.location.hash = hash;
  render(<App api={api} />);
};

describe('interfaz', () => {
  it('al borrar la cuenta desde una zona privada vuelve a la portada', async () => {
    await api.login(TENANT);
    open('#/viviendas');
    await userEvent.click(await screen.findByText('Borrar mi cuenta'));
    await userEvent.type(screen.getByLabelText('Contraseña'), TENANT.password);
    await userEvent.click(screen.getByRole('button', { name: 'Borrar definitivamente' }));
    expect(await screen.findByRole('button', { name: 'Ver demo' })).toBeInTheDocument();
  });

  it('entra en la demo desde la portada', async () => {
    open('#/');
    const button = await screen.findByRole('button', { name: 'Ver demo' });
    await screen.findByRole('option', { name: 'Lucía (inquilina)' });
    await userEvent.click(button);
    expect(await screen.findByRole('link', { name: 'Piso compartido en Lavapiés' })).toBeInTheDocument();
  });

  it('simula la manipulación en la verificación pública', async () => {
    open(`#/verify/${entry.id}?r=${entry.seal!.root_hash}`);
    expect(await screen.findByRole('heading', { name: 'Íntegra' })).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Simular manipulación' }));
    expect(await screen.findByRole('heading', { name: 'Manipulada' })).toBeInTheDocument();
    expect(screen.getByText('Una foto ha sido alterada')).toBeInTheDocument();
  });

  it('marca un estado en el recorrido y muestra el aviso de datos personales', async () => {
    await api.login(TENANT);
    open(`#/inspecciones/${exit.id}`);
    const good = await screen.findByRole('radio', { name: 'Falta' });
    expect(screen.getByText(/No escribas datos personales/)).toBeInTheDocument();
    await userEvent.click(good);
    expect(await screen.findByText('Guardado')).toBeInTheDocument();
    await waitFor(() => expect(screen.getByRole('radio', { name: 'Falta' })).toBeChecked());
  });

  it('no deja avanzar con una nota sin guardar', async () => {
    await api.login(TENANT);
    open(`#/inspecciones/${exit.id}`);
    await userEvent.type(await screen.findByRole('textbox', { name: /Nota/ }), 'x');
    expect(screen.getByRole('button', { name: 'Siguiente' })).toBeDisabled();
    await userEvent.click(screen.getByRole('button', { name: 'Guardar nota' }));
    expect(await screen.findByText('Guardado')).toBeInTheDocument();
    await waitFor(() => expect(screen.getByRole('button', { name: 'Siguiente' })).toBeEnabled());
  });

  it('calcula la devolución orientativa', async () => {
    await api.login(TENANT);
    open(`#/inspecciones/${exit.id}/comparativa`);
    const [first] = await screen.findAllByRole('textbox', { name: /Coste estimado/ });
    await userEvent.type(first!, '100');
    expect(screen.getByText(/750,00/)).toBeInTheDocument();
    expect(screen.getByText(/no es asesoramiento legal\. El desgaste/)).toBeInTheDocument();
  });

  it('cambia a inglés', async () => {
    open('#/');
    await userEvent.click(await screen.findByRole('button', { name: 'EN' }));
    expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent('evidence, not memory');
    expect(document.documentElement.lang).toBe('en');
  });

  it('enlaza el aviso legal desde el pie', async () => {
    open('#/');
    await userEvent.click(await screen.findByRole('link', { name: 'Aviso legal y privacidad' }));
    expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent('política de privacidad');
  });

  it('pide sesión en las zonas privadas', async () => {
    open('#/viviendas');
    expect(await screen.findByRole('heading', { name: 'Entrar' })).toBeInTheDocument();
  });
});
