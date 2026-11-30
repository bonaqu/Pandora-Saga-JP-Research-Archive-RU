/* Private archive reader. The selected file is never sent anywhere. */
'use strict';
(() => {
const LIMIT = {zip: 64*1024*1024, total: 128*1024*1024, entry: 16*1024*1024, count: 10000};
const PAGE = /^raw_import\/[a-zA-Z0-9._-]+\/clean\/pages\/[0-9a-f]{24}\.html$/;
const ASSET = /^raw_import\/[a-zA-Z0-9._-]+\/clean\/assets\/(?:[0-9a-f]{24}\.(?:jpg|jpeg|png|gif|webp|ico|css|woff|woff2)|missing\.svg)$/;
const decoder = new TextDecoder('utf-8', {fatal:true});
const fail = msg => {throw new Error(msg)};
const validName = n => n==='review-manifest.json'||n==='OPEN-PRIVATE-REVIEW.html'||PAGE.test(n)||ASSET.test(n);
const CRC_TABLE = Uint32Array.from({length:256},(_,i)=>{for(let k=0;k<8;k++)i=(i>>>1)^((i&1)?0xedb88320:0);return i>>>0});
function crc32(data){let c=0xffffffff;for(const b of data)c=(c>>>8)^CRC_TABLE[(c^b)&255];return (c^0xffffffff)>>>0;}
async function inflate(bytes, expected){
  const reader=new Blob([bytes]).stream().pipeThrough(new DecompressionStream('deflate-raw')).getReader();
  let length=0;const chunks=[];
  try {while(true){const {done,value}=await reader.read();if(done)break;length+=value.length;if(length>expected)fail('Размер распакованных данных превышает заголовок');chunks.push(value);}}
  finally {await reader.cancel().catch(()=>{});}
  if(length!==expected)fail('Неверный размер распакованного файла');const out=new Uint8Array(length);let off=0;for(const chunk of chunks){out.set(chunk,off);off+=chunk.length;}return out;
}
async function readZip(input){
  const b=input instanceof Uint8Array?input:new Uint8Array(input);if(b.length<22||b.length>LIMIT.zip)fail('Неверный размер ZIP');
  const v=new DataView(b.buffer,b.byteOffset,b.byteLength),u16=o=>v.getUint16(o,true),u32=o=>v.getUint32(o,true);
  let end=-1;for(let i=b.length-22;i>=Math.max(0,b.length-65557);i--)if(u32(i)===0x06054b50&&i+22+u16(i+20)===b.length){end=i;break;}
  if(end<0||u16(end+4)||u16(end+6))fail('Не поддерживается многотомный или повреждённый ZIP');
  const count=u16(end+10),cdSize=u32(end+12),cdOffset=u32(end+16);if(!count||count!==u16(end+8)||count>LIMIT.count||cdOffset+cdSize!==end)fail('Некорректный каталог ZIP');
  let pos=cdOffset,total=0;const records=new Map(),ranges=[];
  for(let i=0;i<count;i++){
    if(pos+46>end||u32(pos)!==0x02014b50)fail('Повреждён центральный каталог');
    const flags=u16(pos+8),method=u16(pos+10),crc=u32(pos+16),compressed=u32(pos+20),size=u32(pos+24),nl=u16(pos+28),xl=u16(pos+30),cl=u16(pos+32),disk=u16(pos+34),local=u32(pos+42);
    if(pos+46+nl+xl+cl>end||!nl||disk||flags&~0x0806||![0,8].includes(method)||size>LIMIT.entry||(total+=size)>LIMIT.total)fail('Неподдерживаемая или слишком большая запись ZIP');
    const name=decoder.decode(b.subarray(pos+46,pos+46+nl));pos+=46+nl+xl+cl;
    if(!validName(name)||records.has(name))fail('Неожиданный или повторяющийся путь в ZIP');
    if(local+30>cdOffset||u32(local)!==0x04034b50||u16(local+6)!==flags||u16(local+8)!==method||u32(local+14)!==crc||u32(local+18)!==compressed||u32(local+22)!==size)fail('Локальный заголовок ZIP не совпадает с каталогом');
    const lnl=u16(local+26),lxl=u16(local+28),start=local+30+lnl+lxl,finish=start+compressed;
    if(start>cdOffset||finish>cdOffset||decoder.decode(b.subarray(local+30,local+30+lnl))!==name||(method===0&&compressed!==size))fail('Повреждённая запись ZIP');
    ranges.push([local,finish]);records.set(name,{method,crc,size,start,finish});
  }
  if(pos!==end)fail('Некорректный размер каталога');ranges.sort((a,b)=>a[0]-b[0]);for(let i=1;i<ranges.length;i++)if(ranges[i][0]<ranges[i-1][1])fail('Перекрывающиеся записи ZIP');
  const entries=new Map();for(const [name,r] of records){const raw=b.subarray(r.start,r.finish),data=r.method===0?raw:await inflate(raw,r.size);if(data.length!==r.size||crc32(data)!==r.crc)fail('Контрольная сумма ZIP не совпала');entries.set(name,data);}
  return entries;
}
async function sha256(data){return Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',data)),b=>b.toString(16).padStart(2,'0')).join('');}
async function openReview(input){
  const entries=await readZip(input),raw=entries.get('review-manifest.json');if(!raw)fail('Нет review-manifest.json');
  const m=JSON.parse(decoder.decode(raw));if(m.version!==1||m.status!=='private-review-only'||!Array.isArray(m.pages)||!m.pages.length||m.pages.length>LIMIT.count)fail('Требуется подготовленный ZIP приватного обзора');
  const pages=new Map();for(const p of m.pages){if(!p||typeof p.path!=='string'||!PAGE.test(p.path)||!entries.has(p.path)||pages.has(p.path)||typeof p.title!=='string'||typeof p.scope!=='string'||!['translated','no-compatible-edition','conflicting-compatible-editions'].includes(p.status)||!/^[a-f0-9]{64}$/.test(p.outputSha256||''))fail('Некорректный манифест страницы');if(await sha256(entries.get(p.path))!==p.outputSha256)fail('SHA-256 страницы не совпал');pages.set(p.path,p);}
  if([...entries.keys()].filter(n=>PAGE.test(n)).length!==pages.size)fail('Манифест не соответствует инвентарю HTML');
  return {entries,pages};
}
function resolveLocal(base,ref){
  if(typeof ref!=='string')return null;ref=ref.trim();if(!ref||/^[a-z][a-z\d+.-]*:|^\/|\\|[\x00-\x1f\x7f]/i.test(ref))return null;
  const hash=ref.indexOf('#'),fragment=hash<0?'':ref.slice(hash+1),path=hash<0?ref:ref.slice(0,hash);if(path.includes('?')||path.includes('%'))return null;
  if(!path)return {path:base,fragment};const parts=base.split('/').slice(0,-1);for(const token of path.split('/')){if(!token||token==='.')continue;if(token==='..'){if(!parts.length)return null;parts.pop();}else parts.push(token);}return {path:parts.join('/'),fragment};
}
function rewriteCss(css,base,resource){
  // Network access is also denied by the iframe CSP; unresolved/obfuscated references cannot fetch.
  const local=(ref)=>{const r=resolveLocal(base,ref);return r&&ASSET.test(r.path)?resource(r.path)||'':''};
  return css.replace(/url\(\s*(?:"([^"]*)"|'([^']*)'|([^)]*))\s*\)/gi,(_,a,b,c)=>`url("${local((a??b??c??'').trim())}")`).replace(/@import\s+(['"])(.*?)\1/gi,(_,q,s)=>`@import url("${local(s)}")`);
}
if(typeof module!=='undefined'&&module.exports)module.exports={readZip,openReview,resolveLocal,rewriteCss,crc32,sha256};
if(typeof document==='undefined')return;
const el=id=>document.getElementById(id);if(!el('private-review-file'))return;
const file=el('private-review-file'),search=el('private-review-search'),scope=el('private-review-scope'),select=el('private-review-page'),status=el('private-review-status'),details=el('private-review-details'),frame=el('private-review-frame'),controls=el('private-review-controls');
let review=null,blobs=new Map(),generation=0,current=null,viewGeneration=0;
const TYPES={jpg:'image/jpeg',jpeg:'image/jpeg',png:'image/png',gif:'image/gif',webp:'image/webp',ico:'image/x-icon',svg:'image/svg+xml',css:'text/css',woff:'font/woff',woff2:'font/woff2'};
const TAGS=new Set('a abbr address area article aside b big blockquote br button caption center cite code col colgroup dd del details div dl dt em fieldset figcaption figure font footer h1 h2 h3 h4 h5 h6 header hr i img input ins kbd label legend li link main map mark nav ol optgroup option p pre q rp rt ruby s samp section select small span strike strong style sub summary sup table tbody td textarea tfoot th thead time title tr tt u ul var wbr svg g path rect polygon circle ellipse line polyline text symbol use'.split(' '));
const ATTRS=new Set('id class lang dir style title alt width height align valign border bgcolor color face size cellpadding cellspacing colspan rowspan hspace vspace clear bordercolor nowrap type value disabled checked selected name for rows cols maxlength readonly placeholder media role scope summary abbr datetime text alink vlink link marginheight marginwidth leftmargin topmargin coords shape usemap viewbox d points x y x1 y1 x2 y2 cx cy r rx ry fill stroke stroke-width fill-rule clip-rule transform text-anchor font-family font-size preserveaspectratio'.split(' '));
const CSP="default-src 'none'; script-src 'none'; style-src 'unsafe-inline' blob:; img-src blob: data:; font-src blob:; media-src 'none'; connect-src 'none'; object-src 'none'; frame-src 'none'; base-uri 'none'; form-action 'none'";
function clearBlobs(){for(const url of blobs.values())if(url)URL.revokeObjectURL(url);blobs.clear();}
function resource(path){
  if(blobs.has(path))return blobs.get(path);if(!review||!ASSET.test(path)||!review.entries.has(path))return '';
  blobs.set(path,'');const ext=path.split('.').pop();let data=review.entries.get(path);
  if(ext==='css')data=rewriteCss(decoder.decode(data),path,resource);
  const url=URL.createObjectURL(new Blob([data],{type:TYPES[ext]}));blobs.set(path,url);return url;
}
function safeAttrs(node,base){for(const a of [...node.attributes]){const k=a.name.toLowerCase();if(k==='style')node.setAttribute(a.name,rewriteCss(a.value,base,resource));else if(!ATTRS.has(k)&&!k.startsWith('aria-'))node.removeAttribute(a.name);}}
function rootAttrs(raw,tag,base){const match=raw.match(new RegExp('<'+tag+'(?:\\s[^>]*|)>','i'));if(!match)return '';const t=document.createElement('template');t.innerHTML=match[0].replace(new RegExp('^<'+tag,'i'),'<div')+'</div>';const n=t.content.firstElementChild;if(!n)return '';safeAttrs(n,base);return [...n.attributes].map(a=>' '+a.name+'="'+a.value.replace(/&/g,'&amp;').replace(/"/g,'&quot;').replace(/</g,'&lt;')+'"').join('');}
function renderHtml(raw,base){
  const t=document.createElement('template');t.innerHTML=raw;
  for(const node of [...t.content.querySelectorAll('*')]){
    const tag=node.localName.toLowerCase();if(!TAGS.has(tag)){node.remove();continue;}
    const href=node.getAttribute('href')||node.getAttribute('xlink:href'),src=node.getAttribute('src'),rel=(node.getAttribute('rel')||'').toLowerCase();safeAttrs(node,base);
    if(tag==='link'){const r=resolveLocal(base,href);if(rel!=='stylesheet'||!r||!r.path.endsWith('.css')||!resource(r.path)){node.remove();continue;}node.setAttribute('rel','stylesheet');node.setAttribute('href',resource(r.path));}
    if(tag==='style'){node.textContent=rewriteCss(node.textContent,base,resource);}
    if(tag==='img'){const r=resolveLocal(base,src);if(r&&ASSET.test(r.path)&&!r.path.endsWith('.css')&&resource(r.path))node.setAttribute('src',resource(r.path));else node.removeAttribute('src');}
    if(tag==='a'||tag==='area'){const r=resolveLocal(base,href);if(r&&review.pages.has(r.path)){node.setAttribute('href','#');node.setAttribute('data-review-path',r.path);node.setAttribute('data-review-fragment',r.fragment);}}
    if(tag==='use'&&href&&/^#[a-zA-Z0-9_-]+$/.test(href))node.setAttribute('href',href);
    if(['input','textarea','select','button'].includes(tag))node.setAttribute('disabled','');
  }
  const head=document.createElement('div');for(const n of [...t.content.querySelectorAll('style,link,title')])head.append(n);
  const div=document.createElement('div');div.append(t.content);
  return '<!doctype html><html'+rootAttrs(raw,'html',base)+'><head><meta charset="utf-8"><meta http-equiv="Content-Security-Policy" content="'+CSP+'">'+head.innerHTML+'</head><body'+rootAttrs(raw,'body',base)+'>'+div.innerHTML+'</body></html>';
}
function scrollFragment(doc,fragment){if(!fragment){doc.documentElement.scrollTop=0;return;}let id=fragment;try{id=decodeURIComponent(fragment)}catch{}const target=doc.getElementById(id)||[...doc.getElementsByName(id)].find(e=>e.localName==='a');if(target)target.scrollIntoView();}
function show(path,fragment=''){
  if(!review?.pages.has(path))return;const p=review.pages.get(path);current=path;select.value=path;
  details.textContent=(p.status==='translated'?'Русская редакция':'Японский исходник')+' · '+p.scope+(p.capture?' · снимок '+p.capture:'')+(p.sourceLimit?' · ограниченный снимок':'')+(p.visual?' · заглушек: '+p.visual.placeholderImages:'');
  const token=++viewGeneration;frame.onload=()=>{if(token!==viewGeneration)return;const doc=frame.contentDocument;if(!doc)return;doc.addEventListener('click',e=>{const a=e.target.closest?.('a[data-review-path],area[data-review-path]');if(!a)return;e.preventDefault();const dest=a.getAttribute('data-review-path'),part=a.getAttribute('data-review-fragment');if(dest===current)scrollFragment(doc,part);else{scope.value='';search.value='';renderList(dest);show(dest,part);}});scrollFragment(doc,fragment);};
  frame.srcdoc=renderHtml(decoder.decode(review.entries.get(path)),path);frame.hidden=false;
}
function renderList(preferred=current){if(!review)return;const q=search.value.toLocaleLowerCase().trim(),sc=scope.value;const rows=[...review.pages.values()].filter(p=>(!sc||p.scope===sc)&&(!q||(p.title+' '+p.scope+' '+(p.url||'')).toLocaleLowerCase().includes(q)));select.replaceChildren();for(const p of rows){const o=document.createElement('option');o.value=p.path;o.textContent=(p.status==='translated'?'RU · ':'JP · ')+p.title;select.append(o);}if(rows.some(p=>p.path===preferred))select.value=preferred;else if(rows.length)select.value=rows[0].path;status.textContent=`${review.pages.size} HTML · ${[...review.pages.values()].filter(p=>p.status==='translated').length} русских редакций · найдено ${rows.length}`;if(!rows.length){frame.hidden=true;details.textContent='Нет страниц по фильтру';}else if(preferred!==select.value||frame.hidden)show(select.value);}
file.addEventListener('change',async()=>{const token=++generation;++viewGeneration;review=null;current=null;frame.onload=null;frame.srcdoc='';frame.hidden=true;controls.hidden=true;details.textContent='';clearBlobs();if(!file.files.length){status.textContent='Выберите ZIP приватного обзора';return;}try{if(file.files[0].size>LIMIT.zip)fail('ZIP больше 64 МБ');status.textContent='Проверяю ZIP и контрольные суммы…';const next=await openReview(await file.files[0].arrayBuffer());if(token!==generation)return;review=next;scope.replaceChildren(new Option('Все сайты',''));for(const name of [...new Set([...review.pages.values()].map(p=>p.scope))].sort())scope.add(new Option(name,name));search.value='';controls.hidden=false;renderList();}catch(e){if(token===generation)status.textContent='Не удалось открыть: '+e.message;}});
search.addEventListener('input',()=>renderList());scope.addEventListener('change',()=>renderList());select.addEventListener('change',()=>show(select.value));el('private-review-close').addEventListener('click',()=>{file.value='';file.dispatchEvent(new Event('change'));});window.addEventListener('pagehide',clearBlobs);
})();
