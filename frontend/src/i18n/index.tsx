import { createContext, useContext, useEffect, useMemo, useState, type ReactNode } from 'react';
import { ApiError } from '../api/Api.ts';
import { en } from './en.ts';
import { es, type Dictionary } from './es.ts';

export type Lang = 'es' | 'en';

interface I18n {
  lang: Lang;
  setLang: (lang: Lang) => void;
  t: Dictionary;
}

const Context = createContext<I18n>({ lang: 'es', setLang: () => undefined, t: es });

export function I18nProvider({ children }: { children: ReactNode }) {
  const [lang, setLang] = useState<Lang>(() => (localStorage.getItem('fg-lang') === 'en' ? 'en' : 'es'));
  useEffect(() => {
    document.documentElement.lang = lang;
    localStorage.setItem('fg-lang', lang);
  }, [lang]);
  const value = useMemo(() => ({ lang, setLang, t: lang === 'en' ? en : es }), [lang]);
  return <Context.Provider value={value}>{children}</Context.Provider>;
}

export const useI18n = () => useContext(Context);

/** `{n}` escribe el valor; `{n|uno|varios}` elige la forma según sea 1 o no. */
export function fill(template: string, values: Record<string, string | number>): string {
  return template.replace(/\{(\w+)(?:\|([^|}]*)\|([^|}]*))?\}/g, (all, key: string, one?: string, many?: string) => {
    const value = values[key];
    if (value === undefined) return all;
    return String(one === undefined || many === undefined ? value : value === 1 ? one : many);
  });
}

export function errorText(t: Dictionary, error: unknown): string {
  if (error instanceof ApiError) {
    const base = t.errors[error.code] ?? error.message;
    const fields = t === es ? error.fields?.map((f) => f.message).filter((m) => m !== base) : undefined;
    return fields?.length ? `${base} ${fields.join(' ')}` : base;
  }
  return error instanceof Error ? error.message : String(error);
}
