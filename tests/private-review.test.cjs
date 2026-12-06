'use strict';
const assert=require('node:assert/strict');
const {test}=require('node:test');
const {deflateRawSync}=require('node:zlib');
const {createHash}=require('node:crypto');
const {readZip,openReview,resolveLocal,rewriteCss,validRasterDataUri,localImage,localSrcset,crc32,pageLabel,visiblePages,archiveVersion,normalizeSearch,pageBookmark,bookmarkTarget,siteNavigationTarget,visualState,navigationHistory,officialPageTitle,officialPaginationNumber}=require('../site/private-review.js');
const prefix='raw_import/example--aabbccdd/clean/', p1=prefix+'pages/'+'1'.repeat(24)+'.html',p2=prefix+'pages/'+'2'.repeat(24)+'.html',css=prefix+'assets/'+'3'.repeat(24)+'.css',img=prefix+'assets/'+'4'.repeat(24)+'.gif';
function zip(rows,{deflate=true}={}){const local=[],cd=[];let off=0;for(const [name,value] of rows){const n=Buffer.from(name),raw=Buffer.from(value),data=deflate?deflateRawSync(raw):raw,crc=crc32(raw),h=Buffer.alloc(30),c=Buffer.alloc(46);h.writeUInt32LE(0x04034b50);h.writeUInt16LE(20,4);h.writeUInt16LE(deflate?8:0,8);h.writeUInt32LE(crc,14);h.writeUInt32LE(data.length,18);h.writeUInt32LE(raw.length,22);h.writeUInt16LE(n.length,26);c.writeUInt32LE(0x02014b50);c.writeUInt16LE(20,4);c.writeUInt16LE(20,6);c.writeUInt16LE(deflate?8:0,10);c.writeUInt32LE(crc,16);c.writeUInt32LE(data.length,20);c.writeUInt32LE(raw.length,24);c.writeUInt16LE(n.length,28);c.writeUInt32LE(off,42);local.push(h,n,data);cd.push(c,n);off+=h.length+n.length+data.length;}const end=Buffer.alloc(22),central=Buffer.concat(cd);end.writeUInt32LE(0x06054b50);end.writeUInt16LE(rows.length,8);end.writeUInt16LE(rows.length,10);end.writeUInt32LE(central.length,12);end.writeUInt32LE(off,16);return Buffer.concat([...local,central,end]);}
function fixture(){const one=`<!doctype html><html lang="ru"><head><title>Страница 1</title><link rel="stylesheet" href="../assets/${'3'.repeat(24)}.css"><link rel="prefetch" href="https://untrusted.invalid/a"><meta http-equiv="refresh" content="0;url=https://untrusted.invalid"><script>parent.document.body.textContent='BAD'</script></head><body style="min-height:2500px" bgcolor="#ffffff" background="../assets/${'4'.repeat(24)}.gif"><h1 id="one">Русский текст</h1><a id="next" href="${'2'.repeat(24)}.html#target">Далее</a><table><tr><td id="legacy-bg" background="../assets/${'4'.repeat(24)}.gif">Фон</td><td id="external-bg" background="https://untrusted.invalid/bg">Нет фона</td></tr></table><img id="responsive" src="../assets/${'4'.repeat(24)}.gif" srcset="../assets/${'4'.repeat(24)}.gif 1x, https://untrusted.invalid/x 2x"><a id="top-link" href="#top">Наверх</a><a id="missing-anchor" href="#missing">Недоступный якорь</a><a id="legacy-hash-link" href="#s301">Старый якорь</a><a name="#s301" id="legacy-hash-target" style="display:block;margin-top:450px">Цель старого якоря</a><a id="external" href="https://untrusted.invalid">Внешний</a><img id="image" src="../assets/${'4'.repeat(24)}.gif"><img id="external-image" src="https://untrusted.invalid/x" onerror="alert(1)"><img id="missing-img" data-archive-missing="true" alt="Утраченная иллюстрация" src="../assets/444444444444444444444444.gif"><a id="image-navigation" href="222222222222222222222222.html"><img data-archive-missing="true" src="../assets/444444444444444444444444.gif"></a><a id="lost-image-navigation"><img data-archive-missing="true" alt="Архивная кнопка" src="../assets/444444444444444444444444.gif"></a><h7 id="legacy-h7">Сохранённый нестандартный заголовок</h7><p id="clip-text" style="width:125px;height:12px;line-height:20px;overflow:hidden">Это длинная строка текста, которую старый блок обрезает.</p><div id="clip-nested" style="width:180px;height:20px;overflow:hidden"><table><tr><td><p>Вложенное содержимое инструкции.<br>Вторая строка пояснения.<br>Третья строка пояснения.</p></td></tr></table></div><div id="clip-outer" style="width:180px;height:30px;overflow:hidden"><p id="clip-inner" style="height:16px;overflow:hidden;margin:0">Начало вложенного блока.<br>Его продолжение.<br>И заключительная строка.</p></div><p id="clip-nowrap" style="width:125px;height:20px;line-height:20px;overflow:hidden;white-space:nowrap">Длинная подпись меню должна целиком переноситься на несколько строк.</p><div id="clip-decoration" style="width:180px;height:20px;overflow:hidden">Короткая подпись<img src="../assets/444444444444444444444444.gif" style="display:block;width:60px;height:80px"></div><div id="clip-sprite" style="width:180px;height:20px;overflow:hidden;text-indent:-9999px">Служебная подпись спрайта</div><details id="legacy-details" open><summary>Раздел</summary><p>Текст раздела</p></details><div id="hidden-legacy" hidden>Скрытый блок</div><hr id="old-hr" noshade><div id="wide-legacy" style="width:2200px;height:20px;overflow:hidden;background-color:#000;color:#000;font-size:9px"><p>Длинный русский текст</p></div><iframe src="https://untrusted.invalid"></iframe></body></html>`;const two='<html lang="ja"><body><h1 id="target">第二ページ</h1><a id="back" href="'+ '1'.repeat(24)+'.html#one">Назад</a></body></html>';const page=(p,title,status,text)=>({path:p,title,status,scope:'example.jp/',visual:{placeholderImages:p===p1?1:0,emptyCssReferences:0},outputSha256:createHash('sha256').update(text).digest('hex')});const m={version:1,status:'private-review-only',pages:[page(p1,'Страница 1','translated',one),page(p2,'','no-compatible-edition',two)]};return [['review-manifest.json',JSON.stringify(m)],[p1,one],[p2,two],[css,'h1{color:rgb(17, 34, 51);background-image:url('+ '4'.repeat(24)+'.gif)} @import "https://untrusted.invalid/x.css";'],[img,Buffer.from('R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7','base64')]];}
module.exports={zip,fixture,p1,p2};
if(require.main===module || process.env.NODE_TEST_CONTEXT){
 test('private archive stored and deflated with exact page hashes',async()=>{for(const deflate of [true,false]){const r=await openReview(zip(fixture(),{deflate}));assert.equal(r.pages.size,2);assert.equal(r.entries.size,5);}});
 test('reject duplicates, unknown paths and traversal',async()=>{for(const path of [p1,'../escape.html','raw_import/x/clean/pages/../../test.html'])await assert.rejects(readZip(zip([...fixture(),[path,'bad']])));});
 test('reject changed page even if ZIP CRC is valid',async()=>{const r=fixture();r[1][1]+='changed';await assert.rejects(openReview(zip(r)),/SHA-256/);});
 test('reject corrupted CRC or truncated ZIP',async()=>{const b=zip(fixture(),{deflate:false});b[30+Buffer.byteLength('review-manifest.json')+3]^=1;await assert.rejects(readZip(b),/Контрольная сумма/);await assert.rejects(readZip(b.subarray(0,b.length-3)));});
 test('title fallback and combined filters',()=>{const a={title:'  ',displayTitle:'Турнир кланов',scope:'example.jp/',status:'translated',url:'https://example.jp/tournament'},b={title:'第二ページ',scope:'example.jp/',status:'no-compatible-edition',url:'https://example.jp/2'};assert.equal(pageLabel(a,'  Турнир   кланов  '),'Турнир кланов');assert.equal(pageLabel(a),a.url);assert.equal(pageLabel(b,'Ignored'),b.title);assert.deepEqual(visiblePages([a,b],'турнир','','ru'),[a]);assert.deepEqual(visiblePages([a,b],'','example.jp/','jp'),[b]);assert.deepEqual(visiblePages([a,b],'турнир','','jp'),[]);assert.deepEqual(visiblePages([a,b],'tournament'),[a]);});
 test('body search and release identity',()=>{const a={title:'A',scope:'a.jp/',status:'translated'},b={title:'B',scope:'b.jp/',status:'no-compatible-edition'};const text=p=>p===a?'Текст   о турнире':'第二ページ';assert.deepEqual(visiblePages([a,b],'о турнире'),[]);assert.deepEqual(visiblePages([a,b],'О ТУРНИРЕ','','ru',text),[a]);assert.deepEqual(visiblePages([a,b],'турнире','','jp',text),[]);assert.equal(normalizeSearch('  Е\u0308  '),'ё');const x='a'.repeat(64),y='b'.repeat(64);assert.equal(archiveVersion(x,x,y),'current-baseline');assert.equal(archiveVersion(y,x,y),'current-extended');assert.equal(archiveVersion('','', ''),'other');});
 test('official page names use translated breadcrumbs and news titles, not generic document titles',()=>{
 assert.equal(officialPageTitle('Pandora Saga','Адепт ＞ Профессии ＞ Главная','','https://pandorasaga.com/gamedata/gamedata2_3.html'),'Адепт · /gamedata/gamedata2_3.html');
 assert.equal(officialPageTitle('Pandora Saga','Объявления ＞ Главная',' Новые   предметы ','http://pandorasaga.com/top/information_detail.action?id=1'),'Новые предметы · /top/information_detail.action?id=1');
 assert.equal(officialPageTitle('Pandora Saga','','','http://pandorasaga.com/'),'Входная заставка');
 assert.equal(officialPageTitle('Pandora Saga','Карта сайта','','https://example.jp/private'),'Карта сайта');
 });
 test('official pager numbers require the same verified list and the same remaining query',()=>{
  const page=url=>({scope:'pandorasaga.com/',url}),route='/community/screen_shot_list.action';
  const from=page('https://pandorasaga.com'+route+'?page=2&category=all&view=grid');
  assert.equal(officialPaginationNumber(from,page('http://pandorasaga.com'+route+'?view=grid&category=all&page=3')),'3');
  for(const name of ['screen_shot','fansite']){
   const base='http://pandorasaga.com/community/'+name+'_list.action';
   assert.equal(officialPaginationNumber(page(base),page(base+'?page=2')),'2');
   assert.equal(officialPaginationNumber(page(base+'?page=2'),page(base)),'','an omitted page must not be guessed as page 1');
  }
  for(const query of ['page=3&category=other&view=grid','page=3&category=all','page=3&category=all&view=grid&x=1'])
   assert.equal(officialPaginationNumber(from,page('https://pandorasaga.com'+route+'?'+query)),'');
  const duplicate=page('https://pandorasaga.com'+route+'?category=a&category=b&page=2');
  assert.equal(officialPaginationNumber(duplicate,page('https://pandorasaga.com'+route+'?page=3&category=a&category=b')),'3');
  assert.equal(officialPaginationNumber(duplicate,page('https://pandorasaga.com'+route+'?page=3&category=b&category=a')),'','repeated non-page values keep their original order');
 });
 test('official pager numbers reject ambiguous pages, foreign routes and unverified scopes',()=>{
  const base='https://pandorasaga.com/community/fansite_list.action',page=url=>({scope:'pandorasaga.com/',url});
  for(const query of ['page=0','page=-1','page=01','page=1.5','page=1e2','page=+2','page=','page=2&page=2','page=9007199254740992']){
   assert.equal(officialPaginationNumber(page(base),page(base+'?'+query)),'',query);
   assert.equal(officialPaginationNumber(page(base+'?'+query),page(base+'?page=3')),'',query);
  }
  for(const url of ['https://foreign.invalid/community/fansite_list.action?page=3','https://www.pandorasaga.com/community/fansite_list.action?page=3',
   'https://pandorasaga.com:8443/community/fansite_list.action?page=3','https://user:pass@pandorasaga.com/community/fansite_list.action?page=3',
   'ftp://pandorasaga.com/community/fansite_list.action?page=3','https://pandorasaga.com/community/screen_shot_list.action?page=3',
   'https://pandorasaga.com/top/information_list.action?page=3','javascript:alert(1)'])assert.equal(officialPaginationNumber(page(base),page(url)),'',url);
  for(const scope of ['fan.example/','pandorasaga.com/community/','www.pandorasaga.com/']){
   assert.equal(officialPaginationNumber({...page(base),scope},page(base+'?page=3')),'');
   assert.equal(officialPaginationNumber(page(base),{...page(base+'?page=3'),scope}),'');
  }
  assert.equal(officialPaginationNumber(page(base),undefined),'');
 });
 test('navigation history preserves fragments, discards forward branch and caps memory',()=>{
 const h=navigationHistory(3);assert.equal(h.move(-1),null);assert(h.visit(p1));assert(!h.visit(p1));assert(h.visit(p2,'target'));assert(h.visit(p2,'top'));assert.deepEqual(h.move(-1),{path:p2,fragment:'target'});assert.deepEqual(h.move(-1),{path:p1,fragment:''});assert.equal(h.move(-1),null);assert.deepEqual(h.move(1),{path:p2,fragment:'target'});assert(h.visit(p1,'other'));assert(!h.canMove(1));assert(h.visit(p2));assert.deepEqual(h.move(-1),{path:p1,fragment:'other'});assert.deepEqual(h.move(-1),{path:p2,fragment:'target'});assert.equal(h.move(-1),null);h.clear();assert(!h.canMove(1));assert(!h.canMove(-1));
 });
 test('visual filter distinguishes recorded gaps, no recorded gaps and unknown metadata',()=>{
 const a={visual:{placeholderImages:1,emptyCssReferences:0}},b={visual:{placeholderImages:0,emptyCssReferences:2}},c={visual:{placeholderImages:0,emptyCssReferences:0}},d={},e={visual:{placeholderImages:-1,emptyCssReferences:0}};
 assert.equal(visualState(a),'missing');assert.equal(visualState(b),'missing');assert.equal(visualState(c),'no-reported-missing');assert.equal(visualState(d),'unknown');assert.equal(visualState(e),'unknown');assert.deepEqual(visiblePages([a,b,c,d,e],'','','',null,'missing'),[a,b]);assert.deepEqual(visiblePages([a,b,c,d,e],'','','',null,'unknown'),[d,e]);
 });
 test('opaque local page bookmarks are exact and unambiguous',()=>{const pages=new Map([[p1,{}],[p2,{}]]);assert.equal(pageBookmark(p1),'#page='+ '1'.repeat(24));assert.equal(bookmarkTarget(pages,pageBookmark(p2)),p2);assert.equal(bookmarkTarget(pages,'#site='+ '2'.repeat(24)),p2);for(const hash of ['','#page=../x','#page='+ '3'.repeat(24),'#page='+ '1'.repeat(24)+'&external=x'])assert.equal(bookmarkTarget(pages,hash),null);assert.equal(pageBookmark('https://example.jp/a'), '');pages.set(p1.replace('example--aabbccdd','other--aabbccdd'),{});assert.equal(bookmarkTarget(pages,pageBookmark(p1)),null);});
 test('site navigation prefers a usable root over a deep page and keeps the official site-map entry',()=>{
 const entry=(id,url,extra={})=>({path:prefix+'pages/'+id.repeat(24)+'.html',scope:'example.jp/blog/',status:'translated',url,capture:'20100101000000',visual:{placeholderImages:0},...extra});
 const deep=entry('a','https://example.jp/blog/entry-1.html'),root=entry('b','http://example.jp/blog/',{visual:{placeholderImages:25}}),index=entry('c','https://example.jp/blog/index.html'),query=entry('d','https://example.jp/blog/?month=1'),foreign=entry('e','https://other.jp/blog/');
 const pages=new Map([deep,root,index,query,foreign].map(p=>[p.path,p]));
 assert.equal(siteNavigationTarget(pages,root.scope,'a'.repeat(24)).path,root.path);
 pages.delete(root.path);assert.equal(siteNavigationTarget(pages,deep.scope,'a'.repeat(24)).path,index.path);
 index.sourceLimit={reason:'login'};assert.equal(siteNavigationTarget(pages,deep.scope,'a'.repeat(24)).path,deep.path);
 pages.delete(index.path);assert.equal(siteNavigationTarget(pages,deep.scope,'a'.repeat(24)).path,deep.path);
 assert.equal(siteNavigationTarget(pages,'missing.jp/'),null);assert.equal(siteNavigationTarget(pages,''),null);
 const splash=entry('1','https://pandorasaga.com/',{scope:'pandorasaga.com/'}),map=entry('2','http://pandorasaga.com/support/support6_1.html',{scope:splash.scope,visual:{placeholderImages:30}});
 assert.equal(siteNavigationTarget(new Map([splash,map].map(p=>[p.path,p])),splash.scope,'1'.repeat(24)).path,map.path);
 const homepage=entry('5','https://pandorasaga.com/index.action',{scope:splash.scope,visual:{placeholderImages:40}});
 const portal=new Map([splash,map,homepage].map(p=>[p.path,p]));
 assert.equal(siteNavigationTarget(portal,splash.scope,'2'.repeat(24)).path,homepage.path);
 assert.equal(officialPageTitle('Pandora Saga','','Название первой новости',homepage.url),'Главная страница');
 homepage.sourceLimit={reason:'login'};assert.equal(siteNavigationTarget(portal,splash.scope).path,map.path);
 delete homepage.sourceLimit;homepage.status='no-compatible-edition';assert.equal(siteNavigationTarget(portal,splash.scope).path,map.path);
 const article=entry('3','https://example.jp/post.html',{scope:'example.jp/post.html'}),fakeIndex=entry('4','https://example.jp/post.html/index.html',{scope:article.scope});
 assert.equal(siteNavigationTarget(new Map([fakeIndex,article].map(p=>[p.path,p])),article.scope,'4'.repeat(24)).path,article.path);
 });
 test('site visits restore only a surviving page of the selected site with a copied bounded scroll position',()=>{
 const root={path:p1,scope:'example.jp/',status:'translated',url:'https://example.jp/'},deep={path:p2,scope:root.scope,status:'translated',url:'https://example.jp/deep.html'},other={path:p1.replace('example--aabbccdd','other--aabbccdd'),scope:'other.jp/',status:'translated',url:'https://other.jp/'};
 const pages=new Map([root,deep,other].map(p=>[p.path,p]));const visit={path:p2,fragment:'section',position:{x:12,y:600}};
 const target=siteNavigationTarget(pages,root.scope,'',visit);assert.deepEqual(target,visit);assert.notEqual(target.position,visit.position);
 assert.equal(siteNavigationTarget(pages,root.scope,'',{path:other.path}).path,p1);
 pages.delete(p2);assert.equal(siteNavigationTarget(pages,root.scope,'',visit).path,p1);
 assert.equal(siteNavigationTarget(pages,root.scope,'',{path:p1,position:{x:NaN,y:500}}).position,null);
 assert.deepEqual(siteNavigationTarget(pages,root.scope,'',{path:p1,position:{x:Infinity,y:-20}}).position,null);
 assert.deepEqual(siteNavigationTarget(pages,root.scope,'',{path:p1,position:{x:1e12,y:-20}}).position,{x:10000000,y:0});
 });
 test('legacy images and responsive candidates resolve only to local image members',()=>{
 const get=p=>'blob:fixture/'+p,rel='../assets/'+ '4'.repeat(24)+'.gif';
 assert.equal(localImage(p1,rel,get),get(img));
 for(const ref of ['https://untrusted.invalid/x','../assets/'+ '3'.repeat(24)+'.css','javascript:alert(1)','../assets/'+ '5'.repeat(24)+'.woff'])assert.equal(localImage(p1,ref,get),'');
 assert.equal(localSrcset(p1,rel+' 1x, https://untrusted.invalid/x 2x, '+rel+' 320w, '+rel+' 0x, '+rel+' 1x garbage',get),get(img)+' 1x, '+get(img)+' 320w');
});
 test('local links and CSS only resolve within archive',()=>{assert.deepEqual(resolveLocal(p1,'../assets/'+ '3'.repeat(24)+'.css'),{path:css,fragment:''});assert.deepEqual(resolveLocal(p1,'#one'),{path:p1,fragment:'one'});for(const s of ['https://example.jp','//example.jp','javascript:alert(1)','../../../../../../../etc/passwd','%2e%2e/x','\\x'])assert.equal(resolveLocal(p1,s),null);const result=rewriteCss(`@import "${'3'.repeat(24)}.css";a{background:url(https://evil.invalid/x);border-image:url(blob:foreign);list-style:url(${ '4'.repeat(24)}.gif)}`,css,p=>'local:'+p);assert(result.includes('local:'+css));assert(result.includes('local:'+img));assert(!result.includes('evil.invalid'));assert(!result.includes('blob:foreign'));});
 test('CSS retains bounded signature-checked raster data URLs but never imports them',()=>{
  const uri=(type,bytes)=>'data:image/'+type+';base64,'+Buffer.from(bytes).toString('base64');
  const png=uri('png',Buffer.from([137,80,78,71,13,10,26,10])),gif=uri('gif','GIF89a'),jpeg=uri('jpeg',Buffer.from([255,216,255])),webp=uri('webp','RIFF\x04\x00\x00\x00WEBP');
  for(const value of [png,gif,jpeg,webp]){
   assert.equal(validRasterDataUri(value),value);
   assert.equal(rewriteCss('a{background:url("'+value+'")} ',css,()=>''),'a{background:url("'+value+'")} ');
   for(const declaration of ['@import url("'+value+'");','@IMPORT/* ; { } */url('+value+');','@import "'+value+'";'])assert(!rewriteCss(declaration,css,()=>'').includes('data:'));
   assert.equal(localImage(p1,value,()=>''),'');
  }
  for(const value of [png.replace('image/png','image/gif'),gif.replace('base64,','base64,\n'),gif+'#fragment',gif.replace('image/gif','image/gif;charset=utf-8'),gif.replace('data:','DATA:'),gif.slice(0,-1),uri('svg+xml','<svg/>'),uri('png','<script>alert(1)</script>'),'data:image/jpeg;base64,/9j/AA==extra','data:image/png;base64,abc='])assert.equal(validRasterDataUri(value),'');
  const bytes=Buffer.alloc(1048576);Buffer.from('GIF89a').copy(bytes);assert(validRasterDataUri(uri('gif',bytes)));
  assert.equal(validRasterDataUri(uri('gif',Buffer.concat([bytes,Buffer.from([0])]))),'');
 });
}

