import os, paramiko, stat, requests, secrets, hashlib, io
from pathlib import Path
ssh=paramiko.SSHClient()
ssh.load_host_keys(os.path.join(os.environ["RUNNER_TEMP"],"host"))
ssh.connect('sftp.domeneshop.no', username='bsconsultansyno',password=os.environ['NO_PASS'],allow_agent=False,look_for_keys=False,timeout=15)
s=ssh.open_sftp()
s.get_channel().settimeout(60)
assert stat.S_ISDIR(s.lstat('www').st_mode) and s.normalize('www').endswith('/www')
import json
base="teliminati-production"
if base not in s.listdir('.'): s.mkdir(base)
assert stat.S_ISDIR(s.lstat(base).st_mode)
import time,shutil
from concurrent.futures import ThreadPoolExecutor
import re
with s.open(base+'/current') as f: version=f.read().decode().strip()
assert re.fullmatch(r'[0-9]+-[0-9]+',version)
assert s.stat(base+'/'+version+'.tar').st_size>100000000
with s.open(base+'/'+version+'.json') as f: data=json.load(f)
pub='www/teliminati-live'
if 'teliminati-live' not in s.listdir('www'): s.mkdir(pub)
assert stat.S_ISDIR(s.lstat(pub).st_mode)
def commit(path,content):
    tmp=path+'.'+secrets.token_hex(8)+'.tmp'
    s.putfo(io.BytesIO(content),tmp)
    s.posix_rename(tmp,path)

from bs4 import BeautifulSoup as Soup
from html import escape as e
from urllib.parse import parse_qs, quote, urlsplit
from datetime import date
import tarfile, xml.etree.ElementTree as ET
from functools import cache
origin='https://teliminati.com'
langs=('en','no')
def read(path):
    with s.open(path,'rb') as f:
        f.prefetch()
        return f.read()
pack=s.open(base+'/'+version+'.tar','rb')
@cache
def source(path):
    start,n,_,digest=data['routes'][path]
    pack.seek(start)
    raw=pack.read(n)
    assert hashlib.sha256(raw).hexdigest()==digest
    return raw.decode()
def slug(v):
    assert re.fullmatch('[a-z0-9]+(-[a-z0-9]+)*',v),v
    return v
def url(p,l): return '/'+l+'/article/'+slug(p[l]['slug'])
def section(p,l): return '/'+l+'/'+slug(p['section'])
def validate(p):
    slug(p['id'])
    date.fromisoformat(p['date'])
    assert p['author'].strip() and re.fullmatch('/[A-Za-z0-9_.%/-]+',p['image']) and not p['image'].startswith('//')
    bodies=[]
    for l in langs:
        a=p[l]
        path=url(p,l)
        assert path not in data['redirects']
        if a.get('existing') is True:
            assert path in data['routes'] and Soup(source(path),'html.parser').select_one('main h1')
        else:
            assert path not in data['routes']
            assert all(a[k].strip() for k in ('title','summary','alt'))
            assert isinstance(a['body'],list) and a['body'] and all(t.strip() for t in a['body'])
            bodies.append(' '.join(' '.join(a['body']).lower().split()))
    assert bodies and len(set(bodies))==len(bodies)
pairs=[p for f in sorted(Path('publishing/pairs').glob('*.json')) for p in json.loads(f.read_text())]
assert pairs and len({p['id'] for p in pairs})==len(pairs)
for p in pairs: validate(p)
try: validate({k:v for k,v in pairs[0].items() if k!='no'})
except (KeyError,AssertionError): print('Guard missing language rejected')
else: raise ValueError('Missing translation accepted')
pairs.sort(key=lambda p:p['date'],reverse=True)
routes={}
buf=io.BytesIO()
tar=tarfile.open(fileobj=buf,mode='w',format=tarfile.USTAR_FORMAT)
def put(path,html,mime='text/html'):
    assert path not in routes
    raw=html if isinstance(html,bytes) else html.encode()
    info=tarfile.TarInfo(str(len(routes)))
    info.size=len(raw)
    routes[path]=[tar.offset+512,len(raw),mime,hashlib.sha256(raw).hexdigest()]
    tar.addfile(info,io.BytesIO(raw))
    print('Built',path,len(raw))
