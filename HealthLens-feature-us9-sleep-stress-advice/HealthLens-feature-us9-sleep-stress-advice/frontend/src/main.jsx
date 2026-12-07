import React, { lazy, Suspense, useEffect, useState } from 'react';
import { createRoot } from 'react-dom/client';
import Registration from './Registration.jsx';
import Profile from './Profile.jsx';
const Wellbeing = lazy(() => import('./Wellbeing.jsx'));
const Articles = lazy(() => import('./Articles.jsx'));
const Dietary = lazy(() => import('./Dietary.jsx'));
const Analytics = lazy(() => import('./Analytics.jsx'));
import './style.css';

async function api(path, body) {
  const response = await fetch(path, { credentials: 'same-origin', ...(body === undefined ? {} : {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
  }) });
  let data;
  try { data = await response.json(); } catch { throw new Error('The server is unavailable. Please try again.'); }
  if (!response.ok) {
    const error = new Error(Array.isArray(data.detail) ? data.detail.map(e => e.msg).join('; ') : data.detail || 'Request failed');
    error.status = response.status; throw error;
  }
  return data;
}
const labels = { weight_loss: 'Weight loss', sleep_quality: 'Better sleep', general_health: 'General health' };
function App() {
  const path = location.pathname;
  const [email, setEmail] = useState(''), [password, setPassword] = useState(''), [confirm, setConfirm] = useState('');
  const [remember, setRemember] = useState(false), [busy, setBusy] = useState(false);
  const [error, setError] = useState(''), [message, setMessage] = useState('');
  const [user, setUser] = useState(null), [checking, setChecking] = useState(['/login', '/dashboard', '/admin', '/profile', '/analytics', '/dietary', '/articles', '/wellbeing'].includes(path));
  const [adminMessage, setAdminMessage] = useState('');
  const [token] = useState(() => new URLSearchParams(location.hash.slice(1)).get('token') || '');
  useEffect(() => {
    if (path === '/reset-password') history.replaceState(null, '', '/reset-password');
    if (!['/login', '/dashboard', '/admin', '/profile', '/analytics', '/dietary', '/articles', '/wellbeing'].includes(path)) return;
    let active = true;
    api('/api/auth/me').then(async account => {
      if (!active) return;
      if (path === '/login') { location.replace(account.role === 'admin' ? '/admin' : '/dashboard'); return; }
      if (path === '/admin') {
        const overview = await api('/api/admin/overview');
        if (active) setAdminMessage(overview.message);
      }
      if (active) setUser(account);
    }).catch(e => {
      if (!active) return;
      if (path !== '/login' && e.status === 401) location.replace('/login');
      else if (e.status !== 401) setError(e.message);
    }).finally(() => { if (active) setChecking(false); });
    return () => { active = false; };
  }, [path]);
  useEffect(() => {
    if (!['/dashboard', '/admin', '/profile', '/analytics', '/dietary', '/articles', '/wellbeing'].includes(path)) return;
    let active = true;
    function leaveDashboard() {
      setUser(null); setAdminMessage('');
      location.replace('/login?logged_out=1');
    }
    async function revalidate() {
      if (document.visibilityState === 'hidden') return;
      try { await api('/api/auth/me'); }
      catch (e) {
        if (active && (e.status === 401 || e.status === 403)) {
          setUser(null); setAdminMessage(''); location.replace('/login');
        }
      }
    }
    // Recheck when returning to an older tab or history-cached dashboard.
    function restored(e) { if (e.persisted) { setUser(null); setChecking(true); location.reload(); } }
    const channel = typeof BroadcastChannel === 'function' ? new BroadcastChannel('healthlens-auth') : null;
    if (channel) channel.onmessage = e => { if (e.data === 'signed-out') leaveDashboard(); };
    window.addEventListener('focus', revalidate);
    document.addEventListener('visibilitychange', revalidate);
    window.addEventListener('pageshow', restored);
    return () => {
      active = false; channel?.close();
      window.removeEventListener('focus', revalidate);
      document.removeEventListener('visibilitychange', revalidate);
      window.removeEventListener('pageshow', restored);
    };
  }, [path]);
  async function submit(e) {
    e.preventDefault(); setError(''); setMessage(''); setBusy(true);
    try {
      if (path === '/forgot-password') {
        const result = await api('/api/auth/forgot-password', { email }); setMessage(result.message);
      } else if (path === '/reset-password') {
        if (password !== confirm) throw new Error('Passwords do not match');
        const result = await api('/api/auth/reset-password', { token, password, confirm_password: confirm });
        setMessage(result.message); setPassword(''); setConfirm('');
      } else {
        const result = await api('/api/auth/login', { email, password, remember_me: remember });
        setPassword(''); location.assign(result.redirect_to);
      }
    } catch (e) { setError(e.message); setPassword(''); setConfirm(''); }
    finally { setBusy(false); }
  }
  async function logout() {
    if (busy || !window.confirm('Sign out of HealthLens?')) return;
    setBusy(true); setError('');
    try {
      await api('/api/auth/logout', {});
      // No credentials/health data are stored in localStorage by this application.
      setUser(null); setAdminMessage(''); setPassword(''); setConfirm('');
      if (typeof BroadcastChannel === 'function') {
        const channel = new BroadcastChannel('healthlens-auth');
        channel.postMessage('signed-out'); channel.close();
      }
      location.replace('/login?logged_out=1');
    } catch (e) {
      // Never claim logout succeeded if server-side revocation failed.
      setError('Could not sign out. Please check your connection and try again.'); setBusy(false);
    }
  }
  if (path === '/' || path === '/register') return <Registration/>;
  const profileLink = <a className="profile-link" href="/profile" aria-label="View Profile" title="View Profile"><svg viewBox="0 0 32 32" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true"><circle cx="16" cy="16" r="14"/><circle cx="16" cy="12" r="4"/><path d="M8 25c0-8 16-8 16 0"/></svg><span>View Profile</span></a>;
  const header = <header><a className="brand" href="/">HealthLens</a><nav className="profile-navigation" aria-label="Account navigation">{user ? <><a href="/analytics">Analytics</a><a href="/dietary">Dietary Recommendations</a><a href="/articles">Health Articles</a><a href="/wellbeing">Sleep &amp; Stress</a>{profileLink}</> : <a href="/register">Create account</a>}</nav></header>;
  if (checking) return <main>{header}<p role="status">Checking your session…</p></main>;
  if (path === '/wellbeing') return <main>{header}{user ? <><Suspense fallback={<p role="status">Loading wellbeing…</p>}><Wellbeing home={user.role === 'admin' ? '/admin' : '/dashboard'}/></Suspense><p><button onClick={logout} disabled={busy}>Sign out</button></p>{error && <p className="error" role="alert">{error}</p>}</> : <section className="card">{error && <p className="error" role="alert">{error}</p>}<a href="/login">Sign in</a></section>}</main>;
  if (path === '/articles') return <main>{header}{user ? <><Suspense fallback={<p role="status">Loading articles…</p>}><Articles home={user.role === 'admin' ? '/admin' : '/dashboard'}/></Suspense><p><button onClick={logout} disabled={busy}>Sign out</button></p>{error && <p className="error" role="alert">{error}</p>}</> : <section className="card">{error && <p className="error" role="alert">{error}</p>}<a href="/login">Sign in</a></section>}</main>;
  if (path === '/dietary') return <main>{header}{user ? <><Suspense fallback={<p role="status">Loading meal planning…</p>}><Dietary home={user.role === 'admin' ? '/admin' : '/dashboard'}/></Suspense><p><button onClick={logout} disabled={busy}>Sign out</button></p>{error && <p className="error" role="alert">{error}</p>}</> : <section className="card">{error && <p className="error" role="alert">{error}</p>}<a href="/login">Sign in</a></section>}</main>;
  if (path === '/analytics') return <main>{header}{user ? <><Suspense fallback={<p role="status">Loading charts…</p>}><Analytics home={user.role === 'admin' ? '/admin' : '/dashboard'}/></Suspense><p><button onClick={logout} disabled={busy}>Sign out</button></p>{error && <p className="error" role="alert">{error}</p>}</> : <section className="card">{error && <p className="error" role="alert">{error}</p>}<a href="/login">Sign in</a></section>}</main>;
  if (path === '/profile') return <main>{header}{user ? <><Profile home={user.role === 'admin' ? '/admin' : '/dashboard'}/><p><button onClick={logout} disabled={busy}>Sign out</button></p>{error && <p className="error" role="alert">{error}</p>}</> : <section className="card">{error && <p className="error" role="alert">{error}</p>}<a href="/login">Sign in</a></section>}</main>;
  if (path === '/dashboard' || path === '/admin') return <main>{header}<section className="card">
    {error && <p className="error" role="alert">{error}</p>}
    {user && <><span className="eyebrow">SIGNED IN</span><h1>{path === '/admin' ? 'Admin control panel' : 'Your health dashboard'}</h1><p>Signed in as {user.email}</p>
      {path === '/admin' ? <p>{adminMessage}</p> : <><h2>Your goals</h2><ul>{user.goals.map(g => <li key={g}>{labels[g] || g}</li>)}</ul><p>Your saved profile is ready. The recommendation module will be connected separately.</p></>}
      <button onClick={logout} disabled={busy}>{busy ? 'Signing out…' : 'Sign out'}</button></>}
    {!user && !error && <a href="/login">Sign in</a>}
  </section></main>;
  if (!['/login', '/forgot-password', '/reset-password'].includes(path)) return <main>{header}<h1>Page not found</h1><a href="/login">Go to sign in</a></main>;
  const forgot = path === '/forgot-password', reset = path === '/reset-password';
  return <main>{header}<section className="intro"><span className="eyebrow">WELCOME TO HEALTHLENS</span><h1>{forgot ? 'Forgot your password?' : reset ? 'Choose a new password' : 'Welcome back.'}</h1><p>{forgot ? 'Enter your account email to request a reset link.' : reset ? 'Use a password with 12–128 characters.' : 'Sign in to continue your health journey.'}</p></section>
    <form className="card auth-card" onSubmit={submit}><fieldset disabled={busy}>
      {!reset && <label>Email address<input type="email" maxLength={254} autoComplete="email" value={email} required onChange={e => setEmail(e.target.value)}/></label>}
      {!forgot && <label>Password<input type="password" autoComplete={reset ? 'new-password' : 'current-password'} minLength={reset ? 12 : 1} maxLength={128} value={password} required onChange={e => setPassword(e.target.value)}/></label>}
      {reset && <label>Confirm password<input type="password" autoComplete="new-password" minLength={12} maxLength={128} value={confirm} required onChange={e => setConfirm(e.target.value)}/></label>}
      {!forgot && !reset && <><label className="check"><input type="checkbox" checked={remember} onChange={e => setRemember(e.target.checked)}/>Remember me for 30 days</label><a href="/forgot-password">Forgot password?</a></>}
    </fieldset>
    {error && <p className="error" role="alert">{error}</p>}
    {reset && !token && <p role="alert">This link is missing its reset token. Request a new link.</p>}
    {message && <p role="status">{message}</p>}
    {path === '/login' && new URLSearchParams(location.search).has('password_changed') && <p role="status">Password updated. Please sign in with your new password.</p>}
    {path === '/login' && new URLSearchParams(location.search).has('logged_out') && <p role="status">You have been successfully logged out.</p>}
    <button disabled={busy || (reset && !token)}>{busy ? 'Please wait…' : forgot ? 'Send reset link' : reset ? 'Update password' : 'Sign in'}</button>
    <p>{forgot || reset ? <a href="/login">Back to sign in</a> : <>New to HealthLens? <a href="/register">Create an account</a></>}</p>
  </form></main>;
}
createRoot(document.getElementById('root')).render(<App/>);