test('expanded reader accepts a bounded large manifest and still rejects oversized payloads',()=>{
 const cloud=require('../site/reader-cloud.js'),limit=192*1024*1024;
 const manifest=(bytes,chunk=512*1024)=>{
  const parts=[];for(let left=bytes+16;left>0;){const size=Math.min(left,chunk);parts.push({file:'part-'+String(parts.length).padStart(3,'0')+'.bin',bytes:size,sha256:'a'.repeat(64)});left-=size;}
  return {version:1,algorithm:'RSA-OAEP-3072-SHA256+A256GCM',zipSha256:'b'.repeat(64),zipBytes:bytes,ciphertextSha256:'c'.repeat(64),ciphertextBytes:bytes+16,
   wrappedKey:Buffer.alloc(384).toString('base64'),nonce:Buffer.alloc(12).toString('base64'),filename:'Pandora-Saga-RU-Private-Review-large.zip',pages:390,translated:390,parts};
 };
 for(const size of [76_671_605,limit])assert.equal(cloud.validate(manifest(size)).zipBytes,size);
 for(const chunk of [192*1024,384*1024])assert.equal(cloud.validate(manifest(76_671_605,chunk)).zipBytes,76_671_605);
 assert.throws(()=>cloud.validate(manifest(limit,384*1024)),/манифест/);
 assert.throws(()=>cloud.validate(manifest(limit+1)),/манифест/);
 const oversizedPart=manifest(2*1024*1024);oversizedPart.parts=[{file:'part-000.bin',bytes:oversizedPart.ciphertextBytes,sha256:'a'.repeat(64)}];assert.throws(()=>cloud.validate(oversizedPart),/часть/);
 const badTag=manifest(limit);badTag.ciphertextBytes--;assert.throws(()=>cloud.validate(badTag),/манифест/);
});