def fragment(html): return Soup(html,'html.parser')
def shell(path):
    doc=fragment(source(path))
    for el in doc.select('script,link[rel=preload],link[rel=modulepreload],meta[name=robots]'): el.decompose()
    for b in doc.select('footer button'): b.decompose()
    doc.body.append(fragment('''<script>
    const bs=[...document.querySelectorAll('li>button')].filter(b=>b.nextElementSibling?.matches('ul,ol'));
    function show(active){for(const b of bs){b.nextElementSibling.classList.toggle('hidden',b!==active);b.nextElementSibling.classList.toggle('grid',b===active);b.setAttribute('aria-expanded',String(b===active))}}
    document.addEventListener('click',e=>{const b=bs.find(x=>x.contains(e.target));show(b?.getAttribute('aria-expanded')==='true'?null:b)});
    document.addEventListener('keydown',e=>{if(e.key==='Escape')show(null)});
    </script>'''))
    return doc
def block(t):
    if t.startswith('## '): return '<h2 style="font-size:1.65em;margin-top:1.3em">'+e(t[3:])+'</h2>'
    return '<p>'+re.sub(r'\*\*(.*?)\*\*',r'<strong>\1</strong>',e(t))+'</p>'
def share_controls(canonical,l,title):
    encoded=quote(canonical,safe='')
    headline=quote(title,safe='')
    label,copy,done,manual=('Del denne saken','Kopier lenke','Kopiert','Kopier lenken manuelt') if l=='no' else ('Share this story','Copy link','Copied','Copy the link manually')
    targets=[
        ('WhatsApp',f'https://wa.me/?text={headline}%20{encoded}'),
        ('Facebook',f'https://www.facebook.com/sharer/sharer.php?u={encoded}'),
        ('X',f'https://twitter.com/intent/tweet?url={encoded}&text={headline}'),
        ('LinkedIn',f'https://www.linkedin.com/sharing/share-offsite/?url={encoded}'),
    ]
    cls='inline-flex min-h-11 items-center uppercase hover:underline'
    links=''.join(f'<a class="{cls}" href="{e(href)}" target="_blank" rel="noopener noreferrer">{name}</a>' for name,href in targets)
    return f'''<div role="group" aria-label="{label}" class="flex flex-wrap items-center gap-x-4 gap-y-0 kicker">
    {links}<button class="{cls}" type="button" data-copy-url="{canonical}" data-done="{done}" aria-live="polite">{copy}</button>
    <input hidden readonly aria-label="{manual}" value="{canonical}" style="max-width:100%"></div>'''

copy_script="""<script>
for (const button of document.querySelectorAll('main button[data-copy-url]')) {
  const label = button.textContent;
  let reset;
  button.addEventListener('click', async () => {
    const field = button.nextElementSibling;
    try {
      await navigator.clipboard.writeText(button.dataset.copyUrl);
      field.hidden = true;
      button.textContent = button.dataset.done;
      clearTimeout(reset);
      reset = setTimeout(() => { button.textContent = label }, 2000);
    } catch {
      field.hidden = false;
      field.focus();
      field.select();
    }
  });
}
</script>"""

