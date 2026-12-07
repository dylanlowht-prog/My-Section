import React, { useEffect, useState } from 'react';
import './articles.css';
const CATEGORIES = { all: 'All articles', nutrition: 'Nutrition', fitness: 'Fitness', sleep: 'Sleep', mental_health: 'Mental Health' };
export default function Articles({ home }) {
  const params = new URLSearchParams(location.search);
  const requestedCategory = params.get('category') || 'all';
  const category = Object.hasOwn(CATEGORIES,requestedCategory) ? requestedCategory : 'all';
  const slug = params.get('article');
  const [query,setQuery]=useState(params.get('q')||''),[page,setPage]=useState(1);
  const [list,setList]=useState(null),[article,setArticle]=useState(null),[loading,setLoading]=useState(true),[error,setError]=useState(''),[notice,setNotice]=useState('');
  const [applied,setApplied]=useState(params.get('q')||'');
  function link(next={}) { const p=new URLSearchParams({category,...(applied?{q:applied}:{}),...next});return '/articles?'+p; }
  useEffect(()=>{
    const controller=new AbortController();setLoading(true);setError('');
    async function load() {
      try {
        const response=await fetch('/api/articles?'+new URLSearchParams({category,q:applied,page:String(page)}),{credentials:'same-origin',cache:'no-store',signal:controller.signal});
        if(response.status===401){location.replace('/login');return;}
        const body=await response.json();
        if(!response.ok)throw new Error(Array.isArray(body.detail)?body.detail.map(e=>e.msg).join('; '):body.detail||'Unable to load articles');
        setList(body);
        if(slug){
          const detail=await fetch('/api/articles/'+encodeURIComponent(slug),{credentials:'same-origin',cache:'no-store',signal:controller.signal});
          if(detail.status===401){location.replace('/login');return;}
          if(detail.status===404){
            setArticle(null);setNotice('This article is currently unavailable');
            const p=new URLSearchParams({category,...(applied?{q:applied}:{})});history.replaceState(null,'','/articles?'+p);return;
          }
          const content=await detail.json();if(!detail.ok)throw new Error(content.detail||'Unable to open article');setArticle(content);
        }
      }catch(e){if(e.name!=='AbortError')setError(e.message);}
      finally{if(!controller.signal.aborted)setLoading(false);}
    }
    load();return()=>controller.abort();
  },[category,applied,page,slug]);
  function search(e){e.preventDefault();setPage(1);setApplied(query.trim());}
  return <section className="card articles"><span className="eyebrow">HEALTHLENS LEARNING</span><h1>Health Articles</h1><p>Browse short educational articles with links to authoritative sources. This is a curated library, not a live news feed.</p>
    {error&&<p className="error" role="alert">{error}</p>}{notice&&<p role="status" className="article-notice">{notice}</p>}{loading&&<p role="status">Loading articles…</p>}
    {!loading&&article?<article className="article-reader"><a href={link()}>Back to article list</a><p className="eyebrow">{article.category_label}</p><h2>{article.title}</h2><p className="article-summary">{article.summary}</p><p>{article.content_type} · Source checked {article.source_checked_on}</p>{article.paragraphs.map((paragraph,index)=><p key={index}>{paragraph}</p>)}<aside className="article-notice"><p>{article.attribution}</p><a href={article.source_url} target="_blank" rel="noreferrer">Read the original source: {article.source_name}</a><p>{article.notice}</p></aside></article>:<>
      <nav className="article-categories" aria-label="Health categories">{Object.entries(CATEGORIES).map(([key,label])=><a key={key} href={'/articles?'+new URLSearchParams({category:key})} aria-current={category===key?'page':undefined}>{label}</a>)}</nav>
      <form onSubmit={search} className="article-search"><label>Search article titles and summaries<input type="search" maxLength={100} value={query} onChange={e=>setQuery(e.target.value)}/></label><button disabled={loading}>Search</button></form>
      {!loading&&list&&<>{!list.articles.length?<div className="article-empty"><h2>{list.empty_message}</h2><p>Choose another category or <a href="/articles">view all articles</a>.</p></div>:<><p>{list.total} article{list.total===1?'':'s'} available</p><div className="article-grid">{list.articles.map(item=><article className="article-card" key={item.slug}><span className="eyebrow">{item.category_label}</span><h2><a href={link({article:item.slug})}>{item.title}</a></h2><p>{item.summary}</p><p className="article-source">{item.source_name} · Source checked {item.source_checked_on}</p><a href={link({article:item.slug})}>Read article<span className="sr-only">: {item.title}</span></a></article>)}</div><div className="article-pagination"><button className="secondary" disabled={page===1} onClick={()=>setPage(p=>p-1)}>Previous</button><span>Page {page} of {Math.max(1,Math.ceil(list.total/list.page_size))}</span><button className="secondary" disabled={page*list.page_size>=list.total} onClick={()=>setPage(p=>p+1)}>Next</button></div></>}</>}
    </>}
    <p><a href={home}>Back to dashboard</a></p>
  </section>;
}
