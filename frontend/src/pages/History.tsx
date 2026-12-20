import { Link, useParams } from 'react-router';
import type { EventType } from '../domain/chain.ts';
import { useApi, useLoad } from '../app/context.tsx';
import { useI18n } from '../i18n/index.tsx';
import { Hash, Loading } from '../ui/components.tsx';
import { dateTime } from '../ui/format.ts';

export function History() {
  const { id = '' } = useParams();
  const { t, lang } = useI18n();
  const api = useApi();
  const events = useLoad(() => api.events(id), id);

  if (!events.data) return <Loading error={events.error} retry={events.reload} />;

  return (
    <section className="narrow">
      <p>
        <Link to="/viviendas">← {t.nav.properties}</Link>
      </p>
      <h1>{t.history.title}</h1>
      <p className="muted">{t.history.intro}</p>
      <ol className="timeline" reversed>
        {[...events.data].reverse().map((e) => (
          <li key={e.seq} value={e.seq}>
            <p>
              <span className="seq">#{e.seq}</span> <b>{t.event[e.type as EventType] ?? e.type}</b>
            </p>
            <p className="muted">
              {dateTime(e.at, lang)}
              {e.actor_role && ` · ${t.role[e.actor_role]}`}
            </p>
            <p>
              <Hash value={e.hash} short /> <span className="muted">← {t.history.previous}</span>{' '}
              <Hash value={e.prev_hash} short />
            </p>
          </li>
        ))}
      </ol>
    </section>
  );
}