def article(p,l):
    a=p[l]
    other='en' if l=='no' else 'no'
    twin=url(p,other)
    label='English' if l=='no' else 'Norsk'
    alt=''.join(f'<link rel="alternate" hreflang="{lang}" href="{origin}{url(p,k)}"/>' for k,lang in [('en','en'),('no','nb')])
    if a.get('existing'):
        html=source(url(p,l))
        switch=f'<a href="{twin}" class="kicker border border-border px-3 py-2">{label}</a>'
        html,n=re.subn(r'<a\b[^>]*\bhref="/'+other+r'(?:/[^"]*)?"[^>]*>.*?</a>',switch,html,count=1,flags=re.S)
        assert n
        js="""<script>function linkTwin(){for(const a of document.querySelectorAll('header a[href^="/OTHER"]')){a.href="TWIN";a.title=a.textContent="LABEL";a.removeAttribute("aria-label")}}window.addEventListener('load',()=>{linkTwin();setTimeout(linkTwin,900)})</script>""".replace('OTHER',other).replace('TWIN',twin).replace('LABEL',label)
        return html.replace('</head>',alt+'</head>').replace('</body>',js+'</body>')
    doc=shell('/'+l+'/new-tech')
    for el in doc.select('title,meta[property],meta[name^=twitter],meta[name=description],link[rel=canonical],link[hreflang]'): el.decompose()
    title,desc,img=e(a['title']),e(a['summary']),e(p['image'])
    alt+=f'<link rel="alternate" hreflang="x-default" href="{origin}{url(p,"en")}"/>'
    share=e(p.get('shareImage',p['image']))
    canonical=origin+url(p,l)
    doc.head.append(fragment(f'''<title>{title} — TELIMINATI</title>{alt}<link rel="canonical" href="{canonical}"/>
    <meta name="description" content="{desc}"/><meta property="og:title" content="{title}"/><meta property="og:type" content="article"/>
    <meta property="og:url" content="{canonical}"/><meta property="og:description" content="{desc}"/><meta property="og:image" content="{origin}{share}"/>
    <meta name="twitter:card" content="summary_large_image"/>'''))
    for link in doc.select(f'header a[href^="/{other}"]'):
        link['href']=twin
        link.string=link['aria-label']=link['title']=label
    sec=section(p,l)
    name=e(a.get('sectionLabel',('Ny teknologi' if l=='no' else 'New Technology') if p['section']=='new-tech' else p['section'].replace('-',' ').title()))
    author=e(a.get('author',p['author']))
    if author=='Bréanainn': author=f'<a href="/{l}/newsroom/breanainn">{author}</a>'
    d=date.fromisoformat(p['date'])
    when=str(d.day)+'. '+'januar februar mars april mai juni juli august september oktober november desember'.split()[d.month-1]+' '+str(d.year) if l=='no' else d.strftime('%d %B %Y')
    controls=share_controls(canonical,l,a['title'])
    doc.main.clear()
    doc.main['class']='mx-auto max-w-3xl px-4 py-10'
    doc.main['style']='max-width:48rem;margin:auto'
    doc.main.append(fragment(f'''<article><p class="kicker"><a href="{sec}">{name}</a> · Satire · <a href="{twin}">{label}</a></p>
    <p class="kicker mt-3 text-seal">{e(a.get('kicker',''))}</p>
    <h1 class="mt-1 text-4xl leading-[1.12] md:text-5xl">{title}</h1>
    <p class="mt-4 text-xl text-muted-foreground">{desc}</p>
    <div class="mt-6 flex flex-wrap items-center justify-between gap-3 border-y border-border py-3"><span>{'Av' if l=='no' else 'By'} {author} · {when}</span>{controls}</div>
    <figure class="mt-8"><img style="width:100%;height:auto" src="{img}" alt="{e(a['alt'])}"><figcaption>{e(a.get('caption',''))}</figcaption></figure>
    <div class="mt-8 space-y-5 text-lg leading-relaxed">{''.join(map(block,a['body']))}</div>
    <aside class="mt-6 text-muted-foreground"><em>{e(a.get('note',''))}</em></aside><p class="mt-4">{e(a.get('end',''))}</p>
    <p class="kicker mt-6">{e(' · '.join(a.get('tags',[])))}</p>
    <div class="mt-10 border-y border-border py-2">{controls}</div>
    <p class="mt-6"><a href="{sec}">← {name}</a></p></article>'''))
    doc.body.append(fragment(copy_script))
    return str(doc)
