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
if($dynamic&&strlen($uri)<8192&&function_exists('curl_init')){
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
