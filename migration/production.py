import socket
real_resolve=socket.getaddrinfo
def source_address(host,*args,**kwargs):
    return real_resolve("185.158.133.1" if host=="teliminati.com" else host,*args,**kwargs)
socket.getaddrinfo=source_address
import requests, tempfile, re, time, collections
from bs4 import BeautifulSoup
from urllib.parse import urlsplit,urljoin
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import xml.etree.ElementTree as ET
origin='https://teliminati.com'
def get(path):
    for i in range(3):
        r=requests.get(origin+path,timeout=25,allow_redirects=False)
        if r.status_code not in (429,500,502,503,504): break
        time.sleep(3*(i+1))
    return r
xml=get('/sitemap.xml')
xml.raise_for_status()
paths=set()
for loc in ET.fromstring(xml.content).findall('./{*}url/{*}loc'):
    u=urlsplit(loc.text)
    if u.scheme!='https' or u.netloc!='teliminati.com' or u.query or '..' in u.path or not re.fullmatch(r'/(en|no)(/[a-zA-Z0-9_%.~-]+)*/?', u.path): raise ValueError('Unexpected public route')
    paths.add(u.path)
print('Unique sitemap paths',len(paths),flush=True)
if len(paths)<492: raise ValueError('Check lost routes')
links=set()
media=set()
types={}
issues=collections.Counter()
def export(path):
    try:
        r=get(path+'?q=' if path in ('/no/search','/en/search') else path)
        if r.status_code!=200: return [str(r.status_code)],[],[]
        doc=BeautifulSoup(r.content,'html.parser',from_encoding='utf-8')
        checks={'title':'title','description':'meta[name=description][content]','canonical':'link[rel=canonical][href]','image':'meta[property="og:image"][content]','heading':'h1'}
        missing=[k for k,s in checks.items() if not doc.select_one(s)]
        if not doc.html or doc.html.get('lang','')[:2] not in (('nb','no') if path.startswith('/no') else ('en',)): missing.append('language')
        if 'er ikke tilgjengelig' in doc.get_text() or not doc.body: missing.append('offline')
        refs={urlsplit(urljoin(origin+path,a['href'])).path for a in doc.select('a[href]') if urlsplit(urljoin(origin+path,a['href'])).netloc=='teliminati.com'}
        assets=set()
        for selector,attr in [('img[src],video[src],audio[src],source[src]','src'),('video[poster]','poster'),('meta[property="og:image"],meta[name="twitter:image"]','content'),('link[rel=stylesheet]','href')]:
            for tag in doc.select(selector):
                value=tag.get(attr,'').strip()
                if value and not value.startswith('data:'):
                    assets.add(urljoin(origin+path,value).split('#')[0])
        for tag in doc.select('script[src],link[rel=modulepreload],link[rel=icon],link[rel=apple-touch-icon],link[rel=preload]'):
            val=tag.get('src') or tag.get('href')
            if val and val.startswith('/') and not val.startswith('//'): assets.add(origin+val)
        assets={u for u in assets if u.startswith(origin+'/')}
        dest=root/path.strip('/')/'index.html'
        dest.parent.mkdir(parents=True,exist_ok=True)
        dest.write_bytes(r.content)
        return missing,refs,assets
    except Exception as e: return [type(e).__name__],[],[]
