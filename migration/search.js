(async function(){
 const prefix='/teliminati-test', lang=location.pathname.split('/')[2], no=lang==='no';
 const q=(new URLSearchParams(location.search).get('q')||'').trim().slice(0,160);
 for (const f of document.querySelectorAll('input[name=q]')) f.value=q;
 if(!q) return;
 const main=document.querySelector('main')||document.body;
 const section=document.createElement('section');
 section.style.cssText='max-width:65rem;margin:2rem auto;padding:1.5rem;font-size:1.2rem';
 const title=document.createElement('h2');
 section.append(title);
 const form=main.querySelector('form');
 if(form) form.after(section); else main.prepend(section);
 try {
 const r=await fetch(prefix+'/'+lang+'/index.json');
 if(!r.ok) throw Error();
 const words=q.toLowerCase().split(/\s+/);
 let hits=(await r.json()).filter(([url,t,text])=>words.every(w=>(t+' '+text).toLowerCase().includes(w)));
 hits.sort((a,b)=>Number(b[1].toLowerCase().includes(q.toLowerCase()))-Number(a[1].toLowerCase().includes(q.toLowerCase())));
 title.textContent=hits.length+(no?' treff for «':' results for “')+q+(no?'»':'”');
 for(const [url,t] of hits){
 const a=document.createElement('a');a.href=prefix+url;a.textContent=t;
 a.style.cssText='display:block;padding:.7rem 0;border-bottom:1px solid #999;text-decoration:underline';
 section.append(a);
 }
 } catch {title.textContent=no?'Søket er utilgjengelig.':'Search unavailable.'}
})();