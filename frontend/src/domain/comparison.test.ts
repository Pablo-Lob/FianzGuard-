import { describe, expect, it } from 'vitest';
import type { ComparisonItem } from '../api/types.ts';
import { parseEuros } from '../ui/format.ts';
import { compareStatus, estimateDeposit, isImputable } from './comparison.ts';

const item = (imputable: boolean) => ({ imputable }) as ComparisonItem;

describe('comparativa', () => {
  it('clasifica los cambios', () => {
    expect(compareStatus('BUENO', 'FALTA')).toBe('EMPEORA');
    expect(compareStatus('DANADO', 'BUENO')).toBe('MEJORA');
    expect(compareStatus('BUENO', 'BUENO')).toBe('IGUAL');
    expect(compareStatus(null, 'BUENO')).toBe('SIN_DATOS');
  });

  it('nunca imputa el desgaste normal', () => {
    expect(isImputable('BUENO', 'DESGASTE_NORMAL')).toBe(false);
    expect(isImputable('DESGASTE_NORMAL', 'DANADO')).toBe(true);
    expect(isImputable('DANADO', 'DANADO')).toBe(false);
  });

  it('solo suma lo imputable y no devuelve importes negativos', () => {
    const items = [item(true), item(false)];
    expect(estimateDeposit(items, [3000, 9999], 85000)).toEqual({
      deductedCents: 3000,
      returnedCents: 82000,
      excessCents: 0,
    });
    expect(estimateDeposit(items, [90000], 85000)).toEqual({
      deductedCents: 90000,
      returnedCents: 0,
      excessCents: 5000,
    });
  });

  it('lee importes en euros', () => {
    expect(parseEuros('850,5')).toBe(85050);
    expect(parseEuros('-1')).toBeNaN();
    expect(parseEuros('mil')).toBeNaN();
  });
});