test('cloud release decrypts only with the correct nonextractable RSA key and authenticated bytes',async()=>{
 const {encryptedFixture}=require('./reader-cloud-fixture.cjs');
 const cloud=require('../site/reader-cloud.js'),clear=zip(fixture());
 const f=encryptedFixture(clear),key=await cloud.importKey(f.pem);
 assert.equal(key.extractable,false);
 assert.deepEqual(Buffer.from(await cloud.decrypt(f.manifest,f.cipher,key)),clear);
 const corrupt=Buffer.from(f.cipher);corrupt[0]^=1;
 await assert.rejects(cloud.decrypt(f.manifest,corrupt,key),/повреждена/);
 await assert.rejects(cloud.importKey('not a private key'));
 const bad=structuredClone(f.manifest);bad.parts[0].file='../secret.bin';assert.throws(()=>cloud.validate(bad));
 const wrong=encryptedFixture(clear);await assert.rejects(cloud.decrypt(f.manifest,f.cipher,await cloud.importKey(wrong.pem)),/Ключ не подходит/);
});

test('cloud fetch caps decoded response bytes rather than encoded HTTP Content-Length',async()=>{
 const http=require('node:http'),{gzipSync}=require('node:zlib'),{randomBytes}=require('node:crypto');
 const cloud=require('../site/reader-cloud.js'),raw=randomBytes(4096),encoded=gzipSync(raw);
 assert(encoded.length>raw.length);
 const server=http.createServer((req,res)=>{res.writeHead(200,{'Content-Encoding':'gzip','Content-Length':encoded.length});res.end(encoded);});
 await new Promise(resolve=>server.listen(0,'127.0.0.1',resolve));
 try{
  const url='http://127.0.0.1:'+server.address().port+'/part-000.bin';
  assert.deepEqual(Buffer.from(await cloud.boundedFetch(url,raw.length)),raw);
  await assert.rejects(cloud.boundedFetch(url,raw.length-1),/part-000.bin: распакованный ответ превышает/);
 }finally{server.closeAllConnections();await new Promise(resolve=>server.close(resolve));}
});

