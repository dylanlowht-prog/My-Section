import React, { useEffect, useRef, useState } from 'react';
import Plotly from 'plotly.js-basic-dist-min';
import './analytics.css';
function today() { return new Intl.DateTimeFormat('en-CA', { timeZone: 'Asia/Singapore', year: 'numeric', month: '2-digit', day: '2-digit' }).format(new Date()); }
function Chart({ points, metric, meta }) {
  const ref = useRef(null);
  useEffect(() => {
    const node = ref.current;
    // Full calendar series makes missing days visible as gaps, not invented zeros.
    const rows = new Map(points.map(point => [point.date, point[metric]]));
    const dates = [], values = [];
    const first = new Date(points[0].date + 'T00:00:00Z'), last = new Date(points[points.length - 1].date + 'T00:00:00Z');
    for (const day = new Date(first); day <= last; day.setUTCDate(day.getUTCDate() + 1)) {
      const key = day.toISOString().slice(0, 10); dates.push(key); values.push(rows.get(key) ?? null);
    }
    Plotly.react(node, [{ x: dates, y: values, type: 'scatter', mode: 'lines+markers', connectgaps: false,
      line: { color: '#146c57', width: 2 }, marker: { size: 7 }, hovertemplate: '%{x}<br>%{y} ' + meta.unit + '<extra></extra>' }],
      { margin: { l: 55, r: 20, t: 20, b: 50 }, xaxis: { type: 'date', title: 'Date' }, yaxis: { title: meta.unit, rangemode: metric === 'steps' || metric === 'active_minutes' ? 'tozero' : 'normal' },
        paper_bgcolor: 'white', plot_bgcolor: 'white', font: { family: 'system-ui, sans-serif', color: '#163d35' }, height: 300 },
      { responsive: true, displaylogo: false, modeBarButtonsToRemove: ['sendDataToCloud'] });
    const resize = () => Plotly.Plots.resize(node);
    const observer = new ResizeObserver(resize); observer.observe(node);
    return () => { observer.disconnect(); Plotly.purge(node); };
  }, [points, metric, meta]);
  return <div ref={ref} role="img" aria-label={meta.label + ' progress chart; exact values in the table below'}/>;
}
export default function Analytics({ home }) {
  const [start, setStart] = useState(''), [end, setEnd] = useState(today());
  const [applied, setApplied] = useState({}), [data, setData] = useState(null), [metric, setMetric] = useState('weight_kg');
  const [loading, setLoading] = useState(true), [error, setError] = useState(''), [exporting, setExporting] = useState(false);
  useEffect(() => {
    const controller = new AbortController();
    const query = new URLSearchParams(applied).toString();
    setLoading(true); setError(''); setData(null);
    fetch('/api/analytics/progress?' + query, { credentials: 'same-origin', cache: 'no-store', signal: controller.signal }).then(async response => {
      if (response.status === 401) { location.replace('/login'); return; }
      const body = await response.json();
      if (!response.ok) throw new Error(Array.isArray(body.detail) ? body.detail.map(e => e.msg).join('; ') : body.detail || 'Unable to load progress');
      setData(body);
    }).catch(e => { if (e.name !== 'AbortError') setError(e.message); }).finally(() => { if (!controller.signal.aborted) setLoading(false); });
    return () => controller.abort();
  }, [applied]);
  function apply(e) {
    e.preventDefault(); setError('');
    if (start && end && start > end) { setError('Start date must be on or before end date.'); return; }
    setApplied({ ...(start ? { start } : {}), ...(end ? { end } : {}) });
  }
  async function download() {
    if (!data) return;
    setExporting(true); setError('');
    try {
      const response = await fetch('/api/analytics/report.pdf?' + new URLSearchParams({ start: data.start, end: data.end }), { credentials: 'same-origin', cache: 'no-store' });
      if (response.status === 401) { location.replace('/login'); return; }
      if (!response.ok) throw new Error('Could not export report. Please try again.');
      const url = URL.createObjectURL(await response.blob());
      const link = document.createElement('a'); link.href = url; link.download = `HealthLens-progress-${data.start}-${data.end}.pdf`; document.body.appendChild(link); link.click(); link.remove();
      setTimeout(() => URL.revokeObjectURL(url), 10000);
    } catch (e) { setError(e.message); } finally { setExporting(false); }
  }
  const meta = data?.metrics[metric], summary = data?.summary[metric];
  return <section className="card analytics"><span className="eyebrow">YOUR PROGRESS</span><h1>Analytics</h1><p>Review your recorded health and lifestyle trends. Dates use Singapore time.</p>
    <form onSubmit={apply} className="analytics-filters"><label>Start date<input type="date" value={start} max={end || today()} onChange={e => setStart(e.target.value)}/></label><label>End date<input type="date" value={end} max={today()} onChange={e => setEnd(e.target.value)}/></label><button disabled={loading}>Apply date range</button></form><p>Default: last 30 days. Maximum range: 366 days.</p>
    {error && <p className="error" role="alert">{error}</p>}{loading && <p role="status">Loading progress…</p>}
    {data && <><div className="analytics-toolbar"><p>Showing {data.start} to {data.end}</p><button className="secondary" disabled={exporting} onClick={download}>{exporting ? 'Preparing PDF…' : 'Export Report as PDF'}</button></div>
      {data.has_demo_data && <p className="demo-banner">Demo data included: fictional records for testing.</p>}
      {!data.points.length ? <div className="analytics-empty"><h2>No progress logs yet</h2><p>{data.empty_message}</p><p>Daily logging will be available when its separate module is connected. Your registration details are not treated as historical logs.</p></div> : <>
        <label>Metric<select value={metric} onChange={e => setMetric(e.target.value)}>{Object.entries(data.metrics).map(([key, value]) => <option value={key} key={key}>{value.label} ({value.unit})</option>)}</select></label>
        <div className="analytics-summary"><div>Recorded days<strong>{summary.count}</strong></div><div>Latest<strong>{summary.latest ?? 'Not available'} {summary.latest != null ? meta.unit : ''}</strong></div><div>Average<strong>{summary.average ?? 'Not available'}</strong></div><div>Change, first to last<strong>{summary.change == null ? 'Needs 2 entries' : (summary.change > 0 ? '+' : '') + summary.change + ' ' + meta.unit}</strong></div></div>
        {summary.count ? <Chart points={data.points} metric={metric} meta={meta}/> : <p>No values recorded for this metric in the selected range.</p>}
        <p>Missing dates and measurements are left as gaps. Changes describe your logs and do not prove recommendations caused the results.</p>
        <details><summary>View exact values</summary><div className="analytics-table"><table><caption>{meta.label} ({meta.unit})</caption><thead><tr><th>Date</th><th>Value</th><th>Source</th></tr></thead><tbody>{data.points.map(point => <tr key={point.date}><td>{point.date}</td><td>{point[metric] ?? 'Not recorded'}</td><td>{point.source === 'demo' ? 'Demo' : 'Your log'}</td></tr>)}</tbody></table></div></details>
      </>}
    </>}
    <p><a href={home}>Back to dashboard</a></p>
  </section>;
}
