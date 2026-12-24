import { cleanup, render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import seed from '../../../shared/demo-data.json';
import type { DemoApi } from '../api/demo/DemoApi.ts';
import { createTestApi, TENANT } from '../test/demo.ts';
import { welcome } from '../pages/Landing.tsx';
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
    const go = vi.spyOn(welcome, 'go').mockImplementation(() => {});
    await api.login(TENANT);
    open('#/viviendas');
    await userEvent.click(await screen.findByText('Borrar mi cuenta'));
    await userEvent.type(screen.getByLabelText('Contraseña'), TENANT.password);
    await userEvent.click(screen.getByRole('button', { name: 'Borrar definitivamente' }));
    await waitFor(() => expect(go).toHaveBeenCalledWith(expect.stringContaining('/bienvenida/index.html?demo=1')));
  });

  it('la portada de la demo lleva a la landing nueva en modo demo', async () => {
    const go = vi.spyOn(welcome, 'go').mockImplementation(() => {});
    open('#/');
    await waitFor(() => expect(go).toHaveBeenCalledWith(expect.stringContaining('/bienvenida/index.html?demo=1')));
  });

  it('entra en la demo con la cuenta de ejemplo desde la landing', async () => {
    open('#/demo');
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

  it('enseña la huella y la hora de cada foto en el recorrido', async () => {
    await api.login(TENANT);
    const detail = await api.getInspection(entry.id);
    const steps = detail.rooms.flatMap((r) => r.elements.map((element) => ({ room: r, element })));
    const step = steps.find((s) => s.element.photos.length > 0)!;
    const photo = step.element.photos[0]!;
    open(`#/inspecciones/${entry.id}`);
    await userEvent.click(await screen.findByRole('button', { name: new RegExp(`^${step.room.name}`) }));
    while (!screen.queryByRole('heading', { name: new RegExp(`^${step.element.name}`) })) {
      await userEvent.click(screen.getByRole('button', { name: 'Siguiente' }));
    }
    const proof = screen.getAllByText(/Huella SHA-256/)[0]!;
    expect(proof.querySelector('code')).toHaveAttribute('title', photo.sha256_original);
    expect(proof).toHaveTextContent(/\d{2}:\d{2}/);
  });

  it('liga un comentario a un elemento al revisar', async () => {
    await api.login(TENANT);
    const room = (await api.getInspection(exit.id)).rooms[0]!;
    const element = room.elements[0]!;
    open(`#/inspecciones/${exit.id}/firma`);
    await userEvent.selectOptions(await screen.findByLabelText('Comentario sobre'), element.id);
    await userEvent.type(screen.getByLabelText('Comentario'), 'No estoy conforme');
    await userEvent.click(screen.getByRole('button', { name: 'Añadir comentario' }));
    const item = (await screen.findByText('No estoy conforme', { selector: '.note' })).closest('li');
    expect(item).toHaveTextContent(`${element.name} · ${room.name}`);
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
    open('#/verify');
    await userEvent.click(await screen.findByRole('button', { name: 'EN' }));
    expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent('Public verification');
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