def cards(items,l):
    out='<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,320px),1fr));gap:2rem;margin:2rem auto">'
    for p in items:
        a=p[l]
        out+=f'''<a href="{url(p,l)}"><img style="width:100%;aspect-ratio:16/9;object-fit:cover" src="{e(p['image'])}" alt="{e(a['alt'])}"/>
        <p class="kicker mt-3">{e(a.get('author',p['author']))} · {p['date']}</p><h2 class="mt-3 text-3xl">{e(a['title'])}</h2><p class="mt-3">{e(a['summary'])}</p></a>'''
    return out+'</div>'

def front(html,items,l):
    p=items[0]
    a=p[l]
    link=url(p,l)
    label='Hovedsak' if l=='no' else 'Lead story'
    lead=f'''<article aria-label="{label}" data-home-lead="true" data-edition="lead" class="min-w-0">
    <p class="kicker"><a href="{section(p,l)}">{e(a['sectionLabel'])}</a> · Satire</p>
    <h1 class="mt-2 text-3xl leading-[1.1] text-balance md:text-[2.5rem]"><a href="{link}">{e(a['title'])}</a></h1>
    <a class="mt-4 block" href="{link}"><img class="w-full" width="1672" height="941" fetchpriority="high" src="{p['image']}" alt="{e(a['alt'])}"/></a>
    <p class="mt-4 max-w-3xl text-lg leading-relaxed">{e(a['summary'])}</p>
    <p class="kicker mt-3">{e(a.get('author',p['author']))} · {p['date']}</p></article>'''
    old=re.search(r'<article\b[^>]*data-home-lead="true".*?</article>',html,re.S)
    assert old, 'Missing lead'
    previous=fragment(old.group()).select_one('h1 a')
    latest=''.join(f'''<li class="py-4" data-edition="latest"><p class="font-sans text-xs text-muted-foreground">{e(q[l]['sectionLabel'])} · {q['date']}</p>
    <h3 class="mt-1 font-display text-xl leading-snug"><a href="{url(q,l)}">{e(q[l]['title'])}</a></h3></li>''' for q in items)
    latest+=f'<li class="py-4"><h3 class="font-display text-xl">{previous}</h3></li>'
    html=html[:old.start()]+lead+html[old.end():]
    target=re.search(r'<section\b[^>]*id="latest"[^>]*>.*?<ol\b[^>]*>',html,re.S)
    assert target,'Missing latest'
    html=html[:target.end()]+latest+html[target.end():]
    return restore(html,lead,latest,'')

def restore(html,lead,latest,grid):
    # Keep the archived client from replacing the server-rendered edition.
    payload=json.dumps([lead,latest,grid]).replace('<','\\u003c')
    js="""<script>(()=>{const [lead,latest,grid]=PAYLOAD;
    function refresh(){
      const m=document.querySelector('main');if(!m)return;
      if(lead){
        const a=m.querySelector('[data-home-lead]'),ol=m.querySelector('#latest ol');
        if(a&&!a.dataset.edition)a.outerHTML=lead;
        if(ol&&!ol.querySelector('[data-edition]'))ol.insertAdjacentHTML('afterbegin',latest);
      }else{
        if(!m.querySelector('#editions'))m.querySelector('header,h1')?.insertAdjacentHTML('afterend',grid);
        for(const p of m.querySelectorAll(':scope > p'))if(p.textContent.includes('Ingen saker er levert'))p.remove();
      }
    }
    const observer=new MutationObserver(refresh);observer.observe(document.body,{childList:true,subtree:true});
    refresh();window.addEventListener('load',()=>{refresh();setTimeout(()=>observer.disconnect(),10000)});
    })()</script>"""
    return html.replace('</body>',js.replace('PAYLOAD',payload)+'</body>')

