import { useState, type FormEvent } from 'react';
import { Link, useLocation, useNavigate } from 'react-router';
import { useDemoAccounts, useSession } from '../app/context.tsx';
import { useI18n } from '../i18n/index.tsx';
import { ErrorNote, Field } from '../ui/components.tsx';

export function Login() {
  const { t } = useI18n();
  const { login, register } = useSession();
  const demo = useDemoAccounts();
  const navigate = useNavigate();
  const from = (useLocation().state as { from?: string } | null)?.from ?? '/viviendas';
  const [isNew, setNew] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);

  const run = (action: Promise<void>) => {
    setBusy(true);
    setError(null);
    action.then(
      () => navigate(from, { replace: true }),
      (e: unknown) => {
        setError(e);
        setBusy(false);
      },
    );
  };

  const submit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    const email = String(data.get('email'));
    const password = String(data.get('password'));
    run(isNew ? register({ email, password, display_name: String(data.get('name')) }) : login({ email, password }));
  };

  return (
    <section className="narrow">
      <h1>{isNew ? t.auth.register : t.auth.login}</h1>
      <div className="segmented">
        <button type="button" aria-pressed={!isNew} onClick={() => setNew(false)}>
          {t.auth.login}
        </button>
        <button type="button" aria-pressed={isNew} onClick={() => setNew(true)}>
          {t.auth.register}
        </button>
      </div>
      <form onSubmit={submit} className="card">
        {isNew && (
          <Field label={t.auth.name}>
            <input name="name" required maxLength={60} autoComplete="nickname" />
          </Field>
        )}
        <Field label={t.auth.email}>
          <input name="email" type="email" required autoComplete="email" />
        </Field>
        <Field label={t.auth.password} hint={isNew ? t.auth.passwordHint : undefined}>
          <input
            name="password"
            type="password"
            required
            minLength={isNew ? 10 : undefined}
            autoComplete={isNew ? 'new-password' : 'current-password'}
          />
        </Field>
        {isNew && (
          <p className="hint">
            <Link to="/privacidad">{t.legal.link}</Link>
          </p>
        )}
        <ErrorNote error={error} />
        <button type="submit" className="btn btn-primary" disabled={busy}>
          {isNew ? t.auth.register : t.auth.login}
        </button>
      </form>
      {demo.accounts.length > 0 && (
        <>
          <h2>{t.auth.demoAccounts}</h2>
          <div className="actions">
            {demo.accounts.map((a) => (
              <button key={a.email} type="button" className="btn" disabled={busy} onClick={() => run(demo.enter(a.email))}>
                {a.role === 'INQUILINO' ? t.nav.tenant : t.nav.landlord}
              </button>
            ))}
          </div>
        </>
      )}
    </section>
  );
}