with tempfile.TemporaryDirectory() as folder:
    root=Path(folder)
    with ThreadPoolExecutor(max_workers=5) as pool:
        for i,(path,(errors,refs,assets)) in enumerate(zip(sorted(paths),pool.map(export,sorted(paths))),1):
            if errors and sum(issues.values())<15: print(path,errors,flush=True)
            issues.update(errors)
            links.update(refs)
            media.update(assets)
            if i%50==0: print('Processed',i,flush=True)
    print('Generated',len(list(root.rglob('index.html'))),'Media refs',len(media),'Outside sitemap',len(links-paths))
    import hashlib
    extras=sorted(p for p in links-paths if re.fullmatch(r'/(en|no)(/[a-zA-Z0-9_~-]+)*/?',p) and p.rstrip('/') not in paths)
    print('Additional routes',len(extras),flush=True)
    redirects={}
    # Serve blank search forms directly. Dynamic results require a local search index.
    for p in extras:
        errors,refs,assets=export(p)
        if errors in (['301'],['302'],['307'],['308']):
            response=get(p)
            target=urlsplit(urljoin(origin+p,response.headers.get('Location','')))
            print('Redirect target',p,response.status_code,target.path)
            if target.scheme=='https' and target.netloc=='teliminati.com' and (target.path in paths or (target.path in extras and target.path!=p)):
                redirects[p]=(response.status_code,target.path,target.query)
                print('Internal redirect',p,response.status_code,target.path)
                continue
        if errors: print('Additional route',p,errors)
        issues.update(errors)
        media.update(assets)
    for p in redirects:
        target=redirects[p][1]
        if not (root/target.strip('/')/'index.html').is_file(): issues['missing redirect target']+=1
    import json
    (root/'redirects.json').write_text(json.dumps(redirects))
    files=root/'static'
    files.mkdir()
    def fetch_asset(url):
        u=urlsplit(url)
        if u.scheme!='https' or not (u.netloc in ('teliminati.com','fonts.googleapis.com') or re.fullmatch(r'[a-z0-9-]+[.]supabase[.]co|[a-z0-9.-]+[.]lovable[.]app|lovable[.]dev',u.netloc)):
            return 'external'
        try:
            for i in range(3):
                with requests.get(url,stream=True,timeout=30,allow_redirects=False) as result:
                    if result.status_code in (429,500,502,503,504) and i<2:
                        time.sleep(3*(i+1))
                        continue
                    if result.status_code!=200: return str(result.status_code)
                    mime=result.headers.get('Content-Type','').split(';')[0]
                    if not mime.startswith(('image/','audio/','video/','text/css','application/octet-stream','text/javascript','application/javascript','font/','application/font')): return 'unexpected MIME'
                    types[url]=mime
                    dest=files/hashlib.sha256(url.encode()).hexdigest()
                    with dest.open('wb') as out:
                        for block in result.iter_content(131072):
                            if out.tell()+len(block)>256*1024*1024: return 'oversize'
                            out.write(block)
                    return 'saved' if dest.stat().st_size else 'empty'
        except Exception as exc: return type(exc).__name__
    media.add(origin+'/favicon.png')
    print('Asset hosts',dict(collections.Counter(urlsplit(u).hostname for u in media)),flush=True)
    with ThreadPoolExecutor(max_workers=4) as pool:
        counts=collections.Counter(pool.map(fetch_asset,sorted(media)))
    def source_links(u):
        if not u.endswith(('.js','.css')):return set()
        f=files/hashlib.sha256(u.encode()).hexdigest()
        if not f.exists(): return set()
        code=f.read_text('utf8',errors='replace')
        found=set()
        for m in re.findall(r"""["']((?:\./|/assets/|assets/)[\w.$_-]+\.(?:js|css|woff2))["']""",code):
            found.add(urljoin(origin+'/' if m.startswith('assets/') else u,m))
        return found
    pending=media.copy()
    while pending:
        fresh=set().union(*(source_links(u) for u in pending))-media
        if len(fresh)>350: raise ValueError('check unexpected dependencies')
        pending=fresh
        media.update(fresh)
        with ThreadPoolExecutor(max_workers=5) as pool:
            counts.update(pool.map(fetch_asset,sorted(fresh)))
    for u in sorted(media):
        if u not in types: print('Missing',urlsplit(u).path[:110])
    print('Asset results',dict(counts),flush=True)
    if counts['saved']!=len(media): issues['unresolved assets']=len(media)-counts['saved']
    (root/'assets.json').write_text(json.dumps({u:'static/'+hashlib.sha256(u.encode()).hexdigest() for u in sorted(media)}))
    print('Total HTML',len(list(root.rglob('index.html'))),'Internal redirects',len(redirects))
    print('Findings',dict(issues))
    if issues: raise SystemExit(1)

    import tarfile,io
    bundle=tarfile.open('live.tar','w',format=tarfile.USTAR_FORMAT)
    routes={}
    def emit(route,mime,data):
        if route in routes:
            assert routes[route][3]==hashlib.sha256(data).hexdigest()
            return
        assert re.fullmatch(r'[\w.+/-]+',mime)
        entry=tarfile.TarInfo(str(len(routes)))
        entry.size=len(data)
        routes[route]=[bundle.offset+512,len(data),mime,hashlib.sha256(data).hexdigest()]
        bundle.addfile(entry,io.BytesIO(data))
    for u in sorted(media):
        mime=types[u]
        if u.endswith('.js'): mime='application/javascript'
        emit(urlsplit(u).path,mime,(files/hashlib.sha256(u.encode()).hexdigest()).read_bytes())
    for page in sorted(root.rglob('index.html')):
        route='/'+page.parent.relative_to(root).as_posix()
        emit(route,'text/html',page.read_bytes())
    emit('/sitemap.xml','application/xml',xml.content)
    robots=get('/robots.txt')
    assert robots.status_code==200 and b'sitemap.xml' in robots.content
    emit('/robots.txt','text/plain',robots.content)
    missing=get('/en/article/this-page-is-not-published-404')
    if missing.status_code==404: emit('/404.html','text/html',missing.content)
    bundle.close()
    with open('live.tar','rb') as packed:
        for offset,n,mime,digest in routes.values():
            packed.seek(offset)
            assert hashlib.sha256(packed.read(n)).hexdigest()==digest
    Path('live.json').write_text(json.dumps(dict(routes=routes,redirects=redirects)))
    print('Built verified entries',len(routes),'bytes',Path('live.tar').stat().st_size)