for p in pairs:
    if 'shareImage' not in p:continue
    for key,mime in [('image','image/webp'),('shareImage','image/jpeg')]:
        path=p[key]
        assert re.fullmatch(r'/images/nyttaar-2027/[1-5]\.(webp|jpg)',path)
        if path not in routes:
            raw=Path('publishing'+path).read_bytes()
            assert 1000<len(raw)<300000
            put(path,raw,mime)

sitemap=source('/sitemap.xml')
assert '</urlset>' in sitemap
checks={}
share_images={p['image']:p['shareImage'] for p in pairs if 'shareImage' in p}
for l in langs:
    index=json.loads(read(base+'/'+l+'-index.json'))
    rows={r[0]:r for r in index}
    groups={}
    for p in pairs:
        path=url(p,l)
        html=article(p,l)
        twin=url(p,'en' if l=='no' else 'no')
        assert fragment(html).select_one(f'a[href="{twin}"]')
        put(path,html)
        checks[path]=twin
        if p[l].get('existing'): continue
        body=fragment(html).main
        groups_to_check=body.select('[role="group"]')
        assert len(groups_to_check)==2,path
        for group in groups_to_check:
            assert group.select_one(f'button[data-copy-url="{origin}{path}"]'),path
            links=group.select('a[href]')
            assert [a.get_text(strip=True) for a in links]==['WhatsApp','Facebook','X','LinkedIn'],path
            for link,key in zip(links,('text','u','url','url')):
                target=urlsplit(link['href'])
                expected=(p[l]['title']+' ' if key=='text' else '')+origin+path
                assert target.scheme=='https' and parse_qs(target.query).get(key)==[expected],path
            group.decompose()  # Keep sharing labels out of the search index.
        rows[path]=[path,p[l]['title'],body.get_text(' ',strip=True)]
        groups.setdefault(section(p,l),[]).append(p)
        if not any(p[k].get('existing') for k in langs):
            groups.setdefault('/'+l,[]).append(p)
    for path,items in groups.items():
        grid=cards(items,l)
        if path=='/no/new-tech':
            doc=shell(path)
            for tag in doc.select('main > p'):
                if 'Ingen tester' in tag.text: tag.decompose()
            doc.main.append(fragment(grid))
            html=str(doc)
            rows[path]=[path,'Ny teknologi',doc.main.get_text(' ',strip=True)]
        elif path=='/'+l:
            html=front(source(path),items,l)
        else:
            html=source(path)
            grid='<section id="editions">'+grid+'</section>'
            pos=html.index('</header>',html.index('<main'))+len('</header>')
            html=html[:pos]+grid+re.sub(r'^<p[^>]*>Ingen saker er levert.*?</p>','',html[pos:],count=1)
            html=restore(html,'','',grid)
        put(path,html)
    put('/'+l+'/index.json',json.dumps(list(rows.values()),ensure_ascii=False),'application/json')
for path in routes:
    if '/article/' in path or path.endswith('/new-tech'):
        if '<loc>'+origin+path+'</loc>' not in sitemap:
            sitemap=sitemap.replace('</urlset>',f'<url><loc>{origin}{path}</loc></url>\n</urlset>')
ET.fromstring(sitemap)
put('/sitemap.xml',sitemap,'application/xml')
tar.close()
pack.close()
edition='edition-'+os.environ['GITHUB_RUN_ID']+'-'+os.environ['GITHUB_RUN_ATTEMPT']
prior=read(base+'/edition') if 'edition' in s.listdir(base) else None
if prior:
    old=json.loads(read(base+'/'+prior.decode().strip()+'.json'))
    assert old['base']==version and set(old['routes'])<=set(routes)
