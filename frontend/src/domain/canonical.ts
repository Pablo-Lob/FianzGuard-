export type JsonValue = null | boolean | number | string | JsonValue[] | { [key: string]: JsonValue };

export class CanonicalError extends Error {
  constructor(message: string) {
    super(message);
    this.name = 'CanonicalError';
  }
}

export const FORMAT_VERSION = 1;
const KEY_RE = /^[a-z][a-z0-9_]*$/;

function hex4(cp: number): string {
  return cp.toString(16).toUpperCase().padStart(4, '0');
}

/** NFC y rechazo de controles (salvo \n), DEL y surrogates sueltos. Igual que normalize_text() del back. */
export function normalizeText(value: string): string {
  for (const ch of value) {
    const cp = ch.codePointAt(0) as number;
    if (cp >= 0xd800 && cp <= 0xdfff) throw new CanonicalError('surrogate suelto');
    if ((cp < 0x20 && ch !== '\n') || cp === 0x7f) {
      throw new CanonicalError(`carácter de control U+${hex4(cp)}`);
    }
  }
  return value.normalize('NFC');
}

function serialize(value: unknown): string {
  if (value === null || typeof value === 'boolean') return JSON.stringify(value);
  if (typeof value === 'number') {
    if (!Number.isSafeInteger(value)) {
      throw new CanonicalError('solo se admiten enteros seguros (sin floats)');
    }
    return JSON.stringify(value);
  }
  if (typeof value === 'string') {
    if (normalizeText(value) !== value) throw new CanonicalError('cadena no normalizada en NFC');
    return JSON.stringify(value);
  }
  if (Array.isArray(value)) return `[${Array.from(value, serialize).join(',')}]`;
  if (typeof value === 'object') {
    const proto: unknown = Object.getPrototypeOf(value);
    if (proto !== Object.prototype && proto !== null) {
      throw new CanonicalError('solo se admiten objetos planos');
    }
    const record = value as Record<string, unknown>;
    const parts: string[] = [];
    for (const key of Object.keys(record).sort()) {
      if (!KEY_RE.test(key)) throw new CanonicalError(`clave no permitida: ${JSON.stringify(key)}`);
      const item = record[key];
      if (item === undefined) throw new CanonicalError(`valor undefined en la clave ${key}`);
      parts.push(`${JSON.stringify(key)}:${serialize(item)}`);
    }
    return `{${parts.join(',')}}`;
  }
  throw new CanonicalError(`tipo no permitido: ${typeof value}`);
}

/** Serialización canónica v1 (docs/architecture/hashing.md §1). */
export function canonicalize(value: unknown): string {
  return serialize(value);
}

const encoder = new TextEncoder();

export function utf8(text: string): Uint8Array<ArrayBuffer> {
  return encoder.encode(text);
}

export function canonicalBytes(value: unknown): Uint8Array<ArrayBuffer> {
  return utf8(canonicalize(value));
}