test('encrypted cache revalidates the bytes and remote manifest before reuse',async()=>{
 const {encryptedFixture}=require('./reader-cloud-fixture.cjs');
 const cloud=require('../site/reader-cloud.js'),clear=zip(fixture()),f=encryptedFixture(clear),key=await cloud.importKey(f.pem);
 const record={version:1,manifest:f.manifest,cipher:new Uint8Array(f.cipher)};
 const cached=await cloud.cachedRelease(record,key,f.manifest);
 assert.equal(cached.cached,true);assert.deepEqual(Buffer.from(await cached.blob.arrayBuffer()),clear);
 const other=encryptedFixture(clear,f.pair);await assert.rejects(cloud.cachedRelease(record,key,other.manifest),/другая версия/);
 record.cipher[0]^=1;await assert.rejects(cloud.cachedRelease(record,key),/повреждена/);
});

test('malformed PKCS8 reports a reader-specific error rather than a bare WebCrypto exception',async()=>{
 const cloud=require('../site/reader-cloud.js');
 await assert.rejects(cloud.importKey('-----BEGIN PRIVATE KEY-----\nAQID\n-----END PRIVATE KEY-----'),/Не удалось прочитать RSA-ключ просмотрщика/);
});

test('group order and private reader state validation',()=>{
 const {orderedGroups,safeReaderState}=require('../site/private-review.js');
 const rows=[{g:'Новости',id:1},{g:'Игровые данные',id:2},{g:'Новости',id:3}];
 assert.deepEqual(orderedGroups(rows,x=>x.g,['Игровые данные','Новости']).flatMap(g=>g[1]).map(x=>x.id),[2,1,3]);
 const id='a'.repeat(24);assert.deepEqual(safeReaderState({version:1,last:'invalid',favorites:[id,id,'bad']}),{version:1,last:'',favorites:[id]});
 assert.deepEqual(safeReaderState({version:2,last:id}),{version:1,last:'',favorites:[]});
});

