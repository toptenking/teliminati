<?php
declare(strict_types=1);
header('X-Content-Type-Options: nosniff');
header('Referrer-Policy: strict-origin-when-cross-origin');
header('Permissions-Policy: camera=(), microphone=(), geolocation=(), payment=()');
$dir=__DIR__.'/../../teliminati-production/';
$host=strtolower(explode(':',$_SERVER['HTTP_HOST']??'')[0]);
$uri=$_SERVER['REQUEST_URI'];
$probe=$host==='bsconsultansy.no';
if($probe){
    header('X-Robots-Tag: noindex, nofollow');
    if(!str_starts_with($uri,'/teliminati-live/')||!hash_equals(trim(file_get_contents($dir.'probe.sha256')),hash('sha256',$_SERVER['HTTP_X_PREVIEW']??''))){
        http_response_code(404);exit;
    }
    $uri=substr($uri,strlen('/teliminati-live'));
    $host=$_SERVER['HTTP_X_CHECK_HOST']??'teliminati.com';
}
if(!in_array($host,['www.teliminati.com','teliminati.com','www.teliminati.no','teliminati.no'],true)){http_response_code(404);exit;}
if(!in_array($_SERVER['REQUEST_METHOD'],['GET','HEAD'],true)){http_response_code(405);exit;}
$path=explode('?',$uri,2)[0];
$query=explode('?',$uri,2)[1]??'';
if(!str_starts_with($path,'/')||str_starts_with($path,'//')||str_contains($path,'\\')||str_contains(rawurldecode($path),'..')){http_response_code(400);exit;}
if($host!=='teliminati.com'||$path==='/'){
    $target=$path==='/'?(str_ends_with($host,'.no')?'/no':'/en'):$path;
    header('Location: https://teliminati.com'.$target.($query!==''?'?'.$query:''),true,$host==='teliminati.com'?302:301);
    exit;
}
$version=trim(file_get_contents($dir.'current'));
if(!preg_match('/^\d+-\d+$/D',$version)){http_response_code(503);exit;}
header('X-Teliminati-Release: '.$version);
$release=$dir.$version;
$data=json_decode(file_get_contents($release.'.json'),true,512,JSON_THROW_ON_ERROR);
$route=rtrim($path,'/');
if(isset($data['redirects'][$route])){
    [$code,$target,$q]=$data['redirects'][$route];
    header('Location: '.$target.(($q?:$query)!==''?'?'.($q?:$query):''),true,$code);exit;
}
// Keep public, read-only dynamic requests working during the transition.
// Fixed original service, verified TLS, no cookies or credentials forwarded.
$dynamic=preg_match('~^/(?:_server/[a-zA-Z0-9_.-]+|(?:en|no)/search)$~D',$route)
    || (isset($_GET['page'])&&isset($data['routes'][$route])&&preg_match('~^/(en|no)/~',$route))
    || (!isset($data['routes'][$route])&&preg_match('~^/(?:api/public/media/[a-f0-9-]{36}|__l5e/assets-v1/[a-f0-9-]{36}/[a-zA-Z0-9%_.() -]+|assets/[a-zA-Z0-9_.$-]+\.(js|css|woff2|webp|png|jpg|svg))$~D',$route));