previous=read(pub+'/.htaccess')
content=Path('publishing/site.php').read_bytes()
router='live-'+hashlib.sha256(content).hexdigest()[:12]+'.php'
# The parent webroot blocks indexing for the private BS host.
# Override public content and canonical redirects, retaining private and error rules.
public_headers = """Header always unset X-Robots-Tag "expr=%{HTTP_HOST} in { 'teliminati.com', 'www.teliminati.com', 'teliminati.no', 'www.teliminati.no' } && %{REQUEST_STATUS} in { '301', '302', '307', '308' }"
Header always unset X-Robots-Tag "expr=%{HTTP_HOST} == 'teliminati.com' && %{REQUEST_STATUS} == 200 && %{THE_REQUEST} !~ m# /_server/#"
"""
config=(public_headers+'DirectoryIndex '+router+'\nRewriteEngine On\nRewriteRule ^'+router+'$ - [L]\nRewriteRule ^ '+router+' [L]\n').encode()
commit(base+'/'+edition+'.tar',buf.getvalue())
commit(base+'/'+edition+'.json',json.dumps(dict(base=version,routes=routes)).encode())
commit(pub+'/'+router,content)
assert read(base+'/current').decode().strip()==version
def check_public(r,path):
    if r.url!=origin+path or r.history:
        raise ValueError(f'Unexpected redirect: {path}')
    if r.status_code!=200:
        raise ValueError(f'HTTP {r.status_code}: {path}')
    rules=list(r.raw.headers.getlist('X-Robots-Tag'))
    doc=None
    if routes[path][2].startswith('image/'):
        assert r.headers['Content-Type'].split(';')[0]==routes[path][2]
        assert hashlib.sha256(r.content).hexdigest()==routes[path][3]
        return
    if not path.endswith(('.json','.xml')):
        doc=fragment(r.content.decode())
        rules.extend(m.get('content','') for m in doc.select('meta[name]')
                     if m['name'].lower().strip() in ('robots','googlebot','googlebot-news'))
    if any(re.search(r'(?:^|[\s,:;])(?:noindex|none)(?=$|[\s,;])',v,re.I) for v in rules):
        raise ValueError(f'Indexing blocked: {path} {rules}')
    if path in checks:
        canonical=doc.select('link[rel~=canonical]')
        if len(canonical)!=1 or canonical[0].get('href')!=origin+path:
            raise ValueError(f'Canonical mismatch: {path}')
        for url in (path,checks[path]):
            lang='nb' if url.startswith('/no/') else 'en'
            if not doc.select_one(f'link[hreflang="{lang}"][href="{origin}{url}"]'):
                raise ValueError(f'Missing alternate: {path} {lang}')
        media=doc.select_one('meta[property="og:image"][content]')
        if not media or not media['content'].startswith(origin+'/') or not any(
                origin+share_images.get(node['src'],node['src'])==media['content'] and node['alt'].strip()
                for node in doc.select('main img[src][alt]')):
            raise ValueError(f'Invalid media: {path}')
        if not doc.select_one('main h1') or len(' '.join(
                node.get_text(strip=True) for node in doc.select('main p')))<100:
            raise ValueError(f'Missing article: {path}')

def verify(path):
    r=requests.get(origin+path,timeout=30)
    check_public(r,path)
    print('HTTP',path,r.status_code,r.headers.get('X-Teliminati-Edition'))
    assert r.status_code==200 and r.headers.get('X-Teliminati-Edition')==edition,path
    if path in checks: assert fragment(r.content.decode()).select_one(f'a[href="{checks[path]}"]')
    elif path.endswith(('.json','.xml')): assert hashlib.sha256(r.content).hexdigest()==routes[path][3]
    elif path=='/no/new-tech': assert 'Ingen tester er levert' not in r.content.decode()
try:
    commit(base+'/edition',edition.encode())
    if previous!=config: commit(pub+'/.htaccess',config)
    for path in routes:
        for i in range(3):
            try:
                verify(path)
                break
            except Exception:
                if i==2: raise
                time.sleep(3)
except Exception:
    if read(base+'/edition')==edition.encode():
        if prior: commit(base+'/edition',prior)
        else: s.remove(base+'/edition')
        if previous!=config: commit(pub+'/.htaccess',previous)
    raise
print('Published',edition)
s.close()
ssh.close()
