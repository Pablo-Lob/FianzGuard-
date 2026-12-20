import { useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router';
import type { InspectionKind, InspectionSummary, InvitationOut, PropertyDetail } from '../api/types.ts';
import { useApi, useLoad } from '../app/context.tsx';
import { fill, useI18n } from '../i18n/index.tsx';
import { CopyButton, ErrorNote, Field, Loading, StateTag } from '../ui/components.tsx';
import { money } from '../ui/format.ts';

export function Property() {
  const { id = '' } = useParams();
  const { t, lang } = useI18n();
  const api = useApi();
  const property = useLoad(() => api.getProperty(id), id);
  const [invitation, setInvitation] = useState<InvitationOut | null>(null);
  const [error, setError] = useState<unknown>(null);
  const p = t.property;
  const data = property.data;

  if (!data) return <Loading error={property.error} retry={property.reload} />;

  return (
    <>
      <p>
        <Link to="/viviendas">← {t.nav.properties}</Link>
      </p>
      <h1>{data.reference}</h1>
      <p className="muted">
        {data.address} · {p.deposit} {money(data.deposit_cents, lang)}
      </p>

      <section className="card">
        <h2>{p.members}</h2>
        <ul className="plain">
          {data.members.map((m) => (
            <li key={m.user_id}>
              <b>{m.display_name}</b> · {t.role[m.role]}
            </li>
          ))}
        </ul>
        {data.members.length < 2 && (
          <>
            <button
              type="button"
              className="btn"
              onClick={() => {
                api.createInvitation(data.id).then(setInvitation, setError);
              }}
            >
              {p.invite}
            </button>
            {invitation && (
              <p className="invite">
                <code className="hash">{invitation.url}</code> <CopyButton text={invitation.url} />
                <small className="hint">{p.inviteHint}</small>
              </p>
            )}
            <ErrorNote error={error} />
          </>
        )}
      </section>

      <div className="grid">
        <InspectionCard kind="ENTRADA" summary={data.entry} property={data} />
        <InspectionCard kind="SALIDA" summary={data.exit} property={data} />
      </div>
      {data.exit && (
        <p>
          <Link className="btn btn-primary" to={`/inspecciones/${data.exit.id}/comparativa`}>
            {p.compare}
          </Link>
        </p>
      )}
    </>
  );
}

function InspectionCard({
  kind,
  summary,
  property,
}: {
  kind: InspectionKind;
  summary: InspectionSummary | null;
  property: PropertyDetail;
}) {
  const { t, lang } = useI18n();
  const api = useApi();
  const navigate = useNavigate();
  const p = t.property;
  const locked = kind === 'SALIDA' && property.entry?.status !== 'CERRADA';
  const templates = useLoad(() => api.templates(), 'templates');
  const [template, setTemplate] = useState('piso_estandar');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);

  const start = () => {
    setBusy(true);
    api
      .createInspection(property.id, kind === 'ENTRADA' ? { kind, template_key: template } : { kind })
      .then(
        (created) => navigate(`/inspecciones/${created.id}`),
        (e: unknown) => {
          setError(e);
          setBusy(false);
        },
      );
  };

  return (
    <section className="card">
      <h2>
        {t.kind[kind]} {summary && <StateTag status={summary.status} />}
      </h2>
      {summary ? (
        <>
          <p className="muted">{fill(t.walk.progress, { ...summary.progress })}</p>
          <progress value={summary.progress.done} max={summary.progress.total} aria-label={t.kind[kind]} />
          <div className="actions">
            {summary.status !== 'CERRADA' && (
              <Link className="btn btn-primary" to={`/inspecciones/${summary.id}`}>
                {p.continue}
              </Link>
            )}
            <Link className="btn" to={`/inspecciones/${summary.id}/firma`}>
              {p.review}
            </Link>
            <Link className="btn" to={`/informe/${summary.id}`}>
              {p.report}
            </Link>
            <Link className="btn" to={`/inspecciones/${summary.id}/historial`}>
              {p.history}
            </Link>
            {summary.status === 'CERRADA' && (
              <Link className="btn" to={`/verify/${summary.id}`}>
                {p.verify}
              </Link>
            )}
          </div>
        </>
      ) : locked ? (
        <p className="muted">{p.exitLocked}</p>
      ) : (
        <>
          {kind === 'ENTRADA' && (
            <Field label={p.template}>
              <select value={template} onChange={(e) => setTemplate(e.target.value)}>
                {templates.data?.templates.map((x) => (
                  <option key={x.key} value={x.key}>
                    {x.name[lang]}
                  </option>
                ))}
              </select>
            </Field>
          )}
          <ErrorNote error={error ?? templates.error} />
          <button type="button" className="btn btn-primary" onClick={start} disabled={busy}>
            {kind === 'ENTRADA' ? p.startEntry : p.startExit}
          </button>
        </>
      )}
    </section>
  );
}
