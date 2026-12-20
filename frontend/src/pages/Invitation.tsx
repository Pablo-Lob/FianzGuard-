import { useState } from 'react';
import { Link, useLocation, useNavigate, useParams } from 'react-router';
import { useApi, useLoad, useSession } from '../app/context.tsx';
import { fill, useI18n } from '../i18n/index.tsx';
import { ErrorNote, Loading } from '../ui/components.tsx';

export function Invitation() {
  const { token = '' } = useParams();
  const { t } = useI18n();
  const api = useApi();
  const { user } = useSession();
  const navigate = useNavigate();
  const location = useLocation();
  const preview = useLoad(() => api.previewInvitation(token), token);
  const [error, setError] = useState<unknown>(null);

  if (!preview.data) return <Loading error={preview.error} />;

  return (
    <section className="narrow card">
      <h1>{t.invite.title}</h1>
      <p className="lead">
        {fill(t.invite.text, {
          name: preview.data.inviter_name,
          ref: preview.data.property_reference,
          role: t.role[preview.data.role].toLowerCase(),
        })}
      </p>
      {user ? (
        <button
          type="button"
          className="btn btn-primary"
          onClick={() => {
            api.acceptInvitation(token).then((p) => navigate(`/viviendas/${p.id}`), setError);
          }}
        >
          {t.invite.accept}
        </button>
      ) : (
        <>
          <p>{t.invite.needLogin}</p>
          <Link className="btn btn-primary" to="/entrar" state={{ from: location.pathname }}>
            {t.nav.login}
          </Link>
        </>
      )}
      <ErrorNote error={error} />
    </section>
  );
}
