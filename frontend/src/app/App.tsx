import { useState } from 'react';
import { HashRouter, Link, Navigate, Outlet, Route, Routes, useLocation, useNavigate } from 'react-router';
import type { Api } from '../api/Api.ts';
import { I18nProvider, useI18n } from '../i18n/index.tsx';
import { DemoEntry } from '../pages/DemoEntry.tsx';
import { Comparison } from '../pages/Comparison.tsx';
import { History } from '../pages/History.tsx';
import { Invitation } from '../pages/Invitation.tsx';
import { Landing } from '../pages/Landing.tsx';
import { Legal } from '../pages/Legal.tsx';
import { Login } from '../pages/Login.tsx';
import { Properties } from '../pages/Properties.tsx';
import { Property } from '../pages/Property.tsx';
import { Report } from '../pages/Report.tsx';
import { Sign } from '../pages/Sign.tsx';
import { Verify } from '../pages/Verify.tsx';
import { Walkthrough } from '../pages/Walkthrough.tsx';
import { ErrorNote, Loading } from '../ui/components.tsx';
import { SessionProvider, useDemoAccounts, useSession } from './context.tsx';

function Header({ onSwitch }: { onSwitch: () => void }) {
  const { t, lang, setLang } = useI18n();
  const { api, user, logout } = useSession();
  const navigate = useNavigate();
  const demo = useDemoAccounts();
  const [error, setError] = useState<unknown>(null);

  return (
    <header className="top">
      <a
        className="skip"
        href="#contenido"
        onClick={(e) => {
          e.preventDefault();
          document.getElementById('contenido')?.focus();
        }}
      >
        {t.common.skip}
      </a>
      <div className="top-row">
        <Link to="/" className="brand">
          Fianza<b>Guard</b>
        </Link>
        <nav>
          {user ? (
            <>
              <Link to="/viviendas">{t.nav.properties}</Link>
              <button
                type="button"
                className="link"
                onClick={() => {
                  logout();
                  void navigate('/');
                }}
              >
                {t.nav.logout}
              </button>
            </>
          ) : (
            <Link to="/entrar">{t.nav.login}</Link>
          )}
          <button
            type="button"
            className="link"
            lang={lang === 'es' ? 'en' : 'es'}
            onClick={() => setLang(lang === 'es' ? 'en' : 'es')}
          >
            {lang === 'es' ? 'EN' : 'ES'}
          </button>
        </nav>
      </div>
      {api.mode === 'demo' && (
        <div className="demo-bar">
          <span>{t.nav.demo}</span>
          <label>
            {t.nav.viewAs}{' '}
            <select
              value={demo.accounts.find((a) => a.email === user?.email)?.email ?? ''}
              onChange={(e) => {
                demo.enter(e.target.value).then(onSwitch, setError);
              }}
            >
              <option value="" disabled>
                —
              </option>
              {demo.accounts.map((a) => (
                <option key={a.email} value={a.email}>
                  {a.role === 'INQUILINO' ? t.nav.tenant : t.nav.landlord}
                </option>
              ))}
            </select>
          </label>
          <button
            type="button"
            className="link"
            onClick={() => {
              api.demoReset?.().then(() => {
                logout();
                onSwitch();
                void navigate('/');
              }, setError);
            }}
          >
            {t.nav.reset}
          </button>
          <ErrorNote error={error} />
        </div>
      )}
    </header>
  );
}

function Layout() {
  const { t } = useI18n();
  const [epoch, setEpoch] = useState(0);
  return (
    <>
      <Header onSwitch={() => setEpoch((n) => n + 1)} />
      <main id="contenido" tabIndex={-1}>
        <Outlet key={epoch} />
      </main>
      <footer className="foot">
        {t.common.notLegal} <Link to="/privacidad">{t.legal.link}</Link>
      </footer>
    </>
  );
}

function Private() {
  const { user } = useSession();
  const location = useLocation();
  if (user === undefined) return <Loading />;
  if (!user) return <Navigate to="/entrar" replace state={{ from: location.pathname }} />;
  return <Outlet key={user.id} />;
}

export function AppRoutes() {
  return (
    <Routes>
      <Route element={<Layout />}>
        <Route index element={<Landing />} />
        <Route path="entrar" element={<Login />} />
        <Route path="demo" element={<DemoEntry />} />
        <Route path="privacidad" element={<Legal />} />
        <Route path="verify/:id?" element={<Verify />} />
        <Route path="invitacion/:token" element={<Invitation />} />
        <Route path="invite/:token" element={<Invitation />} />
        <Route element={<Private />}>
          <Route path="viviendas" element={<Properties />} />
          <Route path="viviendas/:id" element={<Property />} />
          <Route path="inspecciones/:id" element={<Walkthrough />} />
          <Route path="inspecciones/:id/firma" element={<Sign />} />
          <Route path="inspecciones/:id/comparativa" element={<Comparison />} />
          <Route path="inspecciones/:id/historial" element={<History />} />
          <Route path="informe/:id" element={<Report />} />
        </Route>
        <Route path="*" element={<Navigate to="/" replace />} />
      </Route>
    </Routes>
  );
}

export function App({ api }: { api: Api }) {
  return (
    <I18nProvider>
      <SessionProvider api={api}>
        <HashRouter>
          <AppRoutes />
        </HashRouter>
      </SessionProvider>
    </I18nProvider>
  );
}
