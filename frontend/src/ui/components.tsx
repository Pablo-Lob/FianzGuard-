import { useState, type ReactNode } from 'react';
import type { ElementStatus, InspectionStatus, RoomOut } from '../api/types.ts';
import { errorText, useI18n } from '../i18n/index.tsx';

export function ErrorNote({ error }: { error: unknown }) {
  const { t } = useI18n();
  if (!error) return null;
  return (
    <p className="alert alert-bad" role="alert">
      {errorText(t, error)}
    </p>
  );
}

export function Loading({ error, retry }: { error?: unknown; retry?: () => void }) {
  const { t } = useI18n();
  if (!error) {
    return (
      <p className="muted" role="status">
        {t.common.loading}
      </p>
    );
  }
  return (
    <>
      <ErrorNote error={error} />
      {retry && (
        <button type="button" className="btn" onClick={retry}>
          {t.common.retry}
        </button>
      )}
    </>
  );
}

export function StatusTag({ status }: { status: ElementStatus | null }) {
  const { t } = useI18n();
  return <span className={`tag tag-${status ?? 'none'}`}>{t.status[status ?? 'none']}</span>;
}

export function StateTag({ status }: { status: InspectionStatus }) {
  const { t } = useI18n();
  return <span className={`tag state-${status}`}>{t.inspectionStatus[status]}</span>;
}

/** «Elemento · Estancia» de un comentario, o nada si es sobre toda la inspección. */
export function CommentTarget({ rooms, elementId }: { rooms: RoomOut[]; elementId: string | null }) {
  const room = rooms.find((r) => r.elements.some((e) => e.id === elementId));
  const element = room?.elements.find((e) => e.id === elementId);
  if (!room || !element) return null;
  return (
    <span className="muted">
      {' '}
      · {element.name} · {room.name}
    </span>
  );
}

export function PrivacyNote({ id }: { id: string }) {
  const { t } = useI18n();
  return (
    <p className="hint" id={id}>
      {t.common.privacy}
    </p>
  );
}

/** Sello circular: la firma visual de una inspección cerrada. */
export function Stamp({ label, tone = 'seal' }: { label: string; tone?: 'seal' | 'ok' | 'bad' }) {
  return (
    <svg className={`stamp stamp-${tone}`} viewBox="0 0 120 120" role="img" aria-label={label}>
      <circle cx="60" cy="60" r="56" />
      <circle cx="60" cy="60" r="48" strokeDasharray="2 4" />
      <path d={tone === 'bad' ? 'M46 30 l28 28 M74 30 l-28 28' : 'M42 42 l12 12 l24 -24'} />
      <text
        x="60"
        y="82"
        textAnchor="middle"
        textLength={label.length > 7 ? 78 : undefined}
        lengthAdjust="spacingAndGlyphs"
      >
        {label.toUpperCase()}
      </text>
    </svg>
  );
}

export function Hash({ value, short = false }: { value: string; short?: boolean }) {
  return (
    <code className="hash" title={value}>
      {short ? `${value.slice(0, 10)}…${value.slice(-6)}` : value}
    </code>
  );
}

export function CopyButton({ text }: { text: string }) {
  const { t } = useI18n();
  const [done, setDone] = useState(false);
  return (
    <button
      type="button"
      className="btn btn-small"
      onClick={() => {
        navigator.clipboard.writeText(text).then(
          () => setDone(true),
          (error: unknown) => console.warn('No se pudo copiar', error),
        );
      }}
    >
      {done ? t.common.copied : t.common.copy}
    </button>
  );
}

export function Field({ label, hint, children }: { label: string; hint?: string; children: ReactNode }) {
  return (
    <div className="field">
      <label>
        <span>{label}</span>
        {children}
      </label>
      {hint && <small className="hint">{hint}</small>}
    </div>
  );
}
