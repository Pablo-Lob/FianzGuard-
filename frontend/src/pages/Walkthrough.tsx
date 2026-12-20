import { useEffect, useState, type ChangeEvent } from 'react';
import { Link, useParams } from 'react-router';
import type { ElementOut, ElementStatus, InspectionDetail, RoomOut } from '../api/types.ts';
import { useApi, useLoad } from '../app/context.tsx';
import { fill, useI18n } from '../i18n/index.tsx';
import { ErrorNote, Hash, Loading, PrivacyNote, StatusTag } from '../ui/components.tsx';
import { dateTime } from '../ui/format.ts';

const STATUSES: ElementStatus[] = ['BUENO', 'DESGASTE_NORMAL', 'DANADO', 'FALTA'];

export function Walkthrough() {
  const { id = '' } = useParams();
  const { t } = useI18n();
  const api = useApi();
  const inspection = useLoad(() => api.getInspection(id), id);
  const [chosen, setChosen] = useState<number | null>(null);
  const [dirty, setDirty] = useState(false);
  const data = inspection.data;
  const w = t.walk;

  if (!data) return <Loading error={inspection.error} retry={inspection.reload} />;

  const steps = data.rooms.flatMap((room) => room.elements.map((element) => ({ room, element })));
  const firstPending = steps.findIndex((s) => s.element.status === null);
  const index = chosen ?? Math.max(0, firstPending);
  const step = steps[index];
  if (!step) return null;
  // Se fija el paso al primer cambio para que no salte solo al marcar un estado.
  const pin = () => setChosen(index);

  return (
    <section className="narrow">
      <p>
        <Link to={`/viviendas/${data.property_id}`}>← {t.common.back}</Link>
      </p>
      <h1>{fill(w.title, { kind: t.kind[data.kind].toLowerCase() })}</h1>
      <progress value={data.progress.done} max={data.progress.total} aria-label={w.rooms} />
      <p className="muted" aria-live="polite">
        {fill(w.progress, { ...data.progress })}
      </p>
      <nav className="rooms" aria-label={w.rooms}>
        {data.rooms.map((room) => (
          <button
            key={room.id}
            type="button"
            disabled={dirty}
            aria-current={room.id === step.room.id ? 'step' : undefined}
            onClick={() => setChosen(steps.findIndex((s) => s.room.id === room.id))}
          >
            {room.name} <small>{done(room)}</small>
          </button>
        ))}
      </nav>
      {data.status === 'CERRADA' && <p className="alert">{w.sealed}</p>}
      {data.signatures.length > 0 && data.status !== 'CERRADA' && <p className="alert alert-warn">{w.signedWarning}</p>}

      <ElementStep
        key={step.element.id}
        inspection={data}
        room={step.room}
        element={step.element}
        onDirty={setDirty}
        onChange={() => {
          pin();
          return inspection.reload();
        }}
      />

      {dirty && <p className="alert alert-warn">{w.unsaved}</p>}
      <div className="pager">
        <button type="button" className="btn" disabled={dirty || index === 0} onClick={() => setChosen(index - 1)}>
          {w.prev}
        </button>
        <span>
          {index + 1}/{steps.length}
        </span>
        {index < steps.length - 1 ? (
          <button type="button" className="btn btn-primary" disabled={dirty} onClick={() => setChosen(index + 1)}>
            {w.next}
          </button>
        ) : dirty ? (
          <span />
        ) : (
          <Link className="btn btn-primary" to={`/inspecciones/${data.id}/firma`}>
            {w.finish}
          </Link>
        )}
      </div>
    </section>
  );
}

const done = (room: RoomOut) => `${room.elements.filter((e) => e.status).length}/${room.elements.length}`;

function ElementStep({
  inspection,
  room,
  element,
  onChange,
  onDirty,
}: {
  inspection: InspectionDetail;
  room: RoomOut;
  element: ElementOut;
  onChange: () => Promise<void>;
  onDirty: (dirty: boolean) => void;
}) {
  const { t, lang } = useI18n();
  const api = useApi();
  const w = t.walk;
  const sealed = inspection.status === 'CERRADA';
  const [note, setNote] = useState(element.note);
  const [busy, setBusy] = useState<'save' | 'photo' | null>(null);
  const [saved, setSaved] = useState(false);
  const [error, setError] = useState<unknown>(null);

  const run = (kind: 'save' | 'photo', action: () => Promise<unknown>) => {
    setBusy(kind);
    setError(null);
    setSaved(false);
    // Sigue ocupado hasta recargar para no enviar una versión caducada.
    action().then(
      async () => {
        await onChange();
        setBusy(null);
        setSaved(true);
      },
      async (e: unknown) => {
        await onChange();
        setBusy(null);
        setError(e);
      },
    );
  };

  const unsaved = !sealed && note.trim() !== element.note;
  useEffect(() => {
    onDirty(unsaved);
    return () => onDirty(false);
  }, [unsaved, onDirty]);

  const save = (status: ElementStatus) =>
    run('save', () => api.updateElement(inspection.id, element.id, { status, note, version: inspection.version }));

  const addPhoto = (event: ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    event.target.value = '';
    if (file) run('photo', () => api.uploadPhoto(inspection.id, element.id, file));
  };

  return (
    <article className="card step">
      <p className="eyebrow">{room.name}</p>
      <h2>
        {element.name} <StatusTag status={element.status} />
      </h2>

      <fieldset disabled={sealed || busy !== null}>
        <legend>{w.state}</legend>
        <div className="choices">
          {STATUSES.map((status) => (
            <label key={status} className={`choice choice-${status}`}>
              <input type="radio" name="status" checked={element.status === status} onChange={() => save(status)} />
              <span>{t.status[status]}</span>
            </label>
          ))}
        </div>
      </fieldset>

      <h3>{w.photos}</h3>
      <ul className="photos">
        {element.photos.map((photo, i) => (
          <li key={photo.id}>
            <img src={photo.thumb_url} alt={fill(w.photoAlt, { n: i + 1, element: element.name })} />
            <p className="photo-proof">
              {w.fingerprint}: <Hash value={photo.sha256_original} short />
              <br />
              {dateTime(photo.created_at, lang)}
            </p>
            {!sealed && (
              <button
                type="button"
                className="btn btn-small"
                disabled={busy !== null}
                onClick={() => run('photo', () => api.removePhoto(inspection.id, photo.id))}
              >
                {w.removePhoto}
              </button>
            )}
          </li>
        ))}
      </ul>
      {!sealed && (
        <label className="btn btn-file">
          {busy === 'photo' ? w.uploading : w.addPhoto}
          <input type="file" accept="image/*" capture="environment" onChange={addPhoto} disabled={busy !== null} />
        </label>
      )}

      <label className="field">
        <span>{w.note}</span>
        <textarea
          rows={3}
          maxLength={1000}
          value={note}
          readOnly={sealed}
          aria-describedby="privacy-note"
          onChange={(e) => setNote(e.target.value)}
        />
      </label>
      <PrivacyNote id="privacy-note" />
      {unsaved && (
        <>
          <button
            type="button"
            className="btn"
            disabled={!element.status || busy !== null}
            onClick={() => element.status && save(element.status)}
          >
            {w.saveNote}
          </button>
          <button type="button" className="link" onClick={() => setNote(element.note)}>
            {w.discard}
          </button>
          {!element.status && <p className="hint">{w.chooseStatus}</p>}
        </>
      )}
      <p className="saved" role="status">
        {saved ? w.saved : ''}
      </p>
      <ErrorNote error={error} />
    </article>
  );
}
