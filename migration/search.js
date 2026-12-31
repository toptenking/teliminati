(()=>{
 const menus=[...document.querySelectorAll('li>button')].filter(b=>b.nextElementSibling?.matches('ul,ol'));
 function show(active){
   for(const b of menus){
     const open=b===active;
     b.setAttribute('aria-expanded',String(open));
     b.nextElementSibling.classList.toggle('hidden',!open);
     b.nextElementSibling.classList.toggle('grid',open);
   }
 }
 document.addEventListener('click',e=>{
   const button=menus.find(b=>b.contains(e.target));
   show(button?.getAttribute('aria-expanded')==='true'?null:button);
 });
 document.addEventListener('keydown',e=>{
   if(e.key==='Escape'){menus.find(b=>b.getAttribute('aria-expanded')==='true')?.focus();show(null)}
 });
 const no=location.pathname.startsWith('/teliminati-test/no');
 for(const form of document.forms){
    if(form.querySelector('[name=q],input[type=search]'))continue;
    form.addEventListener('submit',e=>e.preventDefault());
    for(const field of form.elements) field.disabled=true;
    if(form.querySelector('input[type=email]')){
      const note=document.createElement('p');
      note.textContent=no?'Påmelding er deaktivert i testversjonen.':'Subscriptions are disabled in this preview.';
      form.after(note);
    }
 }
 for(const b of document.querySelectorAll('button')){
   if(/^(Cookie settings|Innstillinger for informasjonskapsler)$/i.test(b.textContent.trim())) b.hidden=true;
 }
})();
(async function(){
 const prefix='/teliminati-test', lang=location.pathname.split('/')[2], no=lang==='no';
 if(!location.pathname.endsWith('/search')) return;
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