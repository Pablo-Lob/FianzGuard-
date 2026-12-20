import { describe, expect, it } from 'vitest';
import { en } from './en.ts';
import { es } from './es.ts';
import { fill } from './index.tsx';

describe('concordancia de los recuentos', () => {
  it('usa el singular solo con 1', () => {
    expect(fill(es.compare.summary, { worsened: 1, imputable: 1, wear: 0 })).toBe('1 empeora · 1 imputable · 0 por desgaste');
    expect(fill(es.compare.summary, { worsened: 3, imputable: 0, wear: 1 })).toBe('3 empeoran · 0 imputables · 1 por desgaste');
    expect(fill(es.sign.pending, { n: 1 })).toBe('Queda 1 elemento sin revisar.');
    expect(fill(es.sign.pending, { n: 2 })).toBe('Quedan 2 elementos sin revisar.');
    expect(fill(es.verify.counts, { events: 9, photos: 1 })).toBe('9 eventos · 1 foto');
    expect(fill(en.sign.pending, { n: 1 })).toBe('1 item still to review.');
    expect(fill(en.verify.counts, { events: 1, photos: 2 })).toBe('1 event · 2 photos');
  });

  it('deja sin tocar un marcador sin valor', () => {
    expect(fill('{n|uno|varios} {n}', {})).toBe('{n|uno|varios} {n}');
  });
});
