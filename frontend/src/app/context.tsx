import { createContext, startTransition, useContext, useEffect, useState, type ReactNode } from 'react';
import { ApiError, type Api } from '../api/Api.ts';
import type { LoginIn, RegisterIn, UserOut } from '../api/types.ts';

interface Session {
  api: Api;
  /** undefined mientras se comprueba. */
  user: UserOut | null | undefined;
  login: (i: LoginIn) => Promise<void>;
  register: (i: RegisterIn) => Promise<void>;
  logout: () => void;
}

const Context = createContext<Session | null>(null);

export function SessionProvider({ api, children }: { api: Api; children: ReactNode }) {
  const [user, setUser] = useState<UserOut | null | undefined>(undefined);

  useEffect(() => {
    api.me().then(setUser, (error: unknown) => {
      if (!(error instanceof ApiError && error.status === 401)) console.error(error);
      setUser(null);
    });
  }, [api]);

  const value: Session = {
    api,
    user,
    login: async (i) => setUser((await api.login(i)).user),
    register: async (i) => setUser((await api.register(i)).user),
    logout: () => {
      api.logout();
      // En la misma transición que la navegación: si no, la zona privada redirige antes a «Entrar».
      startTransition(() => setUser(null));
    },
  };
  return <Context.Provider value={value}>{children}</Context.Provider>;
}

export function useSession(): Session {
  const session = useContext(Context);
  if (!session) throw new Error('Falta SessionProvider');
  return session;
}

export const useApi = () => useSession().api;

/** Carga asíncrona con recarga; conserva el dato anterior mientras recarga. */
export function useLoad<T>(load: () => Promise<T>, key: string) {
  const [state, setState] = useState<{ key: string; data?: T; error?: unknown }>({ key });
  useEffect(() => {
    let alive = true;
    load().then(
      (data) => alive && setState({ key, data }),
      (error: unknown) => alive && setState({ key, error }),
    );
    return () => {
      alive = false;
    };
    // `load` cambia en cada render; la identidad de la carga la marca `key`.
  }, [key]);
  const current = state.key === key ? state : { data: undefined, error: undefined };
  const reload = () =>
    load().then(
      (data) => setState({ key, data }),
      (error: unknown) => setState({ key, error }),
    );
  return { data: current.data, error: current.error, reload };
}

export function useDemoAccounts() {
  const { api, login } = useSession();
  const [accounts, setAccounts] = useState<{ email: string; password: string; role: string }[]>([]);
  useEffect(() => {
    // La primera condición saca las cuentas de ejemplo de la compilación de producción http.
    if (import.meta.env.PROD && import.meta.env.VITE_API_MODE !== 'demo') return;
    if (api.mode !== 'demo') return;
    import('../api/demo/seed.ts').then(
      ({ SEED }) =>
        setAccounts(
          SEED.users.map((u) => ({
            email: u.email,
            password: u.password,
            role: SEED.property.members.find((m) => m.user_id === u.id)?.role ?? '',
          })),
        ),
      (error: unknown) => console.error(error),
    );
  }, [api]);
  const enter = async (email: string) => {
    const account = accounts.find((a) => a.email === email);
    if (account) await login({ email: account.email, password: account.password });
  };
  return { accounts, enter };
}
