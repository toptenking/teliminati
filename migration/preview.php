<?php
// Only the temporary preview uses this access gate. No user paths are opened.
header('X-Robots-Tag: noindex, nofollow, noarchive');
header('Cache-Control: private, no-store');
header('X-Content-Type-Options: nosniff');
header('Referrer-Policy: no-referrer');
header("Content-Security-Policy: default-src 'self'; style-src 'self' 'unsafe-inline'; font-src 'self' https://fonts.gstatic.com data:; img-src 'self' data:; frame-src https://open.spotify.com https://www.youtube.com https://www.youtube-nocookie.com; frame-ancestors 'none'; form-action 'self'; base-uri 'none'");
$base='/teliminati-test/';
$dir=__DIR__.'/../../teliminati-stage/';
$state=json_decode(file_get_contents($dir.'active.json'),true,512,JSON_THROW_ON_ERROR);
$key=$_POST['review']??$_COOKIE['telpreview']??'';
if(!is_string($key)||!in_array(hash('sha256',$key),$state['keys'],true)||time()>$state['expires']){
    http_response_code(403);
    exit('<!doctype html><html lang="no"><meta charset="utf-8"><title>Privat forhåndsvisning</title><form method="post"><label>Testnøkkel <input type="password" name="review" autocomplete="off"></label><button>Åpne testversjonen</button></form></html>');
}
if(isset($_POST['review'])){
    setcookie('telpreview',$key,['expires'=>$state['expires'],'path'=>$base,'secure'=>true,'httponly'=>true,'samesite'=>'Lax']);
    header('Location: '.$base.'no',true,303);
    exit;
}
$path=parse_url($_SERVER['REQUEST_URI'],PHP_URL_PATH);
if(!str_starts_with($path,$base)){http_response_code(404);exit;}
$route='/'.trim(substr($path,strlen($base)),'/');
if($route==='/'){header('Location: '.$base.'en',true,302);exit;}
$release=$dir.$state['version'];
$data=json_decode(file_get_contents($release.'.json'),true,512,JSON_THROW_ON_ERROR);
if(isset($data['redirects'][$route])){
    [$code,$target,$query]=$data['redirects'][$route];
    header('Location: '.rtrim($base,'/').$target.($query?'?'.$query:''),true,$code);
    exit;
}
if(!isset($data['routes'][$route])){
    http_response_code(404);
    exit('<h1>404</h1><a href="/teliminati-test/no">Forsiden</a> · <a href="/teliminati-test/en">Home</a>');
}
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
