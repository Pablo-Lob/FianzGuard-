import { describe, expect, it } from 'vitest';
import { CanonicalError, canonicalize, normalizeText, utf8 } from './canonical.ts';
import { sha256Hex } from './hash.ts';
import { vectors } from './testdata.ts';

describe('canonicalize: vectores compartidos', () => {
  it.each(vectors.canonical)('$name', async (v) => {
    const c = canonicalize(v.input);
    expect(c).toBe(v.canonical);
    expect(await sha256Hex(utf8(c))).toBe(v.sha256);
  });

  it.each(vectors.invalid)('rechaza $name', (v) => {
    const parsed: unknown = JSON.parse(v.input_json);
    expect(() => canonicalize(parsed)).toThrow(CanonicalError);
  });
});

describe('normalizeText', () => {
  it.each(vectors.normalize)('$name', (v) => {
    expect(normalizeText(v.input)).toBe(v.output);
  });

  it.each([
    ['tabulador', 'a\tb'],
    ['retorno de carro', 'a\rb'],
    ['nulo', 'a\u0000b'],
    ['DEL', 'a\u007fb'],
    ['surrogate alto suelto', 'a\ud800b'],
    ['surrogate bajo suelto', 'a\udc00b'],
  ])('rechaza %s', (_name, input) => {
    expect(() => normalizeText(input)).toThrow(CanonicalError);
  });

  it('admite pares de surrogates válidos (emoji)', () => {
    expect(normalizeText('ok 👍')).toBe('ok 👍');
  });
});

describe('canonicalize: casos propios', () => {
  it.each([
    ['NaN', { a: Number.NaN }],
    ['Infinity', { a: Number.POSITIVE_INFINITY }],
    ['undefined', { a: undefined }],
    ['Date', { a: new Date(0) }],
    ['clave con guion', { 'a-b': 1 }],
    ['clave vacía', { '': 1 }],
    ['bigint', { a: 1n }],
  ])('rechaza %s', (_name, input) => {
    expect(() => canonicalize(input)).toThrow(CanonicalError);
  });

  it('conserva U+2028 y U+2029 literales', () => {
    expect(canonicalize({ a: '\u2028\u2029' })).toBe('{"a":"\u2028\u2029"}');
  });
});
