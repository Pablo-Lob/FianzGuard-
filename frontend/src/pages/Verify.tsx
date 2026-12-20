import { useState, type ChangeEvent, type FormEvent } from 'react';
import { useNavigate, useParams, useSearchParams } from 'react-router';
import { useApi, useLoad } from '../app/context.tsx';
import { fill, useI18n } from '../i18n/index.tsx';
import { ErrorNote, Hash, Loading, Stamp } from '../ui/components.tsx';
import { dateTime } from '../ui/format.ts';

export function Verify() {
  const { id } = useParams();
  const [params] = useSearchParams();
  const { t } = useI18n();
  const navigate = useNavigate();
  const v = t.verify;

  const lookup = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const value = String(new FormData(event.currentTarget).get('id')).trim();
    void navigate(`/verify/${encodeURIComponent(value)}`);
  };

  return (
    <section className="narrow">
      <h1>{v.title}</h1>
      <p className="lead">{v.intro}</p>
      {id ? (
        <Result key={id} id={id} root={params.get('r') ?? undefined} />
      ) : (
        <form onSubmit={lookup} className="card">
          <label className="field">
            <span>{v.lookup}</span>
            <input name="id" required />
          </label>
          <button type="submit" className="btn btn-primary">
            {v.go}
          </button>
        </form>
      )}
    </section>
  );
}

function Result({ id, root }: { id: string; root?: string }) {
  const { t, lang } = useI18n();
  const api = useApi();
  const result = useLoad(() => api.verify(id, root), `${id}|${root ?? ''}`);
  const [check, setCheck] = useState<{ tone: 'ok' | 'warn' | 'bad'; text: string } | null>(null);
  const [error, setError] = useState<unknown>(null);
  const v = t.verify;
  const data = result.data;

  if (!data) return <Loading error={result.error} retry={result.reload} />;

  const upload = (kind: 'photo' | 'pdf') => (event: ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    event.target.value = '';
    if (!file) return;
    setError(null);
    setCheck(null);
    const request =
      kind === 'photo'
        ? api.verifyPhoto(id, file).then((r) =>
            r.match ? ({ tone: 'ok', text: v.photoOk } as const) : ({ tone: 'bad', text: v.photoKo } as const),
          )
        : api.verifyPdf(id, file).then((r) => {
            // Solo BYTES demuestra que es el documento sellado; ROOT es una mera declaración del fichero.
            if (r.method === 'BYTES') return { tone: 'ok', text: v.pdfOk } as const;
            if (r.method === 'ROOT') return { tone: 'warn', text: v.pdfRoot } as const;
            return { tone: 'bad', text: v.pdfKo } as const;
          });
    request.then(setCheck, setError);
  };

  const tone = data.result === 'INTEGRO' ? 'ok' : data.result === 'MANIPULADO' ? 'bad' : 'seal';
  const firstPhoto = data.photos.find((p) => p.ok);

  return (
    <>
      <div className={`card sealed result result-${data.result}`} role="status">
        <Stamp label={v[data.result]} tone={tone} />
        <div>
          <h2>{v[data.result]}</h2>
          <p>{v[`${data.result}_text`]}</p>
          <p className="muted">
            {t.kind[data.kind]} · {fill(v.counts, { events: data.event_count, photos: data.photo_count })}
            {data.sealed_at && ` · ${dateTime(data.sealed_at, lang)}`}
          </p>
          {data.qr_root_matches !== null && <p>{data.qr_root_matches ? v.qrOk : v.qrKo}</p>}
          {data.root_hash && <Hash value={data.root_hash} />}
        </div>
      </div>

      {data.problems.length > 0 && (
        <section className="card">
          <h2>{v.problems}</h2>
          <ul>
            {data.problems.map((p, i) => (
              <li key={i}>
                <b>{v.code[p.code]}</b> <small className="muted">{p.code}</small>
                {p.photo_id && (
                  <>
                    {' '}
                    <Hash value={p.photo_id} short />
                  </>
                )}
              </li>
            ))}
          </ul>
        </section>
      )}

      {data.result !== 'NO_SELLADA' && (
        <section className="card">
          <div className="actions">
            <label className="btn btn-file">
              {v.checkPhoto}
              <input type="file" accept="image/*" onChange={upload('photo')} />
            </label>
            <label className="btn btn-file">
              {v.checkPdf}
              <input type="file" accept="application/pdf" onChange={upload('pdf')} />
            </label>
          </div>
          {check && (
            <p className={`alert alert-${check.tone}`} role="status">
              {check.text}
            </p>
          )}
          <ErrorNote error={error} />
        </section>
      )}

      {api.mode === 'demo' && data.result !== 'NO_SELLADA' && (
        <section className="card demo-tools">
          <p className="hint">{v.tamperHint}</p>
          <div className="actions">
            <button
              type="button"
              className="btn btn-danger"
              disabled={!firstPhoto}
              onClick={() => {
                if (firstPhoto) api.demoTamperPhoto?.(firstPhoto.id).then(result.reload, setError);
              }}
            >
              {v.tamper}
            </button>
            <button
              type="button"
              className="btn"
              onClick={() => {
                setCheck(null);
                api.demoReset?.().then(result.reload, setError);
              }}
            >
              {v.restore}
            </button>
          </div>
        </section>
      )}
    </>
  );
}
