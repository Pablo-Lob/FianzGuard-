import { useEffect, useRef, useState } from 'react';
import { Navigate, useNavigate } from 'react-router';
import { useDemoAccounts, useSession } from '../app/context.tsx';
import { ErrorNote, Loading } from '../ui/components.tsx';

export function DemoEntry() {
  const { api } = useSession();
  const demo = useDemoAccounts();
  const navigate = useNavigate();
  const [error, setError] = useState<unknown>(null);
  const started = useRef(false);
  const tenant = demo.accounts.find((a) => a.role === 'INQUILINO');

  useEffect(() => {
    if (!tenant || started.current) return;
    started.current = true;
    demo.enter(tenant.email).then(() => navigate('/viviendas', { replace: true }), setError);
  }, [tenant, demo, navigate]);

  if (api.mode !== 'demo') return <Navigate to="/" replace />;
  return error ? <ErrorNote error={error} /> : <Loading />;
}
