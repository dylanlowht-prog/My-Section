import React, { useEffect, useState } from 'react';
import './dietary.css';
export default function Dietary({ home }) {
  const [week,setWeek]=useState(''),[query,setQuery]=useState(''),[applied,setApplied]=useState({});
  const [view,setView]=useState('week'),[day,setDay]=useState(''),[data,setData]=useState(null),[loading,setLoading]=useState(true),[error,setError]=useState('');
  useEffect(()=>{
    const controller=new AbortController();setLoading(true);setError('');setData(null);
    fetch('/api/dietary/plan?'+new URLSearchParams(applied),{credentials:'same-origin',cache:'no-store',signal:controller.signal}).then(async response=>{
      if(response.status===401){location.replace('/login');return;}
      const body=await response.json();
      if(!response.ok)throw new Error(Array.isArray(body.detail)?body.detail.map(e=>e.msg).join('; '):body.detail||'Unable to load meal suggestions');
      setData(body);setDay(old=>body.days.some(d=>d.date===old)?old:body.week_start);
    }).catch(e=>{if(e.name!=='AbortError')setError(e.message);}).finally(()=>{if(!controller.signal.aborted)setLoading(false);});
    return()=>controller.abort();
  },[applied]);
  function search(e){e.preventDefault();setApplied({...(week?{week}:{}),...(query.trim()?{q:query.trim()}: {})});}
  const visible=data?.days.filter(item=>view==='week'||item.date===day)||[];
  return <section className="card dietary"><span className="eyebrow">MEAL PLANNING</span><h1>Dietary recommendations</h1><p>Review general meal ideas and ingredients for your daily or weekly planning.</p>
    <form onSubmit={search} className="dietary-filters"><label>Choose a date in the week<input type="date" value={week} onChange={e=>setWeek(e.target.value)}/></label><label>Search meals or ingredients<input type="search" maxLength={100} value={query} placeholder="e.g. tofu or breakfast" onChange={e=>setQuery(e.target.value)}/></label><button disabled={loading}>Apply filters</button></form>
    {error&&<p className="error" role="alert">{error}</p>}{loading&&<p role="status">Loading meal ideas…</p>}
    {data&&<><p><strong>{data.mode==='profile_matched'?'Profile-matched meal templates':data.mode==='baseline'?'Baseline general meal ideas':'General guidance only'}</strong> · {data.week_start} to {data.week_end}</p><p>{data.generation_method}</p>
      {data.warnings.length>0&&<aside className="dietary-warning" aria-label="Profile guidance"><ul>{data.warnings.map(w=><li key={w}>{w}</li>)}</ul><a href="/profile">Review your profile</a></aside>}
      <p className="dietary-notice">{data.notice}</p>
      <h2>Dietary guidelines</h2><ul>{data.guidelines.map(g=><li key={g}>{g}</li>)}</ul>
      {data.days.length>0&&<><div className="dietary-views"><label>View<select value={view} onChange={e=>setView(e.target.value)}><option value="week">Weekly</option><option value="day">Daily</option></select></label>{view==='day'&&<label>Day<select value={day} onChange={e=>setDay(e.target.value)}>{data.days.map(d=><option key={d.date}>{d.date}</option>)}</select></label>}</div>
        {data.match_count===0&&<p role="status">No meals match your search. Clear the keyword to see the schedule.</p>}
        {visible.map(d=><section key={d.date} className="meal-day"><h2>{d.date}</h2>{!d.meals.length?<p>No meals match this day and search.</p>:<div className="meal-grid">{d.meals.map(meal=><article className="meal-card" key={meal.id}><span className="eyebrow">{meal.slot}</span><h3>{meal.title}</h3><h4>Ingredients</h4><ul>{meal.ingredients.map(i=><li key={i}>{i}</li>)}</ul><p><strong>Declared ingredient allergens:</strong> {meal.allergens.length?meal.allergens.join(', '):'None among supported catalogue categories; check actual products.'}</p><details><summary>Preparation and selection details</summary><p>{meal.preparation}</p><p>{meal.portion_note}</p><p>{meal.reason}</p></details></article>)}</div>}</section>)}
        <details><summary>Ingredient checklist for filtered week</summary><p>Unique ingredient names for the displayed search results. Quantities are not calculated; review recipes and portions before shopping.</p><ul>{data.shopping_list.map(i=><li key={i}>{i}</li>)}</ul></details>
      </>}
      <h2>Sources for general guidance</h2><ul>{data.sources.map(source=><li key={source.url}><a href={source.url} target="_blank" rel="noreferrer">{source.title}</a></li>)}</ul>
    </>}
    <p><a href={home}>Back to dashboard</a></p>
  </section>;
}
