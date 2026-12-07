import React, { useEffect, useState } from 'react';
import './wellbeing.css';
export default function Wellbeing({ home }) {
  const [category,setCategory]=useState('sleep'),[data,setData]=useState(null),[advice,setAdvice]=useState(null);
  const [loading,setLoading]=useState(true),[generating,setGenerating]=useState(false),[error,setError]=useState(''),[retryAt,setRetryAt]=useState(0),[tick,setTick]=useState(Date.now());
  useEffect(()=>{const timer=setInterval(()=>setTick(Date.now()),1000);return()=>clearInterval(timer);},[]);
  useEffect(()=>{
    const controller=new AbortController();setLoading(true);setError('');setData(null);setAdvice(null);setRetryAt(0);
    fetch('/api/wellbeing?'+new URLSearchParams({category}),{credentials:'same-origin',cache:'no-store',signal:controller.signal}).then(async response=>{
      if(response.status===401){location.replace('/login');return;}
      const body=await response.json();if(!response.ok)throw new Error(body.detail||'Unable to load advice');
      setData(body);setAdvice(body.latest);
    }).catch(e=>{if(e.name!=='AbortError')setError(e.message);}).finally(()=>{if(!controller.signal.aborted)setLoading(false);});
    return()=>controller.abort();
  },[category]);
  async function generate(){
    setGenerating(true);setError('');
    try{
      const response=await fetch('/api/wellbeing/generate',{method:'POST',credentials:'same-origin',headers:{'Content-Type':'application/json'},body:JSON.stringify({category})});
      if(response.status===401){location.replace('/login');return;}
      const body=await response.json();
      if(!response.ok){if(response.status===429)setRetryAt(Date.now()+Number(response.headers.get('Retry-After')||15)*1000);throw new Error(Array.isArray(body.detail)?body.detail.map(e=>e.msg).join('; '):body.detail||'Unable to generate recommendations. Please try again later.');}
      setAdvice(body);setRetryAt(Date.now()+15000);
    }catch(e){setError(e.message);setRetryAt(previous=>Math.max(previous,Date.now()+15000));}
    finally{setGenerating(false);}
  }
  const wait=Math.max(0,Math.ceil((retryAt-tick)/1000));
  return <section className="card wellbeing"><span className="eyebrow">LIFESTYLE SUPPORT</span><h1>Sleep &amp; Stress Management</h1><p>Ask the local AI model to select and order general lifestyle tips using your relevant saved information.</p>
    <label>Category<select value={category} disabled={generating} onChange={e=>setCategory(e.target.value)}><option value="sleep">Sleep</option><option value="stress">Stress Management</option></select></label>
    {error&&<p className="error" role="alert">{error}</p>}{loading&&<p role="status">Loading your information…</p>}
    {data&&<>
      {data.missing_fields.length>0?<aside className="wellbeing-notice"><p>{data.profile_message}</p><p>Missing: {data.missing_fields.join(', ')}.</p><a href="/profile">Review your health profile</a></aside>:<><details><summary>Information sent to the local model</summary><pre>{JSON.stringify(data.input_preview,null,2)}</pre><p>Only these structured values and the selected category are sent. No name, email, password, contact details, free-text history or demo logs are included.</p></details><button disabled={generating||wait>0} onClick={generate}>{generating?'Generating…':wait>0?'Retry in '+wait+'s':advice?'Generate updated advice':'Generate advice'}</button></>}
      {generating&&<p role="status">The local model is working. Loading a cold model may take up to three minutes.</p>}
      {advice?<section className="wellbeing-results"><h2>{category==='sleep'?'Sleep advice':'Stress-management advice'}</h2><p>Saved result from {new Date(advice.generated_at*1000).toLocaleString()}. Generate again to use updated profile or log data.</p><p>{advice.method}</p><ol>{advice.recommendations.map(item=><li key={item.id} className="wellbeing-tip"><h3>{item.title}</h3><p>{item.action}</p><details><summary>Context used for this selection</summary><p>{item.context_note}</p></details><a href={item.source} target="_blank" rel="noreferrer">Read supporting source</a></li>)}</ol><details><summary>Saved input snapshot and model</summary><pre>{JSON.stringify(advice.input_used,null,2)}</pre><p>Model: {advice.model} · Catalogue: {advice.catalogue_version}</p></details><p className="wellbeing-notice">{advice.notice}</p></section>:!loading&&!generating&&<p>No saved advice for this category yet.</p>}
    </>}
    <p><a href={home}>Back to dashboard</a></p>
  </section>;
}
