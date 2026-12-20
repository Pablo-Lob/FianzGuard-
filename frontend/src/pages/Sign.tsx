import { useRef, useState, type FormEvent, type PointerEvent } from 'react';
import { Link, useParams } from 'react-router';
import { ApiError } from '../api/Api.ts';
import type { InspectionDetail } from '../api/types.ts';
import { useApi, useLoad } from '../app/context.tsx';
import { fill, useI18n } from '../i18n/index.tsx';
import { CommentTarget, ErrorNote, Field, Hash, Loading, PrivacyNote, Stamp, StateTag, StatusTag } from '../ui/components.tsx';
import { dateTime } from '../ui/format.ts';

export function Sign() {
  const { id = '' } = useParams();
  const { t, lang } = useI18n();
  const api = useApi();
  const inspection = useLoad(() => api.getInspection(id), id);
  const [error, setError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);
  const s = t.sign;
  const data = inspection.data;

  if (!data) return <Loading error={inspection.error} retry={inspection.reload} />;

  const sealed = data.status === 'CERRADA';
  const incidents = data.rooms.flatMap((r) =>
    r.elements.filter((e) => e.status && e.status !== 'BUENO').map((e) => ({ room: r.name, element: e })),
  );
  const pending = data.progress.total - data.progress.done;

  return (
    <section className="narrow">
      <p>
        <Link to={`/viviendas/${data.property_id}`}>← {t.common.back}</Link>
      </p>
      <h1>{s.title}</h1>
      <p>
        {t.kind[data.kind]} <StateTag status={data.status} />
      </p>
      {pending > 0 && (
        <p className="alert alert-warn">
          {fill(s.pending, { n: pending })} <Link to={`/inspecciones/${data.id}`}>{t.property.continue}</Link>
        </p>
      )}

      <section className="card">
        <h2>{s.incidents}</h2>
        {incidents.length === 0 && <p className="muted">{s.noIncidents}</p>}
        <ul className="plain">
          {incidents.map(({ room, element }) => (
            <li key={element.id}>
              <StatusTag status={element.status} /> <b>{element.name}</b> · {room}
              {element.note && <p className="note">{element.note}</p>}
              {element.photos.map((photo, i) => (
                <img
                  key={photo.id}
                  className="thumb"
                  src={photo.thumb_url}
                  alt={fill(t.walk.photoAlt, { n: i + 1, element: element.name })}
                />
              ))}
            </li>
          ))}
        </ul>
      </section>

      <Comments inspection={data} onChange={inspection.reload} />

      <section className="card">
        <h2>{s.signatures}</h2>
        <ul className="plain">
          {data.signatures.map((signature) => (
            <li key={signature.role}>
              <b>{signature.display_name}</b> · {t.role[signature.role]} · {dateTime(signature.signed_at, lang)}
            </li>
          ))}
        </ul>
        {!sealed && data.next_signer && data.next_signer !== data.my_role && (
          <p className="muted">{fill(s.waiting, { role: t.role[data.next_signer] })}</p>
        )}
        {!sealed && data.next_signer === data.my_role && (
          <SignForm
            key={data.version}
            inspection={data}
            onSigned={() => {
              setError(null);
              inspection.reload();
            }}
            onStale={(e) => {
              setError(e);
              inspection.reload();
            }}
          />
        )}
        {data.status === 'FIRMADA_AMBOS' && (
          <>
            <p className="hint">{s.closeHint}</p>
            <button
              type="button"
              className="btn btn-seal"
              disabled={busy}
              onClick={() => {
                setBusy(true);
                api.close(data.id).then(
                  () => {
                    setBusy(false);
                    inspection.reload();
                  },
                  (e: unknown) => {
                    setBusy(false);
                    setError(e);
                  },
                );
              }}
            >
              {s.close}
            </button>
          </>
        )}
        <ErrorNote error={error} />
      </section>

      {data.seal && (
        <section className="card sealed">
          <Stamp label={t.landing.stamp} />
          <div>
            <h2>{fill(s.sealed, { date: dateTime(data.seal.sealed_at, lang) })}</h2>
            <Hash value={data.seal.root_hash} />
            <div className="actions">
              <Link className="btn btn-primary" to={`/informe/${data.id}`}>
                {t.property.report}
              </Link>
              <Link className="btn" to={`/verify/${data.id}?r=${data.seal.root_hash}`}>
                {t.property.verify}
              </Link>
            </div>
          </div>
        </section>
      )}
    </section>
  );
}