if(!in_array($route,['/no/search','/en/search'],true)&&$dynamic&&strlen($uri)<8192&&function_exists('curl_init')){
    $req=curl_init('https://teliminati.com'.$uri);
    $headers=['Accept: '.($_SERVER['HTTP_ACCEPT']??'*/*')];
    if(str_starts_with($route,'/_server/'))$headers[]='x-tsr-serverFn: true';
    curl_setopt_array($req,[CURLOPT_RESOLVE=>['teliminati.com:443:185.158.133.1'],CURLOPT_CONNECTTIMEOUT=>4,CURLOPT_TIMEOUT=>18,CURLOPT_FOLLOWLOCATION=>false,CURLOPT_RETURNTRANSFER=>true,CURLOPT_HTTPHEADER=>$headers,CURLOPT_ENCODING=>'']);
    $body=curl_exec($req);$status=curl_getinfo($req,CURLINFO_HTTP_CODE);
    $ctype=curl_getinfo($req,CURLINFO_CONTENT_TYPE);
    if($status===200&&is_string($body)&&$ctype){
        header('Cache-Control: private, no-store');
        header('Content-Type: '.$ctype);
        if(str_starts_with($route,'/_server/'))header('x-tss-serialized: true');
        echo $body;exit;
    }
}
// The bilingual archive and index are switched together via an atomic pointer.
$pairRoute=false;
if(is_file($dir.'edition')){
    $edition=trim(file_get_contents($dir.'edition'));
    if(preg_match('/^edition-[0-9]+-[0-9]+$/D',$edition)){
        $manifest=json_decode(file_get_contents($dir.$edition.'.json'),true,512,JSON_THROW_ON_ERROR);
        if($manifest['base']===$version && isset($manifest['routes'][$route])){
            $data['routes'][$route]=$manifest['routes'][$route];
            $release=$dir.$edition;
            $pairRoute=true;
            header('X-Teliminati-Edition: '.$edition);
        }
    }
}
if(!$pairRoute && in_array($route,['/en/index.json','/no/index.json'],true)){
    header('Content-Type: application/json');
    readfile($dir.substr($route,1,2).'-index.json');exit;
}
if(!isset($data['routes'][$route])){
    http_response_code(404);
    header('X-Robots-Tag: noindex');
    if(!isset($data['routes']['/404.html']))exit('<h1>404</h1><a href="/en">Home</a> · <a href="/no">Forsiden</a>');
    $route='/404.html';
}
header('Cache-Control: '.(str_starts_with($route,'/assets/')?'public, max-age=86400':'no-cache'));
[$start,$size,$mime]=$data['routes'][$route];
header('Content-Type: '.$mime.(str_starts_with($mime,'text/')?'; charset=UTF-8':''));
$fp=fopen($release.'.tar','rb');
if($mime==='text/html' && $route!=='/404.html'){
    fseek($fp,$start);
    $html=stream_get_contents($fp,$size);
    $searchPage=in_array($route,['/no/search','/en/search'],true);
    if($searchPage){
        $html=preg_replace('~<script\\b[^>]*>.*?</script>~is','',$html);
    }
    $nav=<<<'HTML'
<script>
(function(){
window.addEventListener('click',function(e){
 const a=e.target.closest?.('a[href]');
 if(!a||a.origin!==location.origin||a.download||a.hasAttribute('download')||!/^\/(en|no)(\/|$)/.test(a.pathname))return;
 if(e.button!==0||e.ctrlKey||e.metaKey||e.shiftKey||e.altKey||a.target==='_blank')return;
 if(a.pathname===location.pathname&&a.search===location.search&&a.hash)return;
 e.stopImmediatePropagation();e.preventDefault();location.assign(a.href);
},true);
window.addEventListener('submit',function(e){
 const f=e.target, field=f.querySelector('input[name=q],input[type=search]');
 if(!field)return;
 e.preventDefault();e.stopImmediatePropagation();
 location.assign('/'+location.pathname.split('/')[1]+'/search?q='+encodeURIComponent(field.value));
},true);
if(!/^\/(no|en)\/search\/?$/.test(location.pathname))return;
window.addEventListener('DOMContentLoaded',()=>{
 const lang=location.pathname.split('/')[1],no=lang==='no';
 const main=document.querySelector('main');
 if(!main)return;
 const original=main.querySelector('input');
 if(original)original.value=new URLSearchParams(location.search).get('q')||'';
 const hdr=document.querySelector('input[type=search], input[name=q]');
 if(hdr)hdr.value=new URLSearchParams(location.search).get('q')||'';
 const buttons=[...document.querySelectorAll('li>button')].filter(b=>b.nextElementSibling?.matches('ul,ol'));
 function menus(active){for(const b of buttons){
  b.nextElementSibling.classList.toggle('hidden',b!==active);
  b.nextElementSibling.classList.toggle('grid',b===active);
  b.setAttribute('aria-expanded',String(b===active));
 }}
 document.addEventListener('click',e=>{const b=buttons.find(el=>el.contains(e.target));menus(b?.getAttribute('aria-expanded')==='true'?null:b)});
 document.addEventListener('keydown',e=>{if(e.key==='Escape')menus(null)});
 const box=document.createElement('section');
 box.style.cssText='max-width:62rem;padding:1rem;margin:0 auto';
 const h=document.createElement('h2'),list=document.createElement('div');
 box.append(h,list);
 main.append(box);
 const index=fetch('/'+lang+'/index.json').then(r=>r.json());
 async function show(val){
  const q=val.trim().slice(0,160);
  list.replaceChildren();h.textContent='';
  if(!q)return;
  try{
   const words=q.toLowerCase().split(/\s+/);
   const hits=(await index).filter(([url,t,text])=>words.every(w=>(t+' '+text).toLowerCase().includes(w)));
   hits.sort((a,b)=>Number(b[1].toLowerCase().includes(q.toLowerCase()))-Number(a[1].toLowerCase().includes(q.toLowerCase())));
   h.textContent=hits.length+(no?' treff for «':' results for “')+q+(no?'»':'”');
   for(const [url,t] of hits){
    const a=document.createElement('a');a.href=url;a.textContent=t;
    a.style.cssText='display:block;padding:.7rem 0;border-bottom:1px solid #999;text-decoration:underline;font-size:1.2rem';
    list.append(a);
   }
  }catch{ h.textContent=no?'Søket er utilgjengelig.':'Search unavailable.'; }
 }
 show(new URLSearchParams(location.search).get('q')||'');
 window.addEventListener('input',e=>{if(e.target.matches('main input'))show(e.target.value)},true);
});
})();
</script>
HTML;
    if(!$searchPage && str_contains($html,'<script>')){
        $pos=strpos($html,'<script>')+8;
        $html=substr_replace($html,substr($nav,8,-9)."\n",$pos,0);
    }else{
        $html=str_replace('</head>',$nav.'</head>',$html);
    }
    header('Content-Length: '.strlen($html));
    if($_SERVER['REQUEST_METHOD']!=='HEAD')echo $html;
    exit;
}
if(isset($_SERVER['HTTP_RANGE'])&&preg_match('/^bytes=([0-9]+)-([0-9]*)$/',$_SERVER['HTTP_RANGE'],$m)){
    $a=(int)$m[1]; $b=$m[2]===''?$size-1:min($size-1,(int)$m[2]);
    if($a>$b){http_response_code(416);exit;}
    header("Content-Range: bytes $a-$b/$size");http_response_code(206);
    $start+=$a;$size=$b-$a+1;
}
header('Accept-Ranges: bytes');
header('Content-Length: '.$size);
if($_SERVER['REQUEST_METHOD']==='HEAD')exit;
if(fseek($fp,$start)!==0){http_response_code(500);exit;}
while($size>0&&!feof($fp)){
    $chunk=fread($fp,min(65536,$size));
    if($chunk===false||$chunk==='')break;
    echo $chunk; $size-=strlen($chunk);
}
