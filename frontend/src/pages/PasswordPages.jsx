import { useEffect, useState } from 'react';
import { Link, Navigate } from 'react-router-dom';
import { useLang } from '@/context/LanguageContext';
import { useAuth } from '@/context/AuthContext';
import { passwordCopy } from '@/i18n/passwords';
import { GHOSTEL_MOBILE_API_URL } from '@/lib/constants';
import api, { formatApiError } from '@/lib/api';
import BrandLogo from '@/components/BrandLogo';

export function ForgotPassword() { return <PasswordForm mode="forgot" />; }
export function ResetPassword() { return <PasswordForm mode="reset" />; }
export function ChangePassword() { return <PasswordForm mode="change" />; }

function PasswordForm({ mode }) {
  const { lang } = useLang();
  const copy = passwordCopy[lang] || passwordCopy.en;
  const { user, loading, logout } = useAuth();
  // Fragment tokens never reach the web server, query logs or referrer headers.
  const [token, setToken] = useState(() => mode === 'reset' ? new URLSearchParams(window.location.hash.slice(1)).get('token') || '' : '');
  const [email, setEmail] = useState('');
  const [current, setCurrent] = useState('');
  const [password, setPassword] = useState('');
  const [confirm, setConfirm] = useState('');
  const [totp, setTotp] = useState('');
  const [needsTotp, setNeedsTotp] = useState(false);
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState(false);
  const [error, setError] = useState('');
  useEffect(() => {
    if (mode === 'reset') window.history.replaceState(window.history.state, '', window.location.pathname);
  }, [mode]);
  const forgot = mode === 'forgot';
  const submit = async event => {
    event.preventDefault();
    setError('');
    if (!forgot && password !== confirm) { setError(copy.mismatch); return; }
    if (!forgot && (password.length < 8 || new TextEncoder().encode(password).length > 72)) { setError(copy.length); return; }
    setBusy(true);
    try {
      let data;
      if (mode === 'change') {
        ({ data } = await api.post('/auth/change-password', { current_password: current, new_password: password, totp_code: totp || null }));
      } else {
        const path = forgot ? 'request-password-reset' : 'reset-password';
        const response = await fetch(`${GHOSTEL_MOBILE_API_URL.replace(/\/$/, '')}/api/auth/${path}`, {
          method: 'POST', headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(forgot ? { email: email.trim().toLowerCase() } : { token, new_password: password, totp_code: totp || null }),
          referrerPolicy: 'no-referrer',
        });
        data = await response.json();
        if (!response.ok) throw Object.assign(new Error(copy.failed), { response: { data } });
      }
      if (data.requires_2fa) { setNeedsTotp(true); return; }
      if (mode === 'change') await logout();
      setToken(''); setCurrent(''); setPassword(''); setConfirm(''); setTotp(''); setDone(true);
    } catch (e) { setError(formatApiError(e) || copy.failed); }
    finally { setBusy(false); }
  };
  if (mode === 'change' && !done) {
    if (loading) return <div className="min-h-screen grid place-items-center text-white">…</div>;
    if (!user) return <Navigate to="/login" replace />;
  }
  const field = (name, label, value, setter, type = 'password') => <div key={name}>
    <label htmlFor={name} className="text-sm text-zinc-300">{label}</label>
    <input id={name} name={name} type={type} required value={value} onChange={e => setter(e.target.value)}
      disabled={busy} minLength={type === 'password' && name !== 'current_password' ? 8 : undefined}
      autoComplete={type === 'email' ? 'email' : name === 'current_password' ? 'current-password' : 'new-password'}
      className="mt-2 w-full bg-[#0a0e14] border border-white/15 text-white h-12 rounded-lg px-3 focus:outline-none focus:ring-2 focus:ring-cyan-400" />
  </div>;
  const invalid = mode === 'reset' && !/^[A-Za-z0-9_-]{43}$/.test(token) && !done;
  return <main className="min-h-screen grid place-items-center bg-[#0a0e14] p-6 text-white">
    <section className="w-full max-w-md surface rounded-2xl p-8 shadow-2xl">
      <Link to={mode === 'change' && !done ? '/account' : '/login'} className="text-sm text-cyan-300">← {mode === 'change' && !done ? (lang === 'pl' ? 'Moje konto' : 'Account') : copy.back}</Link>
      <BrandLogo className="h-16 w-16 mx-auto mt-6 mb-4" />
      <h1 className="text-2xl font-bold text-center">{forgot ? copy.recover : mode === 'reset' ? copy.set : copy.change}</h1>
      <p className="text-sm text-zinc-400 mt-4 mb-6 leading-6" role={done ? 'status' : undefined}>
        {done ? (forgot ? copy.sent : copy.success) : invalid ? copy.expired : forgot ? copy.intro : mode === 'reset' ? copy.resetHint : copy.hint}
      </p>
      {invalid && <Link className="text-cyan-300" to="/forgot-password">{copy.send}</Link>}
      {!done && !invalid && <form onSubmit={submit} className="space-y-5">
        {forgot ? field('email', copy.email, email, setEmail, 'email') : <>
          {mode === 'change' && field('current_password', copy.current, current, setCurrent)}
          {field('new_password', copy.new, password, setPassword)}
          {field('confirm_password', copy.confirm, confirm, setConfirm)}
          {needsTotp && <div><label htmlFor="totp" className="text-sm text-zinc-300">{copy.totp}</label>
            <input id="totp" autoComplete="one-time-code" inputMode="numeric" pattern="[0-9]{6}" maxLength={6} required value={totp}
              onChange={e => setTotp(e.target.value.replace(/\D/g, ''))} className="mt-2 w-full bg-[#0a0e14] border border-white/15 h-12 rounded-lg px-3" />
          </div>}
        </>}
        {error && <p role="alert" className="text-red-300 text-sm">{error}</p>}
        <button type="submit" disabled={busy} className="w-full h-12 btn-cyan rounded-full disabled:opacity-50">{busy ? '…' : forgot ? copy.send : mode === 'reset' ? copy.set : copy.change}</button>
      </form>}
      {done && <Link className="inline-block mt-4 text-cyan-300" to="/login">{copy.back}</Link>}
    </section>
  </main>;
}
