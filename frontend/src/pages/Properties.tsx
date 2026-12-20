import { useState, type FormEvent } from 'react';
import { Link, useNavigate } from 'react-router';
import { ApiError } from '../api/Api.ts';
import type { Role } from '../api/types.ts';
import { useApi, useLoad, useSession } from '../app/context.tsx';
import { useI18n } from '../i18n/index.tsx';
import { ErrorNote, Field, Loading, StateTag } from '../ui/components.tsx';
import { parseEuros } from '../ui/format.ts';

export function Properties() {
  const { t } = useI18n();
  const api = useApi();
  const navigate = useNavigate();
  const list = useLoad(() => api.listProperties(), 'properties');
  const [error, setError] = useState<unknown>(null);
  const p = t.properties;

  const create = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    const field = (name: string) => String(data.get(name));
    const deposit_cents = parseEuros(field('deposit'));
    if (Number.isNaN(deposit_cents)) {
      setError(new ApiError(422, 'VALIDATION_ERROR', p.badDeposit));
      return;
    }
    api
      .createProperty({
        reference: field('reference'),
        address: field('address'),
        contract_start: field('start'),
        deposit_cents,
        role: field('role') as Role,
      })
      .then((created) => navigate(`/viviendas/${created.id}`), setError);
  };

  if (!list.data) return <Loading error={list.error} retry={list.reload} />;

  return (
    <>
      <h1>{p.title}</h1>
      {list.data.length === 0 && <p className="empty">{p.empty}</p>}
      <ul className="grid">
        {list.data.map((item) => (
          <li key={item.id} className="card">
            <h2>
              <Link to={`/viviendas/${item.id}`} className="stretched">
                {item.reference}
              </Link>
            </h2>
            <p className="muted">{item.address}</p>
            <p>
              {p.youAre}: {t.role[item.my_role]}
            </p>
            <p className="tags">
              {[item.entry, item.exit].map(
                (insp) =>
                  insp && (
                    <span key={insp.id}>
                      {t.kind[insp.kind]} <StateTag status={insp.status} />
                    </span>
                  ),
              )}
            </p>
          </li>
        ))}
      </ul>

      <details className="card" open={list.data.length === 0}>
        <summary>{p.add}</summary>
        <form onSubmit={create}>
          <Field label={p.reference}>
            <input name="reference" required maxLength={80} />
          </Field>
          <Field label={p.address}>
            <input name="address" required maxLength={200} autoComplete="street-address" />
          </Field>
          <Field label={p.start}>
            <input name="start" type="date" required />
          </Field>
          <Field label={p.deposit}>
            <input name="deposit" inputMode="decimal" required />
          </Field>
          <Field label={p.role}>
            <select name="role">
              <option value="INQUILINO">{t.role.INQUILINO}</option>
              <option value="CASERO">{t.role.CASERO}</option>
            </select>
          </Field>
          <ErrorNote error={error} />
          <button type="submit" className="btn btn-primary">
            {p.create}
          </button>
        </form>
      </details>
      <DeleteAccount />
    </>
  );
}

function DeleteAccount() {
  const { t } = useI18n();
  const { api, logout } = useSession();
  const navigate = useNavigate();
  const [error, setError] = useState<unknown>(null);
  const p = t.properties;

  return (
    <details className="quiet">
      <summary>{p.deleteAccount}</summary>
      <form
        onSubmit={(event) => {
          event.preventDefault();
          const password = String(new FormData(event.currentTarget).get('password'));
          api.deleteAccount(password).then(() => {
            logout();
            void navigate('/');
          }, setError);
        }}
      >
        <Field label={t.auth.password} hint={p.deleteHint}>
          <input name="password" type="password" required autoComplete="current-password" />
        </Field>
        <ErrorNote error={error} />
        <button type="submit" className="btn btn-danger">
          {p.deleteConfirm}
        </button>
      </form>
    </details>
  );
}