test('multiword search across title and body, bounded snippets, literal find offsets',()=>{const {queryTerms,excerpt,findOffsets}=require('../site/private-review.js');const p={title:'Расы',scope:'official.jp',status:'translated'};assert.deepEqual(queryTerms(' РАСЫ  люди расы '),['расы','люди']);assert.deepEqual(visiblePages([p],'люди расы','','',()=> 'Люди и эльфы'),[p]);assert.deepEqual(visiblePages([p],'расы люди'),[]);assert(excerpt('Начало текста. Люди и эльфы','люди').includes('Люди'));assert.deepEqual(findOffsets('А. а. аб','а.'),[[0,2],[3,5]]);assert.deepEqual(findOffsets('aaaa','a',2),[[0,1],[1,2]]);});

test('history stores bounded per-entry scroll positions and keeps snapshots independent',()=>{const {navigationHistory}=require('../site/private-review.js');const h=navigationHistory(3);h.visit(p1);assert(h.savePosition(p1,12,250));assert(!h.savePosition(p2,12,250));assert(!h.savePosition(p1,NaN,0));h.visit(p2,'target');h.savePosition(p2,0,45);const previous=h.move(-1);assert.deepEqual(previous.position,{x:12,y:250});previous.position.y=999;assert.equal(h.current().position.y,250);assert.deepEqual(h.move(1).position,{x:0,y:45});h.visit(p2,'other');assert.equal(h.current().position,undefined);});

