import React, { useEffect, useState } from 'react';
import './style.css';

const GOALS = { weight_loss: 'Weight loss', sleep_quality: 'Better sleep', general_health: 'General health' };
const initial = { email: '', password: '', confirm_password: '', age: '', gender: 'prefer_not_to_say', height_cm: '', weight_kg: '', target_area: '', time_available_minutes: '', diet: '', allergies: '', blood_pressure: '', stress_level: 5, home_equipment: '', injuries_or_ailments: '', preference_balance: 50 };
async function api(path, options = {}) {
  const response = await fetch(path, { credentials: 'same-origin', ...options });
  const data = await response.json();
  if (!response.ok) throw new Error(Array.isArray(data.detail) ? data.detail.map(e => `${e.loc.slice(1).join('.')}: ${e.msg}`).join('; ') : data.detail || 'Request failed');
  return data;
}
export default function Registration() {
  const [form, setForm] = useState(initial), [goals, setGoals] = useState([]);
  const [quiz, setQuiz] = useState(null), [answers, setAnswers] = useState({});
  const [consent, setConsent] = useState(false), [safety, setSafety] = useState(false);
  const [busy, setBusy] = useState(false), [error, setError] = useState(''), [user, setUser] = useState(null);
  useEffect(() => { if (location.pathname === '/dashboard') api('/api/auth/me').then(setUser).catch(e => setError(e.message)); }, []);
  function change(e) { setForm({ ...form, [e.target.name]: e.target.value }); }
  function toggleGoal(goal) { setGoals(old => old.includes(goal) ? old.filter(g => g !== goal) : [...old, goal]); setQuiz(null); setAnswers({}); }
  async function getQuestions() {
    setBusy(true); setError(''); setQuiz(null); setAnswers({});
    try { setQuiz(await api('/api/registration/questions', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ goals }) })); }
    catch (e) { setError(e.message); } finally { setBusy(false); }
  }
  async function submit(e) {
    e.preventDefault(); setError('');
    if (form.password !== form.confirm_password) { setError('Passwords do not match'); return; }
    if (!quiz) { setError('Generate and answer your follow-up questions first'); return; }
    setBusy(true);
    const { email, password, confirm_password, ...profile } = form;
    for (const key of ['age', 'height_cm', 'weight_kg', 'time_available_minutes', 'stress_level', 'preference_balance']) profile[key] = Number(profile[key]);
    try {
      const result = await api('/api/auth/register', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ email, password, confirm_password, profile: { ...profile, goals }, quiz_id: quiz.quiz_id, answers, privacy_consent: consent, safety_acknowledged: safety }) });
      setForm(initial); setAnswers({}); window.location.assign(result.redirect_to);
    } catch (e) { setError(e.message); } finally { setBusy(false); }
  }
  const input = (name, label, type = 'text', props = {}) => <label key={name}>{label}<input name={name} type={type} value={form[name]} onChange={change} required maxLength={type === 'text' ? 1000 : undefined} {...props}/></label>;
  if (user) return <main><header><span className="brand">HealthLens</span></header><section className="card"><span className="eyebrow">ACCOUNT CREATED</span><h1>Welcome to your health dashboard.</h1><p>You’re signed in as {user.email}.</p><h2>Your goals</h2><ul>{user.goals.map(g => <li key={g}>{GOALS[g]}</li>)}</ul><p>Your health profile and preferences have been saved. Personalized recommendations will appear here when the recommendation module is connected.</p></section></main>;
  return <main><header><span className="brand">HealthLens</span><span>Health advice you can understand.</span></header><section className="intro"><span className="eyebrow">YOUR HEALTH, EXPLAINED</span><h1>A healthier routine starts with you.</h1><p>Create your account and tell us what matters to you.</p><p>Already registered? <a href="/login">Sign in</a></p></section>
    <form onSubmit={submit} className="card"><fieldset disabled={busy}>
      <legend>1. Create your account</legend><div className="grid">{input('email', 'Email address', 'email', { autoComplete: 'email', maxLength: 254 })}{input('password', 'Password (12–128 characters)', 'password', { minLength: 12, maxLength: 128, autoComplete: 'new-password' })}{input('confirm_password', 'Confirm password', 'password', { minLength: 12, maxLength: 128, autoComplete: 'new-password' })}</div>
    </fieldset><fieldset disabled={busy}><legend>2. Your health profile</legend><p>For adults aged 18 and above. Enter “none” or “unknown” where appropriate. These details help tailor your future recommendations.</p><div className="grid">
      {input('age', 'Age', 'number', { min: 18, max: 120 })}<label>Gender<select name="gender" value={form.gender} onChange={change}><option value="prefer_not_to_say">Prefer not to say</option><option value="female">Female</option><option value="male">Male</option><option value="other">Other</option></select></label>
      {input('height_cm', 'Height (cm)', 'number', { min: 1, max: 300, step: 'any' })}{input('weight_kg', 'Weight (kg)', 'number', { min: 1, max: 700, step: 'any' })}{input('target_area', 'Specific goal or target area', 'text', { maxLength: 500 })}{input('time_available_minutes', 'Time available daily (minutes)', 'number', { min: 0, max: 1440 })}
      {input('diet', 'Diet and dietary preferences')}{input('allergies', 'Food allergies')}{input('blood_pressure', 'Blood pressure (or unknown)', 'text', { maxLength: 100 })}{input('stress_level', 'Stress level (1 = low, 10 = high)', 'number', { min: 1, max: 10 })}{input('home_equipment', 'Home exercise equipment')}{input('injuries_or_ailments', 'Injuries or ailments')}
    </div></fieldset><fieldset disabled={busy}><legend>3. Choose your goals</legend><div className="goals">{Object.entries(GOALS).map(([key, label]) => <label className="check" key={key}><input type="checkbox" checked={goals.includes(key)} onChange={() => toggleGoal(key)}/>{label}</label>)}</div><p>Generate a few questions tailored to your goals. Only the selected goal labels are sent to the self-hosted AI service.</p><button type="button" className="secondary" disabled={!goals.length || busy} onClick={getQuestions}>Generate follow-up questions</button>
    {quiz && <div className="questions"><p>Questions generated. Complete registration within one hour.</p>{quiz.questions.map(q => <label key={q.id}>{q.text}<textarea required maxLength={2000} value={answers[q.id] || ''} onChange={e => setAnswers({ ...answers, [q.id]: e.target.value })}/></label>)}</div>}</fieldset>
    <fieldset disabled={busy}><legend>4. Set your balance</legend><label htmlFor="balance">Recommendation preference: {form.preference_balance}/100</label><input id="balance" name="preference_balance" type="range" min="0" max="100" value={form.preference_balance} onChange={change}/><div className="balance"><span>Closer to my preferences</span><span>Closer to what is best for my health</span></div></fieldset>
    <fieldset disabled={busy}><legend>5. Review and agree</legend><details><summary>Read privacy and consent notice</summary><p>This prototype stores your email, a password hash, health profile, goals, quiz answers, preferences and agreement timestamps to support personalized health and lifestyle recommendations. Only your selected goal labels are sent to the locally hosted AI to generate onboarding questions. No recommendations are generated during registration. Contact the project team to request access, correction, deletion or withdrawal of consent while those account controls are being developed. This notice is a prototype and must be reviewed before a public launch.</p></details><label className="check"><input type="checkbox" required checked={consent} onChange={e => setConsent(e.target.checked)}/>I have read the privacy notice and consent to this use of my data.</label><details><summary>Read safety disclaimer</summary><p>HealthLens offers general lifestyle information. It does not diagnose conditions or replace professional medical advice. Consult a qualified healthcare professional about health concerns and exercise limitations.</p></details><label className="check"><input type="checkbox" required checked={safety} onChange={e => setSafety(e.target.checked)}/>I have read and acknowledge the safety disclaimer.</label></fieldset>
    {error && <div className="error" role="alert">{error}</div>}<p role="status" aria-live="polite">{busy ? 'Working… Please wait.' : ''}</p><button disabled={busy || !quiz || !goals.length} type="submit">{busy ? 'Please wait…' : 'Create my HealthLens account'}</button>
    </form></main>;
}

