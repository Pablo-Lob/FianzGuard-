import { useEffect } from 'react';
import { useSession } from '../app/context.tsx';

export const welcome = { go: (url: string) => window.location.replace(url) };

export function Landing() {
  const { api } = useSession();
  const demo = api.mode === 'demo';

  useEffect(() => {
    const url = new URL('bienvenida/index.html', window.location.href);
    if (demo) url.searchParams.set('demo', '1');
    welcome.go(url.href);
  }, [demo]);

  return null;
}
