import { Link, useParams } from 'react-router';
import { useApi, useLoad } from '../app/context.tsx';
import { fill, useI18n } from '../i18n/index.tsx';
import { CommentTarget, Hash, Loading, Stamp, StatusTag } from '../ui/components.tsx';
import { dateTime } from '../ui/format.ts';

/** En modo demo el PDF del seed puede no existir: el servidor devolvería index.html. */
async function pdfAvailable(url: string): Promise<boolean> {
  try {
    const res = await fetch(url, { method: 'HEAD' });
    return res.ok && (res.headers.get('content-type')?.includes('pdf') ?? false);
  } catch (error) {
    console.warn('No se pudo comprobar el PDF', error);
    return false;
  }
}

export function Report() {
  const { id = '' } = useParams();
  const { t, lang } = useI18n();
  const api = useApi();
  const inspection = useLoad(() => api.getInspection(id), id);
  const data = inspection.data;
  const pdfUrl = data && !data.report_url.startsWith('#') ? data.report_url : '';
  const pdf = useLoad(async () => {
    if (!pdfUrl) return false;
    return api.mode === 'http' ? true : pdfAvailable(pdfUrl);
  }, pdfUrl);
  const r = t.report;

  if (!data) return <Loading error={inspection.error} retry={inspection.reload} />;

  return (
    <article className="report">
      <p className="no-print">
        <Link to={`/viviendas/${data.property_id}`}>← {t.common.back}</Link>
      </p>
      <header className="report-head">
        <div>
          <p className="eyebrow">FianzaGuard</p>
          <h1>{fill(r.title, { kind: t.kind[data.kind].toLowerCase() })}</h1>
        </div>
        {data.seal && <Stamp label={t.landing.stamp} />}
      </header>
      {!data.seal && <p className="alert alert-warn">{r.draft}</p>}

      <div className="actions no-print">
        {pdfUrl && pdf.data && (
          <a className="btn btn-primary" href={pdfUrl} download>
            {r.pdf}
          </a>
        )}
        <button type="button" className="btn" onClick={() => window.print()}>
          {r.print}
        </button>
      </div>
      {pdfUrl && pdf.data === false && <p className="hint no-print">{r.pdfMissing}</p>}

      {data.seal && (
        <dl className="card">
          <dt>{r.sealedAt}</dt>
          <dd>{dateTime(data.seal.sealed_at, lang)}</dd>
          <dt>{r.events}</dt>
          <dd>{data.seal.event_count}</dd>
          <dt>{r.photos}</dt>
          <dd>{data.seal.photo_count}</dd>
          <dt>{r.root}</dt>
          <dd>
            <Hash value={data.seal.root_hash} />
          </dd>
          <dt>{r.verifyAt}</dt>
          <dd>
            <a className="hash" href={data.seal.verify_url}>
              {data.seal.verify_url}
            </a>
          </dd>
        </dl>
      )}

      {data.rooms.map((room) => (
        <section key={room.id}>
          <h2>{room.name}</h2>
          <ul className="plain">
            {room.elements.map((element) => (
              <li key={element.id} className="report-row">
                <b>{element.name}</b> <StatusTag status={element.status} />
                {element.note && <p className="note">{element.note}</p>}
                {element.photos.map((photo, i) => (
                  <figure key={photo.id}>
                    <img src={photo.thumb_url} alt={fill(t.walk.photoAlt, { n: i + 1, element: element.name })} />
                    <figcaption>
                      <Hash value={photo.sha256_stored} short />
                    </figcaption>
                  </figure>
                ))}
              </li>
            ))}
          </ul>
        </section>
      ))}

      {data.comments.length > 0 && (
        <section>
          <h2>{t.sign.comments}</h2>
          <ul className="plain">
            {data.comments.map((c) => (
              <li key={c.id}>
                <b>{t.role[c.author_role]}</b>
                <CommentTarget rooms={data.rooms} elementId={c.element_id} />: {c.text}
              </li>
            ))}
          </ul>
        </section>
      )}
      <section>
        <h2>{t.sign.signatures}</h2>
        <ul className="plain">
          {data.signatures.map((s) => (
            <li key={s.role}>
              <b>{s.display_name}</b> · {t.role[s.role]} · {dateTime(s.signed_at, lang)}
            </li>
          ))}
        </ul>
      </section>
      <p className="hint">{t.common.notLegal}</p>
    </article>
  );
}