test('historic HTML doctype retains legacy rendering mode without arbitrary source declarations',()=>{const {archiveDoctype}=require('../site/private-review.js');assert.equal(archiveDoctype('<html>'),'');assert.equal(archiveDoctype('<!DOCTYPE HTML>'),'<!doctype html>');assert.equal(archiveDoctype('<!DOCTYPE HTML PUBLIC "-//W3C//DTD HTML 4.01 Transitional//EN">'),'<!DOCTYPE HTML PUBLIC "-//W3C//DTD HTML 4.01 Transitional//EN">');assert(archiveDoctype('<!DOCTYPE html PUBLIC "-//W3C//DTD XHTML 1.0 Transitional//EN" "https://evil.invalid">').includes('www.w3.org'));assert(!archiveDoctype('<!DOCTYPE html PUBLIC "evil" "https://evil.invalid">').includes('evil'));});

// Node has no layout engine. Feed measured geometry to the actual repair routine;
// the corresponding synthetic browser fixture verifies the resulting CSS in CI.
function clippingFixture({nested=true,rect={left:0,top:0,right:90,bottom:45,width:90,height:45},style={},childStyle={},hidden=false}={}){
 const defaults={display:'block',visibility:'visible',opacity:'1',position:'static',textIndent:'0px',transform:'none',clip:'auto',clipPath:'none',overflowX:'hidden',overflowY:'hidden'};
 const attrs=new Map(),outer={childNodes:[],clientWidth:100,clientHeight:16,scrollWidth:100,scrollHeight:45,clientLeft:0,clientTop:0,parentElement:null,
  getBoundingClientRect:()=>({left:0,top:0,right:100,bottom:16,width:100,height:16}),
  getAttribute:k=>attrs.get(k)??null,setAttribute:(k,v)=>attrs.set(k,v),removeAttribute:k=>attrs.delete(k),closest:()=>hidden?outer:null};
 const inner={parentElement:outer,childNodes:[],closest:()=>hidden?outer:null};
 const text={nodeType:3,nodeValue:'Вложенный текст',parentElement:nested?inner:outer};
 if(nested){inner.childNodes=[text];outer.childNodes=[inner];}else outer.childNodes=[text];
 const body={};outer.parentElement=body;
 const doc={body,querySelectorAll:s=>s==='[data-reader-clipped]'?(attrs.has('data-reader-clipped')?[outer]:[]):[outer],
  defaultView:{getComputedStyle:n=>({...defaults,...(n===outer?style:n===inner?childStyle:{})})},
  createTreeWalker:()=>{let done=false;return {nextNode(){if(done)return null;done=true;return text;}};},
  createRange:()=>({selectNodeContents(){},getClientRects:()=>[rect],detach(){}})};
 return {doc,outer};
}
function clippingRepair({adaptive=true,readable=false}={}){
 const fs=require('node:fs'),vm=require('node:vm');
 const source=fs.readFileSync(require.resolve('../site/private-review.js'),'utf8');
 const start=source.indexOf('// Repair only measurable clipping'),end=source.indexOf('function updateLayoutStatus',start);
 assert(start>=0&&end>start,'repair routine boundaries');
 return vm.runInNewContext(source.slice(start,end)+'\nrepairClippedText;',{adaptiveStyle:{checked:adaptive},readingStyle:{checked:readable},NodeFilter:{SHOW_TEXT:4}});
}
test('adaptive repair detects visible nested text crossing a fixed-height clipping box',()=>{
 const {doc,outer}=clippingFixture();assert.equal(clippingRepair()(doc),1);assert.equal(outer.getAttribute('data-reader-clipped'),'y');
});
test('adaptive repair measures outer clipping after expanding an inner text box',()=>{
 const {doc,outer}=clippingFixture(),inner=outer.childNodes[0],attrs=new Map();
 Object.assign(inner,{clientWidth:100,clientHeight:16,scrollWidth:100,scrollHeight:45,clientLeft:0,clientTop:0,
  getBoundingClientRect:()=>({left:0,top:0,right:100,bottom:16,width:100,height:16}),
  getAttribute:k=>attrs.get(k)??null,setAttribute:(k,v)=>attrs.set(k,v),removeAttribute:k=>attrs.delete(k)});
 outer.clientHeight=30;outer.getBoundingClientRect=()=>({left:0,top:0,right:100,bottom:30,width:100,height:30});
 Object.defineProperty(outer,'scrollHeight',{get:()=>attrs.has('data-reader-clipped')?45:16});
 doc.querySelectorAll=s=>s==='[data-reader-clipped]'?[outer,inner].filter(n=>n.getAttribute('data-reader-clipped')):[outer,inner];
 assert.equal(clippingRepair()(doc),2);assert.equal(outer.getAttribute('data-reader-clipped'),'y');assert.equal(inner.getAttribute('data-reader-clipped'),'y');
});
test('adaptive repair does not open a decorative overflow when the visible text fits',()=>{
 const {doc,outer}=clippingFixture({nested:false,rect:{left:0,top:0,right:60,bottom:12,width:60,height:12}});
 assert.equal(clippingRepair()(doc),0);assert.equal(outer.getAttribute('data-reader-clipped'),null);
});
test('adaptive repair leaves hidden, positioned and image-replacement text alone',()=>{
 for(const options of [{hidden:true},{childStyle:{display:'none'}},{childStyle:{visibility:'hidden'}},{childStyle:{opacity:'0'}},{childStyle:{position:'absolute'}},{childStyle:{position:'fixed'}},{childStyle:{textIndent:'-9999px'}},{style:{textIndent:'-9999px'}},{childStyle:{transform:'translateX(-9999px)'}},{childStyle:{clipPath:'inset(50%)'}}]){
  const {doc,outer}=clippingFixture(options);assert.equal(clippingRepair()(doc),0);assert.equal(outer.getAttribute('data-reader-clipped'),null);
 }
});
test('disabling adaptive repair or enabling readable mode clears only repair markers',()=>{
 for(const mode of [{adaptive:false},{readable:true}]){const {doc,outer}=clippingFixture();outer.setAttribute('data-reader-clipped','y');assert.equal(clippingRepair(mode)(doc),0);assert.equal(outer.getAttribute('data-reader-clipped'),null);assert.equal(outer.clientHeight,16);}
});
