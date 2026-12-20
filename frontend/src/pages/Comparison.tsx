import { useState } from 'react';
import { Link, useParams } from 'react-router';
import type { ComparisonOut, ElementStatus, PhotoOut } from '../api/types.ts';
import { useApi, useLoad } from '../app/context.tsx';
import { estimateDeposit } from '../domain/comparison.ts';
import { fill, useI18n } from '../i18n/index.tsx';
import { Loading, StatusTag } from '../ui/components.tsx';
import { money, parseEuros } from '../ui/format.ts';

export function Comparison() {
  const { id = '' } = useParams();
  const api = useApi();
  const comparison = useLoad(() => api.comparison(id), id);

  if (!comparison.data) return <Loading error={comparison.error} retry={comparison.reload} />;
  return <ComparisonView data={comparison.data} />;
}

function ComparisonView({ data }: { data: ComparisonOut }) {
  const { t, lang } = useI18n();
  const [onlyWorse, setOnlyWorse] = useState(true);
  const [costs, setCosts] = useState<Record<number, string>>({});
  const c = t.compare;
  const cents = data.items.map((_, i) => parseEuros(costs[i] ?? '') || 0);
  const estimate = estimateDeposit(data.items, cents, data.deposit_cents);
  const rows = data.items.map((item, i) => ({ item, i })).filter((x) => !onlyWorse || x.item.change === 'EMPEORA');
  const imputable = data.items.map((item, i) => ({ item, i })).filter((x) => x.item.imputable);

  return (
    <>
      <p>
        <Link to="/viviendas">← {t.nav.properties}</Link>
      </p>
      <h1>{c.title}</h1>
      <p className="muted">{fill(c.summary, data.summary)}</p>
      <label className="check">
        <input type="checkbox" checked={onlyWorse} onChange={(e) => setOnlyWorse(e.target.checked)} />
        <span>{c.onlyChanges}</span>
      </label>

      <ul className="plain">
        {rows.map(({ item, i }) => (
          <li key={i} className={`card diff diff-${item.change}`}>
            <h2>
              {item.element} <small>{item.room}</small>
              <span className="tag">{t.change[item.change]}</span>
            </h2>
            <div className="sides">
              <Side label={c.entry} element={item.element} status={item.entry_status} note={item.entry_note} photos={item.entry_photos} />
              <Side label={c.exit} element={item.element} status={item.exit_status} note={item.exit_note} photos={item.exit_photos} />
            </div>
          </li>
        ))}
      </ul>

      <section className="card calc" aria-labelledby="calc-title">
        <h2 id="calc-title">{c.calc}</h2>
        <p className="alert alert-warn">
          {c.disclaimer} {c.wearRule}
        </p>
        <p className="hint">
          {t.legal.calcScope} {t.legal.deposit}
        </p>
        {imputable.length === 0 && <p>{c.nothing}</p>}
        {imputable.map(({ item, i }) => (
          <label key={i} className="field cost">
            <span>
              {item.element} · {item.room}
            </span>
            <input
              inputMode="decimal"
              aria-label={`${c.cost}: ${item.element}, ${item.room}`}
              placeholder={c.cost}
              value={costs[i] ?? ''}
              onChange={(e) => setCosts({ ...costs, [i]: e.target.value })}
            />
          </label>
        ))}
        <dl aria-live="polite">
          <dt>{c.deposit}</dt>
          <dd>{money(data.deposit_cents, lang)}</dd>
          <dt>{c.deducted}</dt>
          <dd>{money(estimate.deductedCents, lang)}</dd>
          <dt>{c.returned}</dt>
          <dd className="big">{money(estimate.returnedCents, lang)}</dd>
          {estimate.excessCents > 0 && (
            <>
              <dt>{c.excess}</dt>
              <dd>{money(estimate.excessCents, lang)}</dd>
            </>
          )}
        </dl>
      </section>
    </>
  );
}

function Side({
  label,
  element,
  status,
  note,
  photos,
}: {
  label: string;
  element: string;
  status: ElementStatus | null;
  note: string;
  photos: PhotoOut[];
}) {
  const { t } = useI18n();
  return (
    <div>
      <p>
        <b>{label}</b> <StatusTag status={status} />
      </p>
      {photos.length === 0 && <p className="nophoto">{t.compare.noPhoto}</p>}
      {photos.map((photo, i) => (
        <img key={photo.id} src={photo.thumb_url} alt={`${label}: ${fill(t.walk.photoAlt, { n: i + 1, element })}`} />
      ))}
      {note && <p className="note">{note}</p>}
    </div>
  );
}
