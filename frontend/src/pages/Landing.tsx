import { useEffect, useState } from 'react';
import { Link, useNavigate } from 'react-router';
import { useDemoAccounts, useSession } from '../app/context.tsx';
import { useI18n } from '../i18n/index.tsx';
import { ErrorNote, Stamp } from '../ui/components.tsx';

export function Landing() {
  const { t } = useI18n();
  const { api } = useSession();
  const demo = useDemoAccounts();
  const navigate = useNavigate();
  const [error, setError] = useState<unknown>(null);
  const l = t.landing;
  const external = api.mode === 'http';

  useEffect(() => {
    if (external) window.location.replace(new URL('bienvenida/index.html', window.location.href).href);
  }, [external]);

  const openDemo = () => {
    const tenant = demo.accounts.find((a) => a.role === 'INQUILINO');
    if (tenant) demo.enter(tenant.email).then(() => navigate('/viviendas'), setError);
  };

  if (external) return null;

  return (
    <>
      <section className="hero">
        <div>
          <p className="eyebrow">{l.eyebrow}</p>
          <h1>{l.title}</h1>
          <p className="lead">{l.lead}</p>
          <div className="actions">
            {api.mode === 'demo' && (
              <button type="button" className="btn btn-primary" onClick={openDemo} disabled={!demo.accounts.length}>
                {l.demo}
              </button>
            )}
            <Link className={api.mode === 'demo' ? 'btn' : 'btn btn-primary'} to="/entrar">
              {l.start}
            </Link>
            <Link className="link" to="/verify">
              {l.verify}
            </Link>
          </div>
          <ErrorNote error={error} />
        </div>
        <div className="hero-art" aria-hidden="true">
          <ol className="chain-art">
            <li>
              <span>#40</span> 3fa9…c21e
            </li>
            <li>
              <span>#41</span> 8b07…19d4
            </li>
            <li>
              <span>#42</span> e65c…a870
            </li>
          </ol>
          <Stamp label={l.stamp} />
        </div>
      </section>
      <ol className="steps">
        <li>
          <h2>{l.step1}</h2>
          <p>{l.step1Text}</p>
        </li>
        <li>
          <h2>{l.step2}</h2>
          <p>{l.step2Text}</p>
        </li>
        <li>
          <h2>{l.step3}</h2>
          <p>{l.step3Text}</p>
        </li>
      </ol>
    </>
  );
}