function Comments({ inspection, onChange }: { inspection: InspectionDetail; onChange: () => void }) {
  const { t, lang } = useI18n();
  const api = useApi();
  const [error, setError] = useState<unknown>(null);
  const s = t.sign;

  const submit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const form = event.currentTarget;
    const values = new FormData(form);
    const text = String(values.get('text'));
    const element_id = String(values.get('element_id')) || null;
    setError(null);
    api.addComment(inspection.id, { element_id, text }).then(() => {
      form.reset();
      onChange();
    }, setError);
  };

  return (
    <section className="card">
      <h2>{s.comments}</h2>
      {inspection.comments.length === 0 && <p className="muted">{s.noComments}</p>}
      <ul className="plain">
        {inspection.comments.map((c) => (
          <li key={c.id}>
            <b>{t.role[c.author_role]}</b>
            <CommentTarget rooms={inspection.rooms} elementId={c.element_id} /> <small className="muted">{dateTime(c.created_at, lang)}</small>
            <p className="note">{c.text}</p>
          </li>
        ))}
      </ul>
      {inspection.status !== 'CERRADA' && (
        <form onSubmit={submit}>
          <label className="field">
            <span>{s.commentAbout}</span>
            <select name="element_id">
              <option value="">{s.wholeInspection}</option>
              {inspection.rooms.map((room) => (
                <optgroup key={room.id} label={room.name}>
                  {room.elements.map((element) => (
                    <option key={element.id} value={element.id}>
                      {element.name}
                    </option>
                  ))}
                </optgroup>
              ))}
            </select>
          </label>
          <label className="field">
            <span>{s.comment}</span>
            <textarea name="text" rows={2} required maxLength={1000} aria-describedby="privacy-comment" />
          </label>
          <PrivacyNote id="privacy-comment" />
          <button type="submit" className="btn">
            {s.addComment}
          </button>
          <ErrorNote error={error} />
        </form>
      )}
    </section>
  );
}

function SignForm({
  inspection,
  onSigned,
  onStale,
}: {
  inspection: InspectionDetail;
  onSigned: () => void;
  onStale: (error: unknown) => void;
}) {
  const { t } = useI18n();
  const api = useApi();
  const canvas = useRef<HTMLCanvasElement>(null);
  const drawing = useRef(false);
  const [drawn, setDrawn] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const s = t.sign;

  const point = (e: PointerEvent<HTMLCanvasElement>) => {
    const box = e.currentTarget.getBoundingClientRect();
    return [
      ((e.clientX - box.left) * e.currentTarget.width) / box.width,
      ((e.clientY - box.top) * e.currentTarget.height) / box.height,
    ] as const;
  };

  const submit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const full_name = String(new FormData(event.currentTarget).get('full_name'));
    const png = drawn ? canvas.current?.toDataURL('image/png').split(',')[1] : null;
    setBusy(true);
    const request = { full_name, accept: true as const, version: inspection.version, drawn_png_base64: png ?? null };
    api.sign(inspection.id, request).then(onSigned, (e: unknown) => {
      setBusy(false);
      if (e instanceof ApiError && e.code === 'VERSION_CONFLICT') onStale(e);
      else setError(e);
    });
  };

  return (
    <form onSubmit={submit}>
      <Field label={s.fullName}>
        <input name="full_name" required maxLength={120} autoComplete="name" />
      </Field>
      <p className="field-label">{s.draw}</p>
      <canvas
        ref={canvas}
        width={600}
        height={180}
        className="pad"
        aria-label={s.draw}
        onPointerDown={(e) => {
          const ctx = e.currentTarget.getContext('2d');
          if (!ctx) return;
          drawing.current = true;
          e.currentTarget.setPointerCapture(e.pointerId);
          ctx.lineWidth = 3;
          ctx.lineCap = 'round';
          ctx.beginPath();
          ctx.moveTo(...point(e));
        }}
        onPointerMove={(e) => {
          const ctx = e.currentTarget.getContext('2d');
          if (!drawing.current || !ctx) return;
          ctx.lineTo(...point(e));
          ctx.stroke();
          setDrawn(true);
        }}
        onPointerUp={() => (drawing.current = false)}
      />
      {drawn && (
        <button
          type="button"
          className="btn btn-small"
          onClick={() => {
            canvas.current?.getContext('2d')?.clearRect(0, 0, 600, 180);
            setDrawn(false);
          }}
        >
          {s.clear}
        </button>
      )}
      <label className="check">
        <input type="checkbox" name="accept" required />
        <span>{s.accept}</span>
      </label>
      <button type="submit" className="btn btn-primary" disabled={busy}>
        {s.sign}
      </button>
      <ErrorNote error={error} />
    </form>
  );
}
