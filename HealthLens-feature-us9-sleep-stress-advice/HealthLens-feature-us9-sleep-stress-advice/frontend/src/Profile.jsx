import React, { useEffect, useRef, useState } from 'react';
import './profile.css';
const goals = { weight_loss: 'Weight loss', sleep_quality: 'Better sleep', general_health: 'General health' };
const gender = { male: 'Male', female: 'Female', other: 'Other', prefer_not_to_say: 'Prefer not to say' };
const present = value => value === null || value === undefined || value === '' ? 'Not provided' : String(value);
function date(value) { return value ? new Date(value * 1000).toLocaleString() : 'Not provided'; }
function Details({ items }) {
  return <dl className="profile-details">{items.map(([key, value]) => <div key={key}><dt>{key}</dt><dd>{present(value)}</dd></div>)}</dl>;
}
export default function Profile({ home }) {
  const [profile, setProfile] = useState(null), [error, setError] = useState(''), [message, setMessage] = useState('');
  const [uploading, setUploading] = useState(false), [version, setVersion] = useState(0), [file, setFile] = useState(null);
  const [editing, setEditing] = useState(false), [confirming, setConfirming] = useState(false), [saving, setSaving] = useState(false);
  const [draft, setDraft] = useState({ name: '', phone: '', address: '' }), [currentPassword, setCurrentPassword] = useState('');
  const [changingPassword, setChangingPassword] = useState(false), [newPassword, setNewPassword] = useState(''), [confirmPassword, setConfirmPassword] = useState('');
  const mounted = useRef(true), input = useRef(null);
  useEffect(() => {
    mounted.current = true;
    fetch('/api/profile', { credentials: 'same-origin', cache: 'no-store' }).then(async response => {
      if (response.status === 401) { location.replace('/login'); return; }
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || 'Unable to load your profile');
      if (mounted.current) setProfile(data);
    }).catch(e => { if (mounted.current) setError(e.message); });
    return () => { mounted.current = false; };
  }, []);
  async function upload(e) {
    e.preventDefault(); setMessage(''); setError('');
    if (!file) { setError('Choose a PNG or JPEG image first.'); return; }
    if (!['image/png', 'image/jpeg'].includes(file.type)) { setError('Only PNG and JPEG pictures are supported.'); return; }
    if (file.size > 2 * 1024 * 1024) { setError('Choose an image 2 MB or smaller.'); return; }
    setUploading(true);
    try {
      const response = await fetch('/api/profile/avatar', { method: 'PUT', credentials: 'same-origin', headers: { 'Content-Type': file.type }, body: file });
      if (response.status === 401) { location.replace('/login'); return; }
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || 'Unable to upload your profile picture');
      if (!mounted.current) return;
      setProfile(old => ({ ...old, has_avatar: true })); setVersion(Date.now()); setMessage(data.message);
      setFile(null); if (input.current) input.current.value = '';
    } catch (e) { if (mounted.current) setError(e.message); }
    finally { if (mounted.current) setUploading(false); }
  }
  function startEditing() {
    setDraft({ name: profile.account.name || '', phone: profile.account.phone || '', address: profile.account.address || '' });
    setCurrentPassword(''); setConfirming(false); setChangingPassword(false); setEditing(true); setError(''); setMessage('');
  }
  function cancelEdits() {
    setEditing(false); setConfirming(false); setDraft({ name: '', phone: '', address: '' }); setCurrentPassword(''); setError('');
  }
  function reviewChanges(e) {
    e.preventDefault(); setError('');
    const phone = draft.phone.trim();
    const digits = phone.replace(/\D/g, '').length;
    if (phone && (!/^[+0-9() .-]+$/.test(phone) || digits < 7 || digits > 20)) {
      setError('Enter a valid phone number with 7–20 digits, or leave it blank.'); return;
    }
    setConfirming(true); setCurrentPassword('');
  }
  async function saveDetails(e) {
    e.preventDefault(); setSaving(true); setError('');
    try {
      const response = await fetch('/api/profile', { method: 'PUT', credentials: 'same-origin', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ ...draft, current_password: currentPassword }) });
      if (response.status === 401) { location.replace('/login'); return; }
      const data = await response.json();
      if (!response.ok) throw new Error(Array.isArray(data.detail) ? data.detail.map(e => e.msg).join('; ') : data.detail || 'Unable to save profile');
      if (!mounted.current) return;
      setProfile(data.profile); setEditing(false); setConfirming(false); setMessage(data.message);
    } catch (e) { if (mounted.current) setError(e.message); }
    finally { if (mounted.current) { setCurrentPassword(''); setSaving(false); } }
  }
  async function updatePassword(e) {
    e.preventDefault(); setError(''); setMessage('');
    if (newPassword !== confirmPassword) { setError('Passwords do not match'); return; }
    setSaving(true);
    try {
      const response = await fetch('/api/auth/change-password', { method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ current_password: currentPassword, new_password: newPassword, confirm_password: confirmPassword }) });
      if (response.status === 401) { location.replace('/login'); return; }
      const data = await response.json();
      if (!response.ok) throw new Error(Array.isArray(data.detail) ? data.detail.map(e => e.msg).join('; ') : data.detail || 'Unable to update password');
      if (typeof BroadcastChannel === 'function') {
        const channel = new BroadcastChannel('healthlens-auth'); channel.postMessage('signed-out'); channel.close();
      }
      location.replace('/login?password_changed=1');
    } catch (e) { if (mounted.current) setError(e.message); }
    finally { if (mounted.current) { setCurrentPassword(''); setNewPassword(''); setConfirmPassword(''); setSaving(false); } }
  }
  const account = profile?.account, health = profile?.health;
  return <section className="card profile-card"><span className="eyebrow">YOUR ACCOUNT</span><h1>My profile</h1><p>Review the details saved to your HealthLens account.</p>
    {error && <p className="error" role="alert">{error}</p>}
    {!profile && !error && <p role="status">Loading your profile…</p>}
    {profile && <>
      <div className="avatar-section">
        {profile.has_avatar ? <img className="profile-avatar" src={'/api/profile/avatar?v=' + version} alt="Your profile picture"/> : <span className="profile-avatar avatar-placeholder" aria-label="No profile picture">👤</span>}
        <form onSubmit={upload}><label htmlFor="avatar-file">Upload Profile Picture</label><input id="avatar-file" ref={input} type="file" accept="image/png,image/jpeg" disabled={uploading || editing || changingPassword} onChange={e => { setFile(e.target.files?.[0] || null); setError(''); setMessage(''); }}/><p>PNG or JPEG, up to 2 MB. Images are resized and metadata is removed.</p><button disabled={uploading || !file || editing || changingPassword}>{uploading ? 'Uploading…' : 'Upload picture'}</button></form>
      </div>
      {message && <p role="status">{message}</p>}
      <div className="profile-edit-heading"><h2>Personal and contact details</h2>{!editing && !changingPassword && <button type="button" className="secondary" onClick={startEditing} disabled={uploading}><span aria-hidden="true">✎ </span>Edit Profile</button>}</div>
      {!editing ? <Details items={[
        ['Name', account.name], ['Email address', account.email], ['Phone number', account.phone], ['Address', account.address],
      ]}/> : <>
        {!confirming ? <form onSubmit={reviewChanges} className="profile-edit-form"><fieldset disabled={saving}>
          <label>Name<input maxLength={100} autoComplete="name" value={draft.name} onChange={e => setDraft({ ...draft, name: e.target.value })}/></label>
          <label>Phone number<input type="tel" maxLength={30} autoComplete="tel" value={draft.phone} onChange={e => setDraft({ ...draft, phone: e.target.value })}/></label>
          <label>Address<textarea maxLength={500} autoComplete="street-address" value={draft.address} onChange={e => setDraft({ ...draft, address: e.target.value })}/></label>
          <p>Email address: {account.email}. Email changes require a separate verification flow.</p>
          <div className="profile-actions"><button>Save Changes</button><button type="button" className="secondary" onClick={cancelEdits}>Cancel Edits</button></div>
        </fieldset></form> : <form onSubmit={saveDetails} className="profile-edit-form"><fieldset disabled={saving}><h3>Confirm your changes</h3>
          <Details items={[["Name", draft.name], ["Phone number", draft.phone], ["Address", draft.address]]}/>
          <label>Current password<input type="password" required maxLength={128} autoComplete="current-password" value={currentPassword} onChange={e => setCurrentPassword(e.target.value)}/></label>
          <p>Enter your current password to save these changes.</p><div className="profile-actions"><button>{saving ? 'Saving…' : 'Confirm and Save'}</button><button type="button" className="secondary" onClick={() => { setConfirming(false); setCurrentPassword(''); setError(''); }}>Back to editing</button><button type="button" className="secondary" onClick={cancelEdits}>Cancel Edits</button></div>
        </fieldset></form>}
      </>}
      <h2>Health and lifestyle</h2><Details items={[
        ['Age', health.age], ['Gender', gender[health.gender]],
        ['Height', health.height_cm == null ? null : health.height_cm + ' cm'], ['Weight', health.weight_kg == null ? null : health.weight_kg + ' kg'],
        ['Goals', health.goals?.map(g => goals[g] || g).join(', ')], ['Specific goal or target area', health.target_area],
        ['Daily time available', health.time_available_minutes == null ? null : health.time_available_minutes + ' minutes'],
        ['Dietary preferences', health.diet], ['Food allergies', health.allergies], ['Blood pressure', health.blood_pressure],
        ['Stress level', health.stress_level == null ? null : health.stress_level + '/10'], ['Home equipment', health.home_equipment], ['Injuries or ailments', health.injuries_or_ailments],
      ]}/>
      {!!health.follow_up_questions?.length && <><h2>Your onboarding answers</h2><Details items={health.follow_up_questions.map(q => [q.text, health.follow_up_answers?.[q.id]])}/></>}
      <h2>Account settings</h2><Details items={[
        ['Account role', account.role], ['Account status', account.status], ['Member since', date(account.created_at)],
        ['Privacy consent recorded', date(account.consent_at)], ['Privacy notice version', account.policy_version],
        ['Preference-to-health balance', health.preference_balance == null ? null : health.preference_balance + '/100 (0 = preferences, 100 = health priorities)'],
      ]}/>
      {!changingPassword ? <button type="button" className="secondary" disabled={editing || uploading} onClick={() => { setChangingPassword(true); setCurrentPassword(''); setError(''); setMessage(''); }}>Reset Password</button> : <form onSubmit={updatePassword} className="profile-edit-form"><fieldset disabled={saving}><h3>Set a new password</h3>
        <label>Current password<input type="password" required maxLength={128} autoComplete="current-password" value={currentPassword} onChange={e => setCurrentPassword(e.target.value)}/></label>
        <label>New password (12–128 characters)<input type="password" required minLength={12} maxLength={128} autoComplete="new-password" value={newPassword} onChange={e => setNewPassword(e.target.value)}/></label>
        <label>Confirm new password<input type="password" required minLength={12} maxLength={128} autoComplete="new-password" value={confirmPassword} onChange={e => setConfirmPassword(e.target.value)}/></label>
        <p>Changing your password signs out all existing sessions.</p><div className="profile-actions"><button>{saving ? 'Updating…' : 'Update Password'}</button><button type="button" className="secondary" onClick={() => { setChangingPassword(false); setCurrentPassword(''); setNewPassword(''); setConfirmPassword(''); setError(''); }}>Cancel</button></div>
      </fieldset></form>}
      <p><a href="/forgot-password">Forgot your current password? Request an email reset</a></p>
    </>}
    <p><a href={home}>Back to dashboard</a></p>
  </section>;
}
