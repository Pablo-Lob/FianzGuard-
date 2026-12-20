import type { Lang } from '../i18n/index.tsx';

const locale = (lang: Lang) => (lang === 'en' ? 'en-GB' : 'es-ES');

export const money = (cents: number, lang: Lang) =>
  new Intl.NumberFormat(locale(lang), { style: 'currency', currency: 'EUR' }).format(cents / 100);

export const dateTime = (iso: string, lang: Lang) =>
  new Intl.DateTimeFormat(locale(lang), { dateStyle: 'medium', timeStyle: 'short' }).format(new Date(iso));

/** Convierte "85,50" o "85.50" a céntimos; NaN si no es un importe. */
export function parseEuros(value: string): number {
  const clean = value.trim().replace(',', '.');
  return /^\d+(\.\d{1,2})?$/.test(clean) ? Math.round(Number(clean) * 100) : Number.NaN;
}
