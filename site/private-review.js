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
function localImage(base,ref,resource){
  const r=resolveLocal(base,ref);return r&&ASSET.test(r.path)&&/\.(?:jpg|jpeg|png|gif|webp|ico|svg)$/i.test(r.path)?resource(r.path)||'':'';
}
function localSrcset(base,value,resource){
  if(typeof value!=='string')return '';
  const out=[];
  for(const candidate of value.split(',')){
    const parts=candidate.trim().split(/\s+/);if(parts.length>2||!parts[0])continue;
    const d=parts[1]||'';
    if(d&&!(/^[1-9]\d*w$/.test(d)||/^(?:\d+(?:\.\d+)?|\.\d+)x$/.test(d)&&Number(d.slice(0,-1))>0))continue;
    const url=localImage(base,parts[0],resource);if(url)out.push(url+(d?' '+d:''));
  }
  return out.join(', ');
}
// Some captured stylesheets include tiny raster backgrounds directly. Do not
// accept arbitrary data URLs, SVG, MIME parameters or noncanonical base64.
function validRasterDataUri(ref){
  if(typeof ref!=='string'||ref.length>4*Math.ceil(1048576/3)+32)return '';
  const m=/^data:image\/(png|jpeg|gif|webp);base64,([A-Za-z0-9+/]+={0,2})$/.exec(ref);
  if(!m||m[2].length>4*Math.ceil(1048576/3))return '';
  let bytes;try{bytes=atob(m[2]);if(bytes.length>1048576||btoa(bytes)!==m[2])return '';}catch{return '';}
  const magic={png:'\x89PNG\r\n\x1a\n',jpeg:'\xff\xd8\xff'};
  const valid=magic[m[1]]?bytes.startsWith(magic[m[1]]):m[1]==='gif'?/^GIF8[79]a/.test(bytes):bytes.length>=12&&bytes.startsWith('RIFF')&&bytes.slice(8,12)==='WEBP';
  return valid?ref:'';
}
function rewriteCss(css,base,resource){
  // Network access is also denied by the iframe CSP; unresolved/obfuscated references cannot fetch.
  const local=(ref)=>{const r=resolveLocal(base,ref);return r&&ASSET.test(r.path)?resource(r.path)||'':''};
  const context=css.replace(/\/\*[\s\S]*?\*\//g,comment=>' '.repeat(comment.length));
  return css.replace(/url\(\s*(?:"([^"]*)"|'([^']*)'|([^)]*))\s*\)/gi,(_,a,b,c,offset)=>{
    const ref=(a??b??c??'').trim(),start=Math.max(context.lastIndexOf(';',offset),context.lastIndexOf('{',offset),context.lastIndexOf('}',offset));
    const isImport=context.slice(start+1,offset).trim().toLowerCase()==='@import';
    return `url("${(!isImport&&validRasterDataUri(ref))||local(ref)}")`;
  }).replace(/@import\s+(['"])(.*?)\1/gi,(_,q,s)=>`@import url("${local(s)}")`);
}
// Preserve the historical browser layout mode, not arbitrary source markup.
function archiveDoctype(raw){
 const m=String(raw).match(/<!doctype\s+html(?:\s+public\s+["']([^"']+)["'](?:\s+["']([^"']+)["'])?)?\s*>/i);
 if(!m)return '';
 const pub=(m[1]||'').toUpperCase();
 if(pub==='-//W3C//DTD HTML 4.01 TRANSITIONAL//EN')return '<!DOCTYPE HTML PUBLIC "-//W3C//DTD HTML 4.01 Transitional//EN"'+(m[2]?' "http://www.w3.org/TR/html4/loose.dtd"':'')+'>';
 if(pub==='-//W3C//DTD HTML 4.01 FRAMESET//EN')return '<!DOCTYPE HTML PUBLIC "-//W3C//DTD HTML 4.01 Frameset//EN"'+(m[2]?' "http://www.w3.org/TR/html4/frameset.dtd"':'')+'>';
 if(pub==='-//W3C//DTD XHTML 1.0 TRANSITIONAL//EN')return '<!DOCTYPE html PUBLIC "-//W3C//DTD XHTML 1.0 Transitional//EN" "http://www.w3.org/TR/xhtml1/DTD/xhtml1-transitional.dtd">';
 return '<!doctype html>';
}
function pageLabel(p,heading=''){
  const clean=x=>typeof x==='string'?x.replace(/\s+/g,' ').trim().slice(0,240):'';
  return clean(p.title)||clean(heading)||clean(p.url)||clean(p.path)||'Без названия';
}
const SECTION_ORDER=['Главная и прочее','Игровые данные','Руководство новичка','Сообщество','Новости','Магазин','Поддержка','Личный кабинет','Официальный портал'];
function groupedPages(rows,keyOf){
 const groups=new Map();
 for(const p of rows){const key=keyOf(p);if(!groups.has(key))groups.set(key,[]);groups.get(key).push(p);}
 return [...groups];
}
function orderedGroups(rows,keyOf,rank=[]){
 const order=x=>{const i=rank.indexOf(x);return i<0?rank.length:i;};
 return groupedPages(rows,keyOf).sort((a,b)=>order(a[0])-order(b[0])||a[0].localeCompare(b[0],'ru'));
}
function safeReaderState(value){
 const valid=x=>typeof x==='string'&&/^[a-f0-9]{24}$/.test(x);
 if(!value||value.version!==1)return {version:1,last:'',favorites:[]};
 return {version:1,last:valid(value.last)?value.last:'',favorites:Array.isArray(value.favorites)?[...new Set(value.favorites.filter(valid))].slice(0,200):[]};
}
function normalizeSearch(value){return String(value??'').normalize('NFC').replace(/\s+/gu,' ').trim().toLowerCase();}
function visualState(page){
  const v=page?.visual,good=n=>Number.isSafeInteger(n)&&n>=0;
  if(!v||!good(v.placeholderImages)||!good(v.emptyCssReferences))return 'unknown';
  return v.placeholderImages||v.emptyCssReferences?'missing':'no-reported-missing';
}
function officialPageTitle(title,crumb,news,url){
  const clean=x=>typeof x==='string'?x.replace(/\s+/g,' ').trim().slice(0,200):'';
  const label=clean(news)||clean(crumb).split(/[＞>]/)[0].trim();
  let route='';try{const u=new URL(url);if(['pandorasaga.com','www.pandorasaga.com'].includes(u.hostname)&&['http:','https:'].includes(u.protocol))route=u.pathname+u.search;}catch{}
  if(route==='/index.action')return 'Главная страница';
  if(!label&&route==='/')return 'Входная заставка';
  if(label)return label+(route?' · '+route:'');
  return clean(title);
}
// Only the two retained official list pagers use this narrow image-label
// repair. A number comes from a surviving local target, never from cell order.
function officialPaginationUrl(page){
  if(page?.scope!=='pandorasaga.com/'||typeof page.url!=='string')return null;
  let url;try{url=new URL(page.url);}catch{return null;}
  if(!['http:','https:'].includes(url.protocol)||url.hostname!=='pandorasaga.com'||url.port||url.username||url.password||
     !['/community/fansite_list.action','/community/screen_shot_list.action'].includes(url.pathname))return null;
  const numbers=url.searchParams.getAll('page');
  if(numbers.length>1||numbers.length===1&&(!/^[1-9]\d*$/.test(numbers[0])||!Number.isSafeInteger(Number(numbers[0]))))return null;
  return url;
}
function officialPaginationNumber(current,destination){
  const from=officialPaginationUrl(current),to=officialPaginationUrl(destination);
  if(!from||!to||from.pathname!==to.pathname||to.searchParams.getAll('page').length!==1)return '';
  const rest=url=>{const params=new URLSearchParams(url.search);params.delete('page');params.sort();return params.toString();};
  return rest(from)===rest(to)?to.searchParams.get('page'):'';
}
function navigationHistory(limit=256){
  if(!Number.isSafeInteger(limit)||limit<1)throw new Error('Invalid history limit');
  let entries=[],index=-1;
  return {
    visit(path,fragment=''){
      if(entries[index]?.path===path&&entries[index]?.fragment===fragment)return false;
      entries=entries.slice(0,index+1);entries.push({path,fragment});
      if(entries.length>limit)entries.shift();index=entries.length-1;return true;
    },
    savePosition(path,x,y){
      if(entries[index]?.path!==path||!Number.isFinite(x)||!Number.isFinite(y))return false;
      entries[index].position={x:Math.max(-10000000,Math.min(10000000,x)),y:Math.max(0,Math.min(10000000,y))};return true;
    },
    current(){const e=entries[index];return e?{...e,...(e.position?{position:{...e.position}}:{})}:null;},
    canMove(delta){return (delta===-1||delta===1)&&index+delta>=0&&index+delta<entries.length;},
    move(delta){if(!this.canMove(delta))return null;index+=delta;return this.current();},
    clear(){entries=[];index=-1;}
  };
}
function queryTerms(query){return [...new Set(normalizeSearch(query).slice(0,500).split(' ').filter(Boolean))].slice(0,30);}
function visiblePages(pages,query='',site='',language='',bodyText=null,visual=''){
 const terms=queryTerms(query);
 return [...pages].filter(p=>{
  if(site&&p.scope!==site||language&&(language==='ru'?p.status!=='translated':p.status==='translated')||visual&&visualState(p)!==visual)return false;
  const meta=normalizeSearch([p.displayTitle||pageLabel(p),p.scope,p.url||''].join(' '));
  const missing=terms.filter(term=>!meta.includes(term));
  if(!missing.length)return true;
  if(!bodyText)return false;
  const body=normalizeSearch(bodyText(p));return missing.every(term=>body.includes(term));
 });
}
function excerpt(value,query,max=140){
 const s=String(value||'').replace(/\s+/gu,' ').trim(),terms=queryTerms(query);if(!terms.length)return '';
 const lower=s.toLowerCase(),hits=terms.map(t=>lower.indexOf(t)).filter(i=>i>=0);if(!hits.length)return '';
 const start=Math.max(0,Math.min(...hits)-35),end=Math.min(s.length,start+max);
 return (start?'…':'')+s.slice(start,end)+(end<s.length?'…':'');
}
function findOffsets(text,query,limit=500){
 const q=String(query||'').trim();if(!q||q.length>200||limit<=0)return [];
 const escaped=[...q].map(ch=>'.*+?^${}()|[]\\'.includes(ch)?'\\'+ch:ch).join(''),rx=new RegExp(escaped,'giu'),out=[];
 for(const m of String(text).matchAll(rx)){out.push([m.index,m.index+m[0].length]);if(out.length>=limit)break;}
 return out;
}
function archiveVersion(hash,baseline,extended){
  if(hash===extended&&/^[a-f0-9]{64}$/.test(extended))return 'current-extended';
  if(hash===baseline&&/^[a-f0-9]{64}$/.test(baseline))return 'current-baseline';
  return 'other';
}
// Bookmark fragments contain an opaque page ID only, never archive bytes or a source URL.
function pageBookmark(path){
  return typeof path==='string'&&PAGE.test(path)?'#page='+path.slice(-29,-5):'';
}
function bookmarkTarget(pages,hash){
  if(typeof hash!=='string'||!/^#(?:page|site)=[a-f0-9]{24}$/.test(hash))return null;
  const matches=[...pages.keys()].filter(p=>pageBookmark(p)==='#page='+hash.slice(6));
  return matches.length===1?matches[0]:null;
}
function siteNavigationTarget(pages,scope,entryId='',lastVisit=null){
  if(typeof scope!=='string'||!scope)return null;
  // A remembered visit belongs to one site and this verified archive only.
  if(lastVisit&&pages.get(lastVisit.path)?.scope===scope){
    const position=lastVisit.position;
    return {path:lastVisit.path,fragment:typeof lastVisit.fragment==='string'?lastVisit.fragment:'',position:position&&Number.isFinite(position.x)&&Number.isFinite(position.y)?{x:Math.max(-10000000,Math.min(10000000,position.x)),y:Math.max(0,Math.min(10000000,position.y))}:null};
  }
  const configured=bookmarkTarget(pages,'#page='+entryId);
  const rank=p=>{
    let preference=2;
    try{
      const source=new URL(p.url),root=new URL('https://'+scope);
      if(['http:','https:'].includes(source.protocol)&&source.host===root.host&&!source.username&&!source.password&&!source.search&&!source.hash&&!root.username&&!root.password&&!root.search&&!root.hash&&!root.port&&root.host===scope.split('/')[0]){
        const path=source.pathname,base=root.pathname.replace(/\/$/,'');
        if(scope==='pandorasaga.com/')preference=path==='/index.action'?0:path==='/support/support6_1.html'?1:path==='/'?3:2;
        else if(path.replace(/\/$/,'')===base)preference=0;
        else if(!/\.[^/]+$/.test(base)&&['index.html','index.htm','index.php','index.action'].some(name=>path===base+'/'+name))preference=1;
      }
    }catch{}
    return [p.status!=='translated',!!p.sourceLimit,preference,p.path===configured?0:1,Number.isSafeInteger(p.visual?.placeholderImages)?p.visual.placeholderImages:Number.MAX_SAFE_INTEGER];
  };
  const rows=[...pages.values()].filter(p=>p.scope===scope).map(p=>({p,rank:rank(p)}));
  rows.sort((a,b)=>{for(let i=0;i<a.rank.length;i++){const diff=Number(a.rank[i])-Number(b.rank[i]);if(diff)return diff;}return String(b.p.capture||'').localeCompare(String(a.p.capture||''))||a.p.path.localeCompare(b.p.path);});
  return rows.length?{path:rows[0].p.path,fragment:'',position:null}:null;
}
// One explicitly opted-in copy, scoped to this site and browser profile.
async function archiveCache(action,value){
  if(!['get','put','delete'].includes(action))throw new Error('Invalid local cache action');
  if(!globalThis.indexedDB)throw new Error('Локальное хранилище недоступно');
  const db=await new Promise((resolve,reject)=>{const r=indexedDB.open('pandora-private-review-v1',1);let blocked=false;r.onupgradeneeded=()=>{r.result.createObjectStore('archives')};r.onsuccess=()=>{if(blocked)r.result.close();else resolve(r.result);};r.onerror=()=>reject(r.error);r.onblocked=()=>{blocked=true;reject(new Error('Локальное хранилище занято'));};});
  try{return await new Promise((resolve,reject)=>{const tx=db.transaction('archives',action==='get'?'readonly':'readwrite'),store=tx.objectStore('archives'),r=action==='get'?store.get('current'):action==='put'?store.put(value,'current'):store.delete('current');tx.oncomplete=()=>resolve(r.result);tx.onerror=()=>reject(tx.error||r.error);tx.onabort=()=>reject(tx.error||new Error('Операция отменена'));});}finally{db.close();}
}
if(typeof module!=='undefined'&&module.exports)module.exports={readZip,openReview,resolveLocal,rewriteCss,validRasterDataUri,localImage,localSrcset,crc32,sha256,pageLabel,visiblePages,archiveVersion,normalizeSearch,pageBookmark,bookmarkTarget,siteNavigationTarget,visualState,navigationHistory,officialPageTitle,officialPaginationNumber,orderedGroups,safeReaderState,queryTerms,excerpt,findOffsets,archiveDoctype};
if(typeof document==='undefined')return;
const el=id=>document.getElementById(id);if(!el('private-review-file'))return;
const file=el('private-review-file'),search=el('private-review-search'),scope=el('private-review-scope'),select=el('private-review-page'),status=el('private-review-status'),details=el('private-review-details'),frame=el('private-review-frame'),controls=el('private-review-controls');
const language=el('private-review-language'),prev=el('private-review-prev'),next=el('private-review-next'),save=el('private-review-save'),restoreSaved=el('private-review-restore'),forget=el('private-review-forget'),storageStatus=el('private-review-storage-status');
const bodySearch=el('private-review-body-search'),versionStatus=el('private-review-version'),bookmark=el('private-review-bookmark'),bookmarkStatus=el('private-review-bookmark-status');
const back=el('private-review-back'),forward=el('private-review-forward'),visualFilter=el('private-review-visual'),history=navigationHistory();
const updateStatus=el('private-review-update-status'),autoSave=el('private-review-auto-save'),drop=el('private-review-drop'),focus=el('private-review-focus');
let opening=false,reviewHash='',cloudMode=false,renderError='';
const workspace=el('reader-workspace'),settings=el('reader-settings'),settingsSummary=el('reader-settings-summary'),pageList=el('reader-page-list'),pageCount=el('reader-page-count'),pageTitle=el('reader-current-title'),emptyView=el('reader-empty');
const sidebarToggle=el('reader-sidebar-toggle'),sidebarWidth=el('reader-sidebar-width'),widthValue=el('reader-width-value'),displayMenu=el('reader-display-menu'),metadataMenu=el('reader-metadata');
const narrow=matchMedia('(max-width:780px)');
let sidebarShown=false;
function setSidebar(on){sidebarShown=on;workspace.classList.toggle('reader-sidebar-hidden',!on);sidebarToggle.setAttribute('aria-expanded',String(on&&!document.body.classList.contains('archive-focus')));}
function applySidebarWidth(){const width=Number(sidebarWidth.value);workspace.style.setProperty('--reader-sidebar-width',width+'px');widthValue.textContent=width+' px';}
setSidebar(sidebarShown);applySidebarWidth();
sidebarToggle.addEventListener('click',()=>{if(document.body.classList.contains('archive-focus')){setFocus(false);setSidebar(true);}else setSidebar(!sidebarShown);if(sidebarShown){revealActivePage();search.focus({preventScroll:true});}});
sidebarWidth.addEventListener('input',applySidebarWidth);
document.addEventListener('click',e=>{if(displayMenu.open&&!displayMenu.contains(e.target))displayMenu.open=false;});
document.addEventListener('keydown',e=>{if(e.key==='Escape'&&displayMenu.open){displayMenu.open=false;displayMenu.querySelector('summary').focus();}});
const scopeNames=new Map([...scope.options].map(o=>[o.value,o.textContent])),siteEntries=new Map([...scope.options].map(o=>[o.value,o.dataset.entry])),siteGroups=new Map([...scope.options].filter(o=>o.value).map(o=>[o.value,o.dataset.group||'Другие архивы']));
const siteHome=el('reader-site-home'),siteSwitch=el('reader-site-switch'),allSites=el('reader-all-sites'),sectionLabel=el('reader-section-label'),connectionState=el('reader-connection-state'),siteVisits=new Map();
const siteOrigin=el('reader-site-origin'),originAddress=el('reader-origin-address'),sourcePage=el('reader-source-page'),sourcePageUrl=el('reader-source-page-url');
function updateSourceAddress(p){
 // Only show metadata from the page selected in the already verified archive.
 // Keep the historical spelling; never turn a source address into a live link.
 const name=typeof p?.scope==='string'?p.scope.trim().replace(/\/$/,''):'';
 originAddress.textContent=name;siteOrigin.hidden=!name;
 let address=typeof p?.url==='string'?p.url:'';
 try{
  const parsed=new URL(address);
  if(!/^https?:\/\//i.test(address)||!['http:','https:'].includes(parsed.protocol)||parsed.username||parsed.password||/[\x00-\x20\x7f]/.test(address))address='';
 }catch{address='';}
 sourcePageUrl.textContent=address;sourcePage.hidden=!address;
}
function resetFilters(){search.value='';language.value='';visualFilter.value='';bodySearch.checked=false;favoritesOnly.checked=false;}
function updateBreadcrumb(p){siteSwitch.value=p?.scope||scope.value||'';siteHome.disabled=!p;siteHome.title=p?'Открыть начало: '+scopeName(p.scope):'Открыть стартовую страницу сайта';sectionLabel.textContent=p&&p.scope==='pandorasaga.com/'?sectionName(p):'';allSites.disabled=!review;}
function openSiteStart(name,resumeVisit=false){if(!review)return false;captureScroll();const target=siteNavigationTarget(review.pages,name,siteEntries.get(name),resumeVisit?siteVisits.get(name):null);if(!target)return false;scope.value=name;resetFilters();renderList(target.path,false);show(target.path,target.fragment,true,target.position);return true;}
function setConnectionLabel(label,state){connectionState.textContent=label;connectionState.dataset.state=state;}
const savedMode=el('reader-save-position'),favorite=el('reader-favorite'),favoritesOnly=el('reader-favorites-only'),resume=el('reader-resume'),copyLink=el('reader-copy-link'),zoom=el('reader-zoom'),linkHints=el('reader-link-hints'),pageInfo=el('reader-page-info'),notice=el('reader-page-notice');
const readingStyle=el('reader-reading-style'),adaptiveStyle=el('reader-adaptive-style'),layoutStatus=el('reader-layout-status'),layoutRepair=el('reader-layout-repair'),outline=el('reader-outline'),outlineList=el('reader-outline-list'),gallery=el('reader-gallery'),galleryList=el('reader-gallery-list'),galleryCount=el('reader-gallery-count'),galleryOpen=el('reader-gallery-open'),lightbox=el('reader-image-dialog'),lightboxImage=el('reader-image-full'),lightboxCaption=el('reader-image-caption');
const fitWidth=el('reader-fit-width'),skipContent=el('reader-skip-content'),dismissedBanners=new Set();
const findPanel=el('reader-find-panel'),findInput=el('reader-find-input'),findPrev=el('reader-find-prev'),findNext=el('reader-find-next'),findCount=el('reader-find-count'),findToggle=el('reader-find-toggle'),findClose=el('reader-find-close'),sortPages=el('reader-sort-pages');
let findRanges=[],findIndex=-1,findDoc=null;
function resetFind(){
 if(findDoc){try{findDoc.defaultView.CSS?.highlights?.delete('archive-find');findDoc.defaultView.CSS?.highlights?.delete('archive-find-current');if(!findDoc.defaultView.CSS?.highlights)findDoc.defaultView.getSelection()?.removeAllRanges();}catch{}}
 findRanges=[];findIndex=-1;findDoc=null;findCount.textContent='';findPrev.disabled=true;findNext.disabled=true;
}
function drawFind(scroll=false){
 const doc=findDoc;if(!doc)return;
 const count=findRanges.length;findCount.textContent=count?(findIndex+1)+' / '+count+(count===500?'+':''):(findInput.value.trim()?'Нет совпадений':'');
 findPrev.disabled=findNext.disabled=!count;
 try{
  const w=doc.defaultView;
  if(w.CSS?.highlights&&w.Highlight){
   w.CSS.highlights.set('archive-find',new w.Highlight(...findRanges));
   w.CSS.highlights.set('archive-find-current',new w.Highlight(...(findIndex>=0?[findRanges[findIndex]]:[])));
  }else if(count){const sel=w.getSelection();sel.removeAllRanges();sel.addRange(findRanges[findIndex]);}
  if(scroll&&count)findRanges[findIndex].startContainer.parentElement?.scrollIntoView({block:'center',inline:'nearest'});
 }catch{}
}
function scanFind(scroll=false){
 resetFind();const doc=frame.contentDocument,q=findInput.value.trim();if(findPanel.hidden||frame.hidden||!doc?.body||!q)return;
 findDoc=doc;
 const walker=doc.createTreeWalker(doc.body,NodeFilter.SHOW_TEXT,{acceptNode(node){
  const p=node.parentElement;if(!p||p.closest('style,script,textarea,select,button,[hidden],[aria-hidden=true]'))return NodeFilter.FILTER_REJECT;
  for(let d=p.closest('details:not([open])');d;d=d.parentElement?.closest('details:not([open])'))if(!d.querySelector(':scope > summary')?.contains(p))return NodeFilter.FILTER_REJECT;
  return NodeFilter.FILTER_ACCEPT;
 }});
 let node;while((node=walker.nextNode())&&findRanges.length<500){
  const matches=findOffsets(node.nodeValue,q,500-findRanges.length);if(!matches.length)continue;
  if(doc.defaultView.getComputedStyle(node.parentElement).visibility!=='visible')continue;
  let transparent=false;for(let p=node.parentElement;p;p=p.parentElement){if(Number(doc.defaultView.getComputedStyle(p).opacity)===0){transparent=true;break;}}
  if(transparent)continue;
  for(const [a,b] of matches){const r=doc.createRange();r.setStart(node,a);r.setEnd(node,b);if([...r.getClientRects()].some(box=>box.width>0&&box.height>0))findRanges.push(r);}
 }
 findIndex=findRanges.length?0:-1;drawFind(scroll);
}
function moveFind(delta){if(!findRanges.length)return;findIndex=(findIndex+delta+findRanges.length)%findRanges.length;drawFind(true);}
function toggleFind(on){findPanel.hidden=!on;findToggle.setAttribute('aria-expanded',String(on));if(on){findInput.focus();scanFind();}else{resetFind();findInput.value='';findToggle.focus();}}
const PREF='pandora-reader-preferences-v1';
let prefs={version:1,last:'',favorites:[]},rememberPosition=false;
try{const raw=localStorage.getItem(PREF);if(raw){prefs=safeReaderState(JSON.parse(raw));rememberPosition=true;}}catch{}
savedMode.checked=rememberPosition;
function writePrefs(){try{if(rememberPosition)localStorage.setItem(PREF,JSON.stringify(prefs));else localStorage.removeItem(PREF);}catch{}}
function pageId(path){return pageBookmark(path).slice(6);}
function updateFavorites(){
 const id=pageId(current);
 favorite.disabled=!id;favorite.setAttribute('aria-pressed',String(!!id&&prefs.favorites.includes(id)));
 const marked=prefs.favorites.includes(id);favorite.querySelector('[aria-hidden]').textContent=marked?'★':'☆';favorite.querySelector('.reader-desktop-label').textContent=marked?'В избранном':'В избранное';favorite.setAttribute('aria-label',marked?'Удалить из избранного':'Добавить в избранное');favorite.title=favorite.getAttribute('aria-label');
 favoritesOnly.disabled=!prefs.favorites.length&&!favoritesOnly.checked;
 const last=review&&prefs.last?bookmarkTarget(review.pages,'#page='+prefs.last):null;
 resume.hidden=!last||last===current;resume.disabled=!last;
}
function savePosition(){if(rememberPosition&&current){prefs.last=pageId(current);writePrefs();}updateFavorites();}
// Some translated portal tabs need more room than their Japanese table cells.
// Use only spare width within the retained row; keep its height and artwork.
function fitOfficialTabLabels(doc){
 if(!doc?.body)return 0;
 doc.querySelector('style[data-reader-tab-width-style]')?.remove();
 for(const n of doc.querySelectorAll('[data-reader-tab-width]'))n.removeAttribute('data-reader-tab-width');
 for(const n of doc.querySelectorAll('[data-reader-tabs-fitted]'))n.removeAttribute('data-reader-tabs-fitted');
 if(!adaptiveStyle.checked||readingStyle.checked)return 0;
 const p=review?.pages.get(current);
 if(p?.scope!=='pandorasaga.com/'||p.status!=='translated'||!PAGE.test(current))return 0;
 let source;try{source=new URL(p.url);}catch{return 0;}
 if(!['http:','https:'].includes(source.protocol)||source.host!=='pandorasaga.com'||source.username||source.password)return 0;
 const assets=current.slice(0,current.lastIndexOf('/pages/')+1)+'assets/';
 // Normal URL identities for the retained HTTP and HTTPS tab_menu.css files.
 // Merely having a similarly named class on another page is insufficient.
 const expected=new Set(['12a872006253c85a918db1d5','a313f9d99d63a4d3b96b3849'].map(id=>blobs.get(assets+id+'.css')).filter(Boolean));
 const seen=new Set();
 const retainedTabs=sheet=>{
  if(!sheet||seen.has(sheet))return false;seen.add(sheet);
  if(expected.has(sheet.href))return true;
  try{return [...sheet.cssRules].some(rule=>rule.type===3&&retainedTabs(rule.styleSheet));}catch{return false;}
 };
 if(!expected.size||![...doc.styleSheets].some(retainedTabs))return 0;
 let style,count=0,sequence=0;
 for(const tab of doc.querySelectorAll('.main_right .sub_mainbox > .tab_menu_bg')){
  if(tab.className!=='tab_menu_bg'||tab.closest('[hidden], [aria-hidden=true]')||[...tab.childNodes].some(n=>n.nodeType===3&&n.nodeValue.trim()))continue;
  const nodes=[...tab.children],clear=nodes.at(-1),items=[];
  if(clear?.localName!=='br'||clear.getAttribute('clear')?.toLowerCase()!=='all')continue;
  let i=0,valid=true;
  while(i<nodes.length-1){
   const left=nodes[i];
   if(left.localName==='div'&&left.className==='tab_space'&&!left.children.length&&!left.textContent.trim()){i++;continue;}
   const kind=left.className==='tab_on_left'?'tab_on':left.className==='tab_off_left'?'tab_off':'';
   const item=nodes[i+1],right=nodes[i+2];
   if(!kind||left.localName!=='div'||left.children.length||left.textContent.trim()||
      item?.localName!=='div'||item.className!==kind||right?.localName!=='div'||right.className!==kind+'_right'||right.children.length||right.textContent.trim()||
      item.children.length!==1||item.firstElementChild.localName!=='table'||item.querySelectorAll('table').length!==1||item.querySelectorAll('tr').length!==1||item.querySelectorAll('td').length!==1||!item.textContent.trim()){
    valid=false;break;
   }
   items.push(item);i+=3;
  }
  if(!valid||items.length<2||items.filter(n=>n.className==='tab_on').length>1)continue;
  const row=doc.defaultView.getComputedStyle(tab),divs=nodes.slice(0,-1),rect=tab.getBoundingClientRect();
  if(row.display!=='block'||row.position!=='static'||row.transform!=='none'||row.visibility!=='visible'||!tab.offsetWidth||!rect.height)continue;
  if(divs.some(n=>{const s=doc.defaultView.getComputedStyle(n);return s.display!=='block'||s.cssFloat!=='left'||s.position!=='static'||s.visibility!=='visible'||s.transform!=='none';}))continue;
  const epsilon=rect.width/tab.offsetWidth*.75;
  const overflowing=items.filter(item=>item.querySelector('table').getBoundingClientRect().height>item.getBoundingClientRect().height+epsilon);
  if(!overflowing.length)continue;
  if(!style){
   style=doc.createElement('style');style.setAttribute('data-reader-style','');style.setAttribute('data-reader-tab-width-style','');doc.head.append(style);
  }
  const start=style.sheet.cssRules.length,changed=[];
  for(const item of overflowing){
   const table=item.querySelector('table'),td=table.querySelector('td'),height=item.getBoundingClientRect().height;
   let low=Math.ceil(parseFloat(doc.defaultView.getComputedStyle(td).width)),high=tab.clientWidth;
   if(!Number.isFinite(low)||high<=low){valid=false;break;}
   const marker=String(++sequence);td.setAttribute('data-reader-tab-width',marker);changed.push(td);
   const index=style.sheet.insertRule('html[data-reader-adaptive]:not([data-reader-readable]) [data-reader-tab-width="'+marker+'"]{width:'+high+'px!important}',style.sheet.cssRules.length);
   const rule=style.sheet.cssRules[index];
   if(table.getBoundingClientRect().height>height+epsilon){valid=false;break;}
   // Find the narrowest cell that fits, then validate the whole row together.
   for(let step=0;high-low>1&&step<12;step++){
    const mid=Math.floor((low+high)/2);rule.style.setProperty('width',mid+'px','important');
    if(table.getBoundingClientRect().height>height+epsilon)low=mid;else high=mid;
   }
   rule.style.setProperty('width',high+'px','important');
  }
  const final=tab.getBoundingClientRect();
  const fits=valid&&divs.every(n=>{const r=n.getBoundingClientRect();return Math.abs(r.y-final.y)<=epsilon&&r.x>=final.x-epsilon&&r.right<=final.right+epsilon;})&&
   items.every(n=>{const r=n.getBoundingClientRect(),t=n.querySelector('table').getBoundingClientRect();return t.bottom<=r.bottom+epsilon&&t.bottom<=final.bottom+epsilon;});
  if(!fits){
   while(style.sheet.cssRules.length>start)style.sheet.deleteRule(style.sheet.cssRules.length-1);
   for(const td of changed)td.removeAttribute('data-reader-tab-width');
  }else{tab.setAttribute('data-reader-tabs-fitted','true');count++;}
 }
 if(style&&!style.sheet.cssRules.length)style.remove();
 return count;
}
// Repair only measurable clipping of visible text; keep the restored stylesheet and geometry elsewhere.
function repairClippedText(doc){
 if(!doc?.body)return 0;
 for(const n of doc.querySelectorAll('[data-reader-clipped]'))n.removeAttribute('data-reader-clipped');
 if(!adaptiveStyle.checked||readingStyle.checked)return 0;
 const candidates=doc.querySelectorAll('div,p,span,a,ul,ol,dl,li,td,th,dd,dt,h1,h2,h3,h4,h5,h6,h7,section,article,blockquote,pre');
 let count=0,budget=20000;
 // Expand inner boxes first so their parents are measured at the repaired size.
 for(const n of [...candidates].reverse()){
  if(count>=500||budget<=0)break;
  if(n.closest('[hidden], [aria-hidden=true]')||!n.clientHeight||!n.clientWidth)continue;
  const s=doc.defaultView.getComputedStyle(n);
  if(s.display==='none'||s.visibility!=='visible')continue;
  const clippedY=/^(hidden|clip)$/.test(s.overflowY)&&n.scrollHeight>n.clientHeight+3;
  const clippedX=/^(hidden|clip)$/.test(s.overflowX)&&n.scrollWidth>n.clientWidth+3;
  if(!clippedY&&!clippedX)continue;
  // scrollHeight alone also includes decorative images. Measure text in normal
  // flow, including nested paragraphs/tables, without revealing sprite labels.
  const box=n.getBoundingClientRect(),sx=box.width/n.offsetWidth||1,sy=box.height/n.offsetHeight||1;
  const left=box.left+n.clientLeft*sx,top=box.top+n.clientTop*sy,right=left+n.clientWidth*sx,bottom=top+n.clientHeight*sy;
  const walker=doc.createTreeWalker(n,NodeFilter.SHOW_TEXT),range=doc.createRange();let text,x=false,y=false;
  while((text=walker.nextNode())&&budget-->0){
   if(!text.nodeValue.trim())continue;
   let visible=true;
   for(let p=text.parentElement;p;p=p.parentElement){
    const ps=doc.defaultView.getComputedStyle(p);
    if(p.closest('[hidden], [aria-hidden=true]')||ps.display==='none'||ps.visibility!=='visible'||Number(ps.opacity)===0||['absolute','fixed'].includes(ps.position)||parseFloat(ps.textIndent)<0||ps.transform&&ps.transform!=='none'||ps.clip&&ps.clip!=='auto'||ps.clipPath&&ps.clipPath!=='none'){visible=false;break;}
    if(p===n)break;
   }
   if(!visible)continue;
   range.selectNodeContents(text);
   for(const r of range.getClientRects()){
    if(!r.width||!r.height)continue;
    if(clippedY&&r.right>left&&r.left<right&&r.bottom>bottom+3)y=true;
    if(clippedX&&r.bottom>top&&r.top<bottom&&r.right>right+3)x=true;
   }
   if((!clippedX||x)&&(!clippedY||y))break;
  }
  if(x||y){n.setAttribute('data-reader-clipped',x&&y?'both':y?'y':'x');count++;}
 }
 return count;
}
function updateLayoutStatus(doc){
 if(!doc?.documentElement||frame.hidden)return;
 const repaired=doc.querySelectorAll('[data-reader-clipped]').length;
 const root=doc.documentElement,sc=doc.scrollingElement||root,w=doc.defaultView.innerWidth;
 const wide=w>0&&sc.scrollWidth>w+4;
 const links=[...doc.querySelectorAll('link[rel=stylesheet]')],inline=doc.querySelectorAll('style:not([data-reader-style])').length;
 const styles=links.filter(link=>link.sheet!==null).length+inline;
 const missing=doc.querySelectorAll('img[data-archive-missing=true]').length;
 const missingCss=Number(root.getAttribute('data-reader-missing-styles'))>0||Number(review.pages.get(current)?.visual?.emptyCssReferences)>0||links.some(link=>link.sheet===null);
 layoutStatus.textContent=readingStyle.checked?'Читабельный режим · архив не изменён':wide?'Страница шире области просмотра':!styles?'Стили не сохранены':missing||missingCss?'Оформление частично сохранено':repaired?'Исправлено обрезание текста: '+repaired:'';
 layoutRepair.hidden=readingStyle.checked||(!wide&&!!styles&&!missingCss);
 fitWidth.hidden=!wide;
}
function applyViewOptions(doc){
 if(!doc?.documentElement)return;
 const root=doc.documentElement,sc=doc.scrollingElement||root,previous=Number(root.style.zoom)||1,position={x:sc.scrollLeft/previous,y:sc.scrollTop/previous};
 if(adaptiveStyle.checked)doc.documentElement.setAttribute('data-reader-adaptive','true');else doc.documentElement.removeAttribute('data-reader-adaptive');
 if(linkHints.checked)doc.documentElement.setAttribute('data-reader-hints','true');else doc.documentElement.removeAttribute('data-reader-hints');
 if(readingStyle.checked)doc.documentElement.setAttribute('data-reader-readable','true');else doc.documentElement.removeAttribute('data-reader-readable');
 const fit=zoom.value==='fit';let scale=fit?1:Number(zoom.value)/100;root.style.zoom=String(scale);
 fitOfficialTabLabels(doc);
 repairClippedText(doc);
 if(fit){
  const width=doc.defaultView.innerWidth;if(width>0)scale=Math.min(1,width/Math.max(width,sc.scrollWidth));
  root.style.zoom=String(scale);repairClippedText(doc);
  // Percentage widths and old body margins may add a rounding pixel after zoom.
  if(width>0&&sc.scrollWidth>width+1){scale*=width/sc.scrollWidth;root.style.zoom=String(scale);}
 }
 zoom.querySelector('option[value=fit]').textContent=fit?'По ширине ('+Math.round(scale*100)+'%)':'По ширине';
 sc.scrollLeft=position.x*scale;sc.scrollTop=position.y*scale;
 updateLayoutStatus(doc);
}

// Restore only this known local FC2 action. Captured scripts and forms stay inert.
function restoreLocalInteractions(doc,page){
 if(!/(?:^|\.)blog\d*\.fc2\.com\/$/i.test(page.scope))return;
 const banners=doc.querySelectorAll('#fc2_bottom_bnr'),buttons=doc.querySelectorAll('#fc2_bottom_bnr_close');
 if(banners.length!==1||buttons.length!==1||!banners[0].contains(buttons[0]))return;
 const banner=banners[0],button=buttons[0];
 const hide=()=>{banner.hidden=true;banner.style.setProperty('display','none','important');};
 if(dismissedBanners.has(page.scope)){hide();return;}
 button.setAttribute('role','button');button.setAttribute('tabindex','0');button.setAttribute('aria-label','Закрыть нижний баннер');button.setAttribute('title','Закрыть нижний баннер');button.setAttribute('data-reader-banner-close','true');
 button.addEventListener('click',e=>{e.preventDefault();e.stopPropagation();hide();dismissedBanners.add(page.scope);frame.focus({preventScroll:true});scanFind();updateLayoutStatus(doc);});
 button.addEventListener('keydown',e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();button.click();}});
}

function scopeName(s){return scopeNames.get(s)||s.replace(/\/$/,'');}
let outlineTargets=[],galleryItems=[],imageIndex=-1,contentTarget=null;
const imagePrev=el('reader-image-prev'),imageNext=el('reader-image-next'),imageCounter=el('reader-image-counter');
function resetPageTools(){
 layoutStatus.textContent='';layoutRepair.hidden=true;fitWidth.hidden=true;resetFind();outlineTargets=[];galleryItems=[];outlineList.replaceChildren();outline.hidden=true;outline.open=false;
 contentTarget=null;skipContent.hidden=true;
 galleryList.replaceChildren();galleryCount.textContent='';galleryOpen.disabled=true;gallery.hidden=true;
 if(lightbox.open)lightbox.close();lightboxImage.removeAttribute('src');lightboxCaption.textContent='';
}
function openImage(item){
 if(!item||!item.src.startsWith('blob:')||!Array.from(blobs.values()).includes(item.src))return;
 imageIndex=galleryItems.indexOf(item);lightboxImage.src=item.src;lightboxImage.alt=item.label;lightboxCaption.textContent=item.label;
 imageCounter.textContent=(imageIndex+1)+' / '+galleryItems.length;imagePrev.disabled=imageIndex<=0;imageNext.disabled=imageIndex>=galleryItems.length-1;
 if(!lightbox.open)lightbox.showModal();
}
function moveImage(delta){const item=galleryItems[imageIndex+delta];if(item)openImage(item);}
function renderGallery(){
 galleryList.replaceChildren();
 for(const item of galleryItems){
  const button=document.createElement('button');button.type='button';button.className='reader-image-thumb';
  const img=document.createElement('img');img.src=item.src;img.alt=item.label;img.loading='lazy';
  const label=document.createElement('span');label.textContent=item.label;button.append(img,label);
  button.addEventListener('click',()=>openImage(item));galleryList.append(button);
 }
}
function refreshPageTools(doc){
 resetPageTools();
 // The old official #content is its login sidebar, not the article. The
 // verified main_right + breadcrumb pair identifies the real content column.
 if(review.pages.get(current)?.scope==='pandorasaga.com/'){
  const main=doc.querySelectorAll('#bodySlot .main_right'),crumbs=doc.querySelectorAll('.page_pankuzu');
  if(main.length===1&&crumbs.length===1&&main[0].contains(crumbs[0])&&main[0].getClientRects().length&&doc.defaultView.getComputedStyle(main[0]).visibility==='visible'){
   contentTarget=main[0];skipContent.hidden=false;
  }
 }
 const known=new Set(blobs.values()),seen=new Set();
 for(const img of doc.querySelectorAll('img[src],a[data-review-image],area[data-review-image]')){
  if(img.dataset.archiveMissing==='true')continue;
  const src=img.getAttribute('data-review-image')||img.currentSrc||img.src;
  if(!src.startsWith('blob:')||!known.has(src)||seen.has(src))continue;
  seen.add(src);const label=(img.getAttribute('alt')||img.getAttribute('title')||img.querySelector('img')?.getAttribute('alt')||img.textContent||'Сохранённое изображение '+(galleryItems.length+1)).trim().slice(0,180);
  galleryItems.push({src,label});
 }
 galleryCount.textContent=galleryItems.length+' сохранённых изображений · '+doc.querySelectorAll('img[data-archive-missing=true]').length+' заглушек';
 galleryOpen.textContent='Изображения ('+galleryItems.length+')';galleryOpen.disabled=!galleryItems.length;
 for(const node of doc.querySelectorAll('h1,h2,h3,h4,h5,h6')){
  const label=node.textContent.trim().replace(/\s+/g,' ').slice(0,160);
  if(!label)continue;
  const button=document.createElement('button');button.type='button';button.textContent=label;button.className='reader-outline-item';
  button.dataset.level=node.tagName.slice(1);button.addEventListener('click',()=>node.scrollIntoView({block:'start'}));outlineList.append(button);outlineTargets.push(node);
  if(outlineTargets.length>=200)break;
 }
 outline.hidden=!outlineTargets.length;
}
function sectionName(p){
 if(p.scope!=='pandorasaga.com/')return scopeName(p.scope);
 try{const u=new URL(p.url);return ({gamedata:'Игровые данные',beginner:'Руководство новичка',community:'Сообщество',support:'Поддержка',shop:'Магазин',mypage:'Личный кабинет',top:'Новости'})[u.pathname.split('/')[1]]||'Главная и прочее';}catch{return 'Официальный портал';}
}
function setReaderOpen(on){workspace.hidden=!on;document.body.classList.toggle('reader-open',on);if(!on){settings.open=true;settingsSummary.textContent='Подключение и настройки архива';}}
function revealActivePage(){const active=pageList.querySelector('[aria-current="page"]');if(!active||!pageList.clientHeight)return;const a=active.getBoundingClientRect(),list=pageList.getBoundingClientRect();if(a.top<list.top)pageList.scrollTop+=a.top-list.top-8;else if(a.bottom>list.bottom)pageList.scrollTop+=a.bottom-list.bottom+8;}
function highlightPage(path){
 for(const btn of pageList.querySelectorAll('button[data-page]')){
  if(btn.dataset.page===path){btn.setAttribute('aria-current','page');const group=btn.closest('details');if(group)group.open=true;}else btn.removeAttribute('aria-current');
 }
}
const collapsedGroups=new Set();
function pageGroups(rows){
 const groups=orderedGroups(rows,p=>scope.value?sectionName(p):scopeName(p.scope),scope.value?SECTION_ORDER:['Официальный сайт Pandora Saga']);
 for(const [,pages] of groups){
  if(sortPages.value==='title')pages.sort((a,b)=>a.displayTitle.localeCompare(b.displayTitle,'ru'));
  else if(sortPages.value==='newest'||sortPages.value==='oldest')pages.sort((a,b)=>(sortPages.value==='newest'?-1:1)*String(a.capture||'').localeCompare(String(b.capture||''))||a.displayTitle.localeCompare(b.displayTitle,'ru'));
 }
 return groups;
}
function drawPageList(rows,preferred){
 const previousScroll=pageList.scrollTop;pageList.replaceChildren();
 for(const [name,pages] of pageGroups(rows)){
  const group=document.createElement('details'),heading=document.createElement('summary');const groupKey=scope.value+'|'+name;group.className='reader-page-group';heading.textContent=name+' · '+pages.length;group.append(heading);group.open=!!search.value||pages.some(p=>p.path===preferred)||!collapsedGroups.has(groupKey);group.addEventListener('toggle',()=>{if(group.open)collapsedGroups.delete(groupKey);else collapsedGroups.add(groupKey);});
  for(const p of pages){
   const button=document.createElement('button');button.type='button';button.className='reader-page-item';button.dataset.page=p.path;
   const title=document.createElement('span');title.textContent=p.displayTitle;button.append(title);
   const meta=document.createElement('small');meta.textContent=(p.status==='translated'?'RU':'JP · нет перевода')+(p.sourceLimit?' · ограниченный снимок':'')+(visualState(p)==='missing'?' · неполное оформление':'')+(prefs.favorites.includes(pageId(p.path))?' · ★':'');button.append(meta);
   if(search.value.trim()&&bodySearch.checked){const snippet=excerpt(searchText(p),search.value);if(snippet){const line=document.createElement('span');line.className='reader-search-snippet';line.textContent=snippet;button.append(line);}}
   button.addEventListener('click',()=>{show(p.path);if(narrow.matches){setSidebar(false);sidebarToggle.focus();}});group.append(button);
  }
  pageList.append(group);
 }
 const all=[...review.pages.values()].filter(p=>!scope.value||p.scope===scope.value);
 pageCount.textContent=rows.length+' из '+all.length+' страниц · '+all.filter(p=>p.status==='translated').length+' RU';
 if(!rows.length){const hint=document.createElement('p');hint.className='meta';hint.textContent='Ничего не найдено';pageList.append(hint);}
 highlightPage(preferred);pageList.scrollTop=previousScroll;revealActivePage();updateFavorites();
}
const cloud=globalThis.PandoraReaderCloud,cloudInput=el('reader-cloud-key'),cloudRefresh=el('reader-cloud-refresh'),cloudForget=el('reader-cloud-forget'),cloudStatus=el('reader-cloud-status');
const diagnosticPanel=el('reader-cloud-diagnostics'),diagnosticText=el('reader-cloud-diagnostic-text'),diagnosticCopy=el('reader-cloud-diagnostic-copy'),diagnosticResult=el('reader-cloud-diagnostic-result');
let cloudKey=null,pendingCloudKey=null,cloudBusy=false,cloudImporting=false,cloudEpoch=0;
let textIndex=new Map(),review=null,reviewBlob=null,reviewName='',blobs=new Map(),generation=0,current=null,viewGeneration=0,hasStored=false,storageBusy=false,storageAvailable=true;
const TYPES={jpg:'image/jpeg',jpeg:'image/jpeg',png:'image/png',gif:'image/gif',webp:'image/webp',ico:'image/x-icon',svg:'image/svg+xml',css:'text/css',woff:'font/woff',woff2:'font/woff2'};
const TAGS=new Set('a abbr address area article aside b big blockquote br button caption center cite code col colgroup dd del details div dl dt em fieldset figcaption figure font footer h1 h2 h3 h4 h5 h6 h7 header hr i img input ins kbd label legend li link main map mark nav ol optgroup option p pre q rp rt ruby s samp section select small span strike strong style sub summary sup table tbody td textarea tfoot th thead time title tr tt u ul var wbr svg g path rect polygon circle ellipse line polyline text symbol use'.split(' '));
const ATTRS=new Set('id class lang dir style title alt width height align valign border bgcolor color face size cellpadding cellspacing colspan rowspan hspace vspace clear bordercolor nowrap type value disabled checked selected name for rows cols maxlength readonly placeholder media role scope summary abbr datetime text alink vlink link marginheight marginwidth leftmargin topmargin coords shape usemap label noshade hidden open start reversed compact span viewbox d points x y x1 y1 x2 y2 cx cy r rx ry fill stroke stroke-width fill-rule clip-rule transform text-anchor font-family font-size preserveaspectratio'.split(' '));
const CSP="default-src 'none'; script-src 'none'; style-src 'unsafe-inline' blob:; img-src blob: data:; font-src blob:; media-src 'none'; connect-src 'none'; object-src 'none'; frame-src 'none'; base-uri 'none'; form-action 'none'";
function clearBlobs(){for(const url of blobs.values())if(url)URL.revokeObjectURL(url);blobs.clear();}
function resource(path){
  if(blobs.has(path))return blobs.get(path);if(!review||!ASSET.test(path)||!review.entries.has(path))return '';
  blobs.set(path,'');const ext=path.split('.').pop();let data=review.entries.get(path);
  if(ext==='css'){try{data=rewriteCss(decoder.decode(data),path,resource);}catch{try{data=rewriteCss(new TextDecoder('shift_jis',{fatal:true}).decode(data),path,resource);}catch{return '';}}}
  const url=URL.createObjectURL(new Blob([data],{type:TYPES[ext]}));blobs.set(path,url);return url;
}
function safeAttrs(node,base,tag=node.localName.toLowerCase()){
  const background=node.getAttribute('background');
  for(const a of [...node.attributes]){const k=a.name.toLowerCase();if(k==='style')node.setAttribute(a.name,rewriteCss(a.value,base,resource));else if(!ATTRS.has(k)&&!k.startsWith('aria-'))node.removeAttribute(a.name);}
  // Preserve old HTML presentational hints without overriding authored CSS.
  if(['body','table','tr','td','th'].includes(tag)){
    const url=localImage(base,background,resource);if(url)node.setAttribute('background',url);
  }
}
function rootAttrs(raw,tag,base){const match=raw.match(new RegExp('<'+tag+'(?:\\s[^>]*|)>','i'));if(!match)return '';const t=document.createElement('template');t.innerHTML=match[0].replace(new RegExp('^<'+tag,'i'),'<div')+'</div>';const n=t.content.firstElementChild;if(!n)return '';safeAttrs(n,base,tag);return [...n.attributes].map(a=>' '+a.name+'="'+a.value.replace(/&/g,'&amp;').replace(/"/g,'&quot;').replace(/</g,'&lt;')+'"').join('');}
// The retained 2013 homepage reserves 350px for an unavailable Twitter embed.
// Mark only its exact inert fallback before source data attributes are stripped.
// A reader stylesheet can then remove the empty reservation without editing it.
function unavailableOfficialTimeline(node,p){
 if(node.localName!=='a'||node.className!=='twitter-timeline')return false;
 if(p?.scope!=='pandorasaga.com/'||p.status!=='translated')return false;
 let source;try{source=new URL(p.url);}catch{return false;}
 if(!['http:','https:'].includes(source.protocol)||source.host!=='pandorasaga.com'||source.username||source.password||source.pathname!=='/index.action'||source.search||source.hash)return false;
 if(node.getAttribute('data-widget-id')!=='261005737927512064'||node.getAttribute('data-dnt')!=='true'||node.getAttribute('lang')!=='ja')return false;
 if(node.attributes.length!==4||[...node.attributes].some(a=>!['class','data-widget-id','data-dnt','lang'].includes(a.name))||node.childNodes.length!==1||node.firstChild.nodeType!==3||!node.textContent.trim())return false;
 const box=node.parentElement;
 if(!box?.matches('.body_shadow .index_main > .info_main > div')||box.attributes.length!==1||!box.hasAttribute('style')||box.children.length!==1||box.firstElementChild!==node||[...box.childNodes].some(n=>n.nodeType===3&&n.nodeValue.trim()))return false;
 const style=box.style;
 return style.length===6&&style.width==='473px'&&style.height==='350px'&&style.marginTop==='16px'&&style.marginRight==='auto'&&style.marginBottom==='6px'&&style.marginLeft==='auto';
}
function renderHtml(raw,base){
  const t=document.createElement('template');t.innerHTML=raw;let missingStyles=0;
  for(const node of [...t.content.querySelectorAll('*')]){
    const tag=node.localName.toLowerCase();if(!TAGS.has(tag)){node.remove();continue;}
    const compactTimeline=unavailableOfficialTimeline(node,review.pages.get(base));
    const href=node.getAttribute('href')||node.getAttribute('xlink:href'),src=node.getAttribute('src'),srcset=node.getAttribute('srcset'),missing=node.getAttribute('data-archive-missing')==='true',rel=(node.getAttribute('rel')||'').toLowerCase();safeAttrs(node,base);
    if(compactTimeline)node.parentElement.setAttribute('data-reader-empty-official-timeline','true');
    if(tag==='link'){const r=resolveLocal(base,href);if(rel!=='stylesheet'||!r||!r.path.endsWith('.css')||!resource(r.path)){if(rel==='stylesheet')missingStyles++;node.remove();continue;}node.setAttribute('rel','stylesheet');node.setAttribute('href',resource(r.path));}
    if(tag==='style'){node.textContent=rewriteCss(node.textContent,base,resource);}
    if(tag==='img'){
      const url=localImage(base,src,resource),set=localSrcset(base,srcset,resource);
      if(url)node.setAttribute('src',url);if(set)node.setAttribute('srcset',set);
      if(missing){
        node.setAttribute('data-archive-missing','true');
        const label=(node.getAttribute('alt')||node.getAttribute('title')||'').trim();
        node.setAttribute('title',label?label+' · Изображение не сохранено':'Изображение не сохранено');
        if(!node.hasAttribute('width')&&!node.style.width)node.setAttribute('data-reader-unknown-width','true');
        if(!node.hasAttribute('height')&&!node.style.height)node.setAttribute('data-reader-unknown-height','true');
      }
    }
    // Keep an archived image button's appearance while the control stays inert.
    // Resolve only retained raster assets; source blob/data/network URLs fail.
    if(tag==='input'&&node.type==='image'){
      const r=resolveLocal(base,src),url=r&&/\.(?:jpg|jpeg|png|gif|webp|ico)$/i.test(r.path)?localImage(base,src,resource):'';
      if(url)node.setAttribute('src',url);
    }
    if(tag==='a'||tag==='area'){const r=resolveLocal(base,href),image=localImage(base,href,resource);if(r&&review.pages.has(r.path)){node.setAttribute('href','#');node.setAttribute('data-review-path',r.path);node.setAttribute('data-review-fragment',r.fragment);}else if(image){node.setAttribute('href','#');node.setAttribute('data-review-image',image);}else if(href||node.querySelector('img[data-archive-missing=true]')||(!node.id&&!node.getAttribute('name')&&(node.textContent.trim()||node.querySelector('img')))){node.setAttribute('data-reader-unavailable','true');const title=node.getAttribute('title');node.setAttribute('title',(title?title+' — ':'')+'Переход не сохранён в архиве');}}
    if(tag==='use'&&href&&/^#[a-zA-Z0-9_-]+$/.test(href))node.setAttribute('href',href);
    if(['input','textarea','select','button'].includes(tag))node.setAttribute('disabled','');
  }
  // A lost image used as the only navigation label is still a usable text link when its target survives.
  const currentPage=review.pages.get(base),officialPager=officialPaginationUrl(currentPage);
  for(const a of t.content.querySelectorAll('a[data-review-path],a[data-review-image],a[data-reader-unavailable]')){
    const images=[...a.querySelectorAll('img')];
    if(a.textContent.trim()||!images.length||images.some(img=>img.getAttribute('data-archive-missing')!=='true'))continue;
    const dest=review.pages.get(a.getAttribute('data-review-path'));
    const alt=[...new Set(images.map(img=>(img.getAttribute('alt')||'').trim().replace(/\s+/g,' ')).filter(Boolean))].join(' · ');
    const target=dest?.displayTitle|| (dest?pageLabel(dest):'');
    const label=(dest&&target?target:alt|| (a.hasAttribute('data-review-image')?'Открыть сохранённое изображение':'')).slice(0,240);
    if(!label)continue;
    const span=document.createElement('span');span.className='archive-fallback-link';span.textContent=label;
    const cell=a.parentElement,table=cell?.closest('table');
    const pager=officialPager&&images.length===1&&a.childElementCount===1&&a.firstElementChild===images[0]&&
      cell?.matches('td[width="20"]')&&table?.matches('table.pagenumber');
    const number=pager?officialPaginationNumber(currentPage,dest):'';
    const direction=alt==='Далее'?'→':alt==='Назад'?'←':'';
    const compact=number||pager&&!dest&&a.hasAttribute('data-reader-unavailable')&&direction;
    a.setAttribute('data-reader-fallback-link','true');
    if(compact){
      span.textContent=direction||number;
      const description=[...new Set([direction?alt:'',number?'Страница '+number:'',target,a.getAttribute('aria-label'),a.getAttribute('title')].filter(Boolean))].join(' — ');
      a.setAttribute('data-reader-pagination','true');a.setAttribute('aria-label',description);a.setAttribute('title',description);
    }else if(!a.hasAttribute('aria-label'))a.setAttribute('aria-label',label);
    a.append(span);
  }
  const head=document.createElement('div');for(const n of [...t.content.querySelectorAll('style,link,title')])head.append(n);
  const div=document.createElement('div');div.append(t.content);
  return archiveDoctype(raw)+'<html'+rootAttrs(raw,'html',base)+' data-reader-missing-styles="'+missingStyles+'"><head><meta charset="utf-8"><meta http-equiv="Content-Security-Policy" content="'+CSP+'">'+head.innerHTML+'<style data-reader-style>html[data-reader-adaptive]:not([data-reader-readable]) div[data-reader-empty-official-timeline=true]{height:auto!important}html[data-reader-adaptive] table.pagenumber td[width="20"] > a[data-reader-pagination=true] > .archive-fallback-link{box-sizing:border-box;padding:2px;min-width:18px;text-align:center;white-space:nowrap;overflow-wrap:normal}[data-reader-banner-close]:focus-visible{outline:2px solid white;outline-offset:2px;box-shadow:0 0 0 4px #242424}html[data-reader-adaptive] [data-reader-clipped]{height:auto!important;max-height:none!important;overflow-y:visible!important}html[data-reader-adaptive] [data-reader-clipped=x],html[data-reader-adaptive] [data-reader-clipped=both]{white-space:normal!important;overflow-wrap:anywhere!important;text-overflow:clip!important;overflow-x:visible!important}html[data-reader-adaptive] [data-reader-clipped=both]{overflow:visible!important}.archive-fallback-link{display:none!important}html[data-reader-adaptive] a[data-reader-fallback-link=true] img[data-archive-missing=true]{display:none!important}html[data-reader-adaptive] a[data-reader-fallback-link=true] .archive-fallback-link{display:inline-block!important;max-width:100%;padding:2px 6px;border:1px solid currentColor;border-radius:3px;font:inherit;line-height:1.35;white-space:normal;overflow-wrap:anywhere;vertical-align:middle}html[data-reader-adaptive] a[data-reader-unavailable] .archive-fallback-link{border-style:dotted;text-decoration:none;cursor:not-allowed}::highlight(archive-find){background:#ffe27a;color:#161616}::highlight(archive-find-current){background:#f7a43c;color:#161616}html[data-reader-hints] [data-reader-unavailable]{text-decoration:underline dotted!important;cursor:not-allowed!important}html[data-reader-hints] img[data-archive-missing=true]{outline:1px dashed #9b6b32!important}html[data-reader-adaptive] img[data-archive-missing=true][data-reader-unknown-width][data-reader-unknown-height]{width:48px!important;height:28px!important;object-fit:contain!important}html[data-reader-adaptive] img[data-archive-missing=true][data-reader-unknown-width]:not([data-reader-unknown-height]){width:auto!important;max-width:64px!important}html[data-reader-adaptive] img[data-archive-missing=true][data-reader-unknown-height]:not([data-reader-unknown-width]){height:auto!important;max-height:64px!important;object-fit:contain!important}html[data-reader-readable],html[data-reader-readable] body{min-width:0!important;width:auto!important;max-width:none!important;height:auto!important;background:#faf8f3!important;color:#242321!important;font:16px/1.65 system-ui,sans-serif!important}html[data-reader-readable] body{padding:clamp(10px,2vw,18px)!important;margin:0 auto!important;max-width:1100px!important;box-sizing:border-box!important}html[data-reader-readable] a{color:#145c94!important;text-decoration:underline!important}html[data-reader-readable] :is(p,li,td,th,div,span,font,dd,dt,blockquote,section,article,aside,center,pre,code){color:inherit!important;line-height:1.55!important;font-size:inherit!important;white-space:normal!important;overflow-wrap:anywhere!important}html[data-reader-readable] :is(div,section,article,aside,center,main,header,footer,p,li,dd,dt){min-width:0!important;max-width:100%!important;height:auto!important;max-height:none!important;overflow:visible!important;box-sizing:border-box!important}html[data-reader-readable] :is(td,th,table){min-width:0!important;max-width:100%!important;white-space:normal!important;overflow-wrap:anywhere!important;height:auto!important}html[data-reader-readable] table{width:100%!important;table-layout:auto!important}html[data-reader-readable] :is(td,th,div,span,p,font,li,dd,dt){background-color:transparent!important;background-image:none!important}html[data-reader-readable] :is(td,th){vertical-align:top!important}html[data-reader-readable] img:not([data-archive-missing=true]){max-width:100%!important;height:auto!important}html[data-reader-readable] pre{white-space:pre-wrap!important}html[data-reader-readable] :is(h1,h2,h3,h4,h5,h6){line-height:1.3!important;color:#29241c!important;overflow-wrap:anywhere!important}html[data-reader-readable] :is(h1,h2,h3,h4,h5,h6) font{font-size:inherit!important}</style></head><body'+rootAttrs(raw,'body',base)+'>'+div.innerHTML+'</body></html>';
}
function scrollFragment(doc,fragment){
  let id=fragment;try{id=decodeURIComponent(fragment)}catch{}
  const top=()=>{(doc.scrollingElement||doc.documentElement).scrollTop=0;return true;};
  if(!id)return top();
  let target=doc.getElementById(id)||[...doc.getElementsByName(id)].find(e=>e.localName==='a');
  // Old official skill tables wrote name="#s301" but linked to #s301. Resolve only the unique exact literal name.
  if(!target){const legacy=[...doc.getElementsByName('#'+id)].filter(e=>e.localName==='a');if(legacy.length===1)target=legacy[0];}
  if(target){target.scrollIntoView();return true;}
  return id.toLowerCase()==='top'?top():false;
}
function archiveTitle(p,archive=review){
  const official=p.scope==='pandorasaga.com/';
  if(!official&&p.title.trim())return pageLabel(p);
  const t=document.createElement('template');t.innerHTML=decoder.decode(archive.entries.get(p.path));
  if(official){
    const news=t.content.querySelector('.topics_title')?.textContent||'',crumb=t.content.querySelector('.page_pankuzu')?.textContent||'';
    const title=officialPageTitle(p.title,crumb,news,p.url);
    if(title)return title;
  }
  const h=t.content.querySelector('h1')||t.content.querySelector('h2');return pageLabel(p,h?.textContent||'');
}
function syncNav(){prev.disabled=select.selectedIndex<=0;next.disabled=select.selectedIndex<0||select.selectedIndex>=select.options.length-1;back.disabled=!history.canMove(-1);forward.disabled=!history.canMove(1);}
function detailText(p){const date=/^\d{14}$/.test(p.capture||'')?p.capture.slice(6,8)+'.'+p.capture.slice(4,6)+'.'+p.capture.slice(0,4):'';return (p.status==='translated'?'Русская редакция':'Японский исходник')+' · '+scopeName(p.scope)+(date?' · снимок '+date:'')+(p.sourceLimit?' · ограниченный снимок':'')+(visualState(p)==='unknown'?' · нет статистики оформления':' · заглушек: '+p.visual.placeholderImages+' · пустых CSS-ссылок: '+p.visual.emptyCssReferences);}
function syncPageAddress(path){const hash=pageBookmark(path);if(hash&&location.hash!==hash){try{const url=new URL(location.href);url.hash=hash;window.history.replaceState(window.history.state,'',url.href);}catch{}}}
function captureScroll(){
 if(!current||frame.hidden||!frame.contentDocument||frame.contentDocument!==loadedDocument)return;
 const sc=loadedDocument.scrollingElement||loadedDocument.documentElement;history.savePosition(current,sc.scrollLeft,sc.scrollTop);const p=review?.pages.get(current),entry=history.current();if(p&&entry?.path===current)siteVisits.set(p.scope,entry);
}
let loadedDocument=null;
function show(path,fragment='',record=true,position=null){
  if(!review?.pages.has(path))return;renderError='';if(record){captureScroll();history.visit(path,fragment);}loadedDocument=null;const p=review.pages.get(path);current=path;siteVisits.set(p.scope,{path,fragment,...(position?{position:{...position}}:{})});select.value=path;syncNav();highlightPage(path);revealActivePage();pageTitle.textContent=p.displayTitle;pageTitle.title=scopeName(p.scope);updateSourceAddress(p);updateBreadcrumb(p);copyLink.disabled=false;findToggle.disabled=false;emptyView.hidden=true;notice.textContent='';pageInfo.textContent='';resetPageTools();details.textContent=detailText(p);savePosition();bookmark.href=pageBookmark(path);if(!opening)syncPageAddress(path);bookmark.hidden=false;bookmarkStatus.textContent='';
  const token=++viewGeneration;frame.onload=()=>{if(token!==viewGeneration)return;const doc=frame.contentDocument;if(!doc)return;loadedDocument=doc;restoreLocalInteractions(doc,p);applyViewOptions(doc);let resizeTimer;doc.defaultView.addEventListener('resize',()=>{clearTimeout(resizeTimer);resizeTimer=setTimeout(()=>{if(token===viewGeneration&&doc===frame.contentDocument){applyViewOptions(doc);}},120);});refreshPageTools(doc);updateLayoutStatus(doc);scanFind();doc.addEventListener('keydown',handleFindKey);const available=doc.querySelectorAll('[data-review-path]').length,unavailable=doc.querySelectorAll('[data-reader-unavailable]').length;pageInfo.textContent=available+' локальных переходов · '+unavailable+' без сохранённого перехода';const jump=part=>{details.textContent=detailText(p)+(scrollFragment(doc,part)?'':' · Якорь отсутствует в сохранённой странице');};doc.addEventListener('click',e=>{const dead=e.target.closest?.('[data-reader-unavailable]');if(dead){e.preventDefault();notice.textContent='Эта ссылка не ведёт к сохранённой странице. Попробуйте найти нужный раздел в списке слева.';return;}const image=e.target.closest?.('a[data-review-image],area[data-review-image]');if(image){e.preventDefault();const item=galleryItems.find(item=>item.src===image.getAttribute('data-review-image'));if(item)openImage(item);return;}const a=e.target.closest?.('a[data-review-path],area[data-review-path]');if(!a)return;notice.textContent='';e.preventDefault();const dest=a.getAttribute('data-review-path'),part=a.getAttribute('data-review-fragment');if(dest===current){captureScroll();history.visit(dest,part);syncNav();jump(part);}else navigate(dest,part);});jump(fragment);if(position){const sc=doc.scrollingElement||doc.documentElement;sc.scrollLeft=position.x;sc.scrollTop=position.y;} };
  try{frame.srcdoc=renderHtml(decoder.decode(review.entries.get(path)),path);frame.hidden=false;}catch(e){renderError=e?.message||'ошибка HTML';frame.onload=null;frame.srcdoc='';frame.hidden=true;details.textContent=detailText(p)+' · Не удалось отобразить эту страницу: '+renderError+'. Выберите другую страницу.';}
}
function searchText(p){
  if(textIndex.has(p.path))return textIndex.get(p.path);
  const t=document.createElement('template');t.innerHTML=decoder.decode(review.entries.get(p.path));
  // Template parsing is inert. Match only text retained by the viewer, not scripts, style or hidden inputs.
  for(const n of [...t.content.querySelectorAll('*')]){
    if(!TAGS.has(n.localName.toLowerCase())||['style','title','link','input','textarea','select','button'].includes(n.localName.toLowerCase()))n.remove();
  }
  const walker=document.createTreeWalker(t.content,NodeFilter.SHOW_TEXT);let parts=[],node;
  while((node=walker.nextNode()))parts.push(node.nodeValue);
  const value=parts.join(' ').normalize('NFC').replace(/\s+/gu,' ').trim();textIndex.set(p.path,value);return value;
}
function renderList(preferred=current,render=true){if(!review)return false;allSites.disabled=!review;const matching=visiblePages(review.pages.values(),search.value,scope.value,language.value,bodySearch.checked?searchText:null,visualFilter.value).filter(p=>!favoritesOnly.checked||prefs.favorites.includes(pageId(p.path)));const rows=pageGroups(matching).flatMap(g=>g[1]);select.replaceChildren();for(const p of rows){const o=document.createElement('option');o.value=p.path;o.textContent=(p.status==='translated'?'RU · ':'JP · ')+p.displayTitle;select.append(o);}const found=rows.some(p=>p.path===preferred);if(found)select.value=preferred;else if(rows.length)select.value=rows[0].path;status.textContent=`${review.pages.size} HTML · ${[...review.pages.values()].filter(p=>p.status==='translated').length} русских редакций · найдено ${rows.length}`;syncNav();drawPageList(rows,select.value);if(!rows.length){captureScroll();updateSourceAddress(null);updateBreadcrumb(null);resetPageTools();favorite.disabled=true;copyLink.disabled=true;findToggle.disabled=true;frame.hidden=true;emptyView.hidden=false;pageTitle.textContent='Нет подходящих страниц';bookmark.hidden=true;bookmark.removeAttribute('href');details.textContent='Нет страниц по фильтру';}else if(render&&(current!==select.value||frame.hidden))show(select.value);return found;}
function navigate(path,fragment='',record=true,position=null){if(!renderList(path,false)){scope.value=review.pages.get(path)?.scope||'';search.value='';language.value='';visualFilter.value='';favoritesOnly.checked=false;renderList(path,false);}show(path,fragment,record,position);}
function moveHistory(delta){captureScroll();const entry=history.move(delta);if(entry)navigate(entry.path,entry.fragment,false,entry.position);}
function openBookmark(){const hash=location.hash,site=hash.startsWith('#site=');if(!site&&!hash.startsWith('#page=')){bookmarkStatus.textContent='';return false;}if(!/^#(?:page|site)=[a-f0-9]{24}$/.test(hash)){bookmarkStatus.textContent='Некорректная ссылка на архивную страницу.';return false;}if(!review){bookmarkStatus.textContent=cloudKey?'Выбрана страница. Открываю личный архив из GitHub…':site?'Выбран сайт. Подключите личный ключ один раз: нужная русская страница откроется автоматически.':'Выбрана архивная страница. Подключите личный ключ или откройте ZIP в резервном режиме.';return false;}const path=bookmarkTarget(review.pages,hash);if(!path){bookmarkStatus.textContent='Страница из ссылки отсутствует в этом архиве или ссылка неоднозначна. Откройте актуальную сборку.';return false;}if(site)openSiteStart(review.pages.get(path).scope);else{scope.value=review.pages.get(path).scope;resetFilters();navigate(path);}bookmarkStatus.textContent=site?(cloudMode?'Сайт открыт из GitHub и расшифрован на устройстве.':'Сайт открыт из локального архива.'):'Открыта страница из закладки.';return true;}
function syncStorage(){const busy=opening||storageBusy;save.disabled=busy||!storageAvailable||!reviewBlob||cloudMode;restoreSaved.disabled=busy||!storageAvailable||!hasStored;forget.disabled=busy||!storageAvailable||!hasStored;autoSave.disabled=busy||!storageAvailable||!reviewBlob||cloudMode;save.textContent=hasStored?'Обновить сохранённую копию':'Сохранить на устройстве (для открытия из меню)';}
function setFocus(on){document.body.classList.toggle('archive-focus',on);focus.setAttribute('aria-pressed',String(on));focus.querySelector('.reader-desktop-label').textContent=on?'Вернуть навигацию':'Только страница';focus.setAttribute('aria-label',on?'Вернуть навигацию':'Только страница');focus.title=focus.getAttribute('aria-label');focus.querySelector('path').setAttribute('d',on?'M2 6h4V2 M10 2v4h4 M6 14v-4H2 M10 14v-4h4':'M6 2H2v4 M10 2h4v4 M2 10v4h4 M14 10v4h-4');sidebarToggle.setAttribute('aria-expanded',String(!on&&sidebarShown));}
function resetView(){updateSourceAddress(null);resetPageTools();displayMenu.open=false;metadataMenu.open=false;findPanel.hidden=true;findInput.value='';findToggle.setAttribute('aria-expanded','false');opening=false;reviewHash='';cloudMode=false;renderError='';++cloudEpoch;setFocus(false);updateStatus.textContent='';history.clear();siteVisits.clear();dismissedBanners.clear();siteSwitch.replaceChildren(new Option('Выберите сайт',''));syncNav();textIndex.clear();versionStatus.textContent='';bookmark.hidden=true;bookmark.removeAttribute('href');bookmarkStatus.textContent='';++generation;++viewGeneration;review=null;reviewBlob=null;reviewName='';current=null;frame.onload=null;loadedDocument=null;frame.srcdoc='';frame.hidden=true;controls.hidden=true;setReaderOpen(false);pageList.replaceChildren();details.textContent='';clearBlobs();syncStorage();status.textContent='Выберите ZIP приватного обзора';openBookmark();}
async function saveCurrent(){
  if(!reviewBlob)return false;const blob=reviewBlob,name=reviewName,automatic=autoSave.checked;
  await archiveCache('put',{version:1,blob,name,automatic});hasStored=true;
  storageStatus.textContent='Копия сохранена в этом браузере и будет открываться при следующем посещении. Удалите её на общем устройстве.';return true;
}
async function openBlob(blob,name,fromCache=false,fromCloud=false){
  const token=++generation;opening=true;syncStorage();updateStatus.textContent='Проверяю ZIP и контрольные суммы…';
  try{
    if(!(blob instanceof Blob)||blob.size>LIMIT.zip)fail('Неверный ZIP или размер больше 64 МБ');
    const bytes=await blob.arrayBuffer(),hash=await sha256(bytes);
    if(token!==generation)return false;
    if(review&&hash===reviewHash){cloudMode=fromCloud;updateStatus.textContent='Этот ZIP уже открыт.';return true;}
    const opened=await openReview(bytes);
    for(const p of opened.pages.values())p.displayTitle=archiveTitle(p,opened);
    if(token!==generation)return false;
    captureScroll();const old=current,oldEntry=history.current(),previousScope=scope.value,previousSearch=search.value,previousLanguage=language.value,previousVisual=visualFilter.value,previousBody=bodySearch.checked,hadReview=!!review;
    const match=archiveVersion(hash,versionStatus.dataset.baseline,versionStatus.dataset.extended);
    ++viewGeneration;frame.onload=null;frame.srcdoc='';frame.hidden=true;clearBlobs();textIndex.clear();history.clear();current=null;
    review=opened;reviewBlob=blob;reviewHash=hash;cloudMode=fromCloud;setConnectionLabel(fromCloud?'Проверенная сборка':'Локальный ZIP',fromCloud?'online':'local');reviewName=String(name||'archive.zip').slice(0,240);
    versionStatus.textContent=(match==='current-extended'?'Актуальная расширенная сборка (SHA-256 совпал).':match==='current-baseline'?'Актуальная базовая сборка (SHA-256 совпал).':'Другая версия ZIP: не совпадает с текущей сборкой сайта. Архив прошёл собственные проверки.')+' '+reviewName;
    const scopes=new Map();for(const p of review.pages.values()){if(!scopes.has(p.scope))scopes.set(p.scope,{all:0,ru:0});const n=scopes.get(p.scope);n.all++;n.ru+=p.status==='translated';}
    scope.replaceChildren(new Option('Все сайты · '+scopes.size,''));siteSwitch.replaceChildren(new Option('Выберите сайт · '+scopes.size,''));
    const switchGroups=new Map();
    for(const [name,n] of [...scopes].sort((a,b)=>a[0]==='pandorasaga.com/'?-1:b[0]==='pandorasaga.com/'?1:scopeName(a[0]).localeCompare(scopeName(b[0]),'ru'))){const label=scopeName(name)+' · '+n.all+(n.ru<n.all?' ('+(n.all-n.ru)+' JP)':'');scope.add(new Option(label,name));const category=siteGroups.get(name)||'Другие архивы';if(!switchGroups.has(category)){const group=document.createElement('optgroup');group.label=category;switchGroups.set(category,group);}switchGroups.get(category).append(new Option(label,name));}
    for(const category of [...new Set([...siteGroups.values(),...switchGroups.keys()])]){const group=switchGroups.get(category);if(group)siteSwitch.append(group);}
    scope.value=hadReview&&[...scope.options].some(o=>o.value===previousScope)?previousScope:'';
    search.value=hadReview?previousSearch:'';language.value=hadReview?previousLanguage:'';visualFilter.value=hadReview?previousVisual:'';bodySearch.checked=hadReview&&previousBody;
    controls.hidden=false;setReaderOpen(true);
    const requestedHash=location.hash,target=bookmarkTarget(review.pages,requestedHash),savedTarget=rememberPosition&&!requestedHash&&prefs.last?bookmarkTarget(review.pages,'#page='+prefs.last):null;
    if(hadReview&&old&&review.pages.has(old)){navigate(old,oldEntry?.fragment||'',true,oldEntry?.position||null);updateStatus.textContent='Архив обновлён. Текущая страница сохранена.';}
    else if(target){renderList(target,false);openBookmark();updateStatus.textContent='Архив открыт.';}
    else if(!hadReview&&savedTarget){scope.value=review.pages.get(savedTarget).scope;renderList(savedTarget,false);show(savedTarget);updateStatus.textContent='Продолжено чтение сохранённой страницы.';}
    else{renderList();openBookmark();updateStatus.textContent=hadReview?'Архив обновлён. Предыдущая страница отсутствует в новой копии.':'Архив открыт.';}
    if(current&&(hadReview||target||!/^#(?:page|site)=/.test(requestedHash)))syncPageAddress(current);
    if(fromCache)storageStatus.textContent='Открыта сохранённая копия с этого устройства.';
    else if(!fromCloud&&hasStored&&autoSave.checked&&storageAvailable){try{await saveCurrent();if(token===generation)updateStatus.textContent+=' Сохранённая копия обновлена.';}catch(e){if(token===generation)storageError(e);}}
    return true;
  }catch(e){if(token===generation){updateStatus.textContent='Не удалось открыть: '+e.message+(review?' Текущая копия не изменена.':'');if(!review)status.textContent='Выберите корректный ZIP приватного обзора';}return false;}
  finally{if(token===generation){opening=false;syncStorage();}}
}
function storageError(e){storageStatus.textContent='Локальное хранилище: '+(e?.message||'операция не выполнена')+'. ZIP можно открыть обычным способом.';}
async function loadStored(auto=false){if(storageBusy||auto&&(cloudImporting||cloudBusy))return;storageBusy=true;syncStorage();const token=generation,epoch=cloudEpoch;try{const record=await archiveCache('get');hasStored=!!record;if(!record){storageStatus.textContent='Сохранённой копии на устройстве нет.';return;}if(record.version!==1||!(record.blob instanceof Blob)){storageStatus.textContent='Сохранённая копия повреждена. Удалите её или замените новым ZIP.';return;}if(token!==generation||auto&&(epoch!==cloudEpoch||cloudImporting||cloudBusy))return;autoSave.checked=record.automatic===true;document.querySelector('.reader-manual').open=true;await openBlob(record.blob,record.name,true);}catch(e){storageError(e);if(auto)storageAvailable=false;}finally{storageBusy=false;syncStorage();}}

function followBookmark(){const opened=openBookmark();if(!opened&&cloudKey&&!cloudBusy&&!opening&&/^#(?:page|site)=[a-f0-9]{24}$/.test(location.hash))loadCloud(cloudKey);}
function syncCloud(){const busy=cloudBusy||cloudImporting;cloudInput.disabled=busy||!cloud||!globalThis.crypto?.subtle;cloudRefresh.disabled=busy||!(cloudKey||pendingCloudKey);cloudForget.disabled=busy||!(cloudKey||pendingCloudKey);}
async function loadCloud(key,remember=false){
  if(cloudBusy||!cloud)return false;
  const epoch=++cloudEpoch,token=generation;cloudBusy=true;syncCloud();
  cloudStatus.textContent='Получаю зашифрованный архив из GitHub…';setConnectionLabel('Проверка обновлений…','busy');
  try{
    let cached=null;
    if(!remember){try{cached=await cloud.cacheStore('get');}catch{}}
    if(epoch!==cloudEpoch||token!==generation)return false;
    const result=await cloud.download(key,(done,total,stage)=>{
      // Another part may finish hashing after Promise.all rejected. Its late
      // progress must not erase the final error or the next retry's status.
      if(epoch!==cloudEpoch||token!==generation||!cloudBusy)return;
      cloudStatus.textContent=stage==='key'?'Проверяю соответствие ключа сборке…':stage==='cache'?'Проверяю сохранённую зашифрованную копию…':stage==='decrypt'?'Все части получены. Проверяю подлинность и расшифровываю архив…':'Ключ подходит. Загружаю и проверяю части: '+done+' / '+total;
    },remember||!cloudMode?'':reviewHash,cached);
    if(epoch!==cloudEpoch||token!==generation)return false;
    if(!result.unchanged){
      cloudStatus.textContent='Архив расшифрован, проверяю HTML…';
      if(!await openBlob(result.blob,result.manifest.filename,false,true))throw Error(updateStatus.textContent||'Архив не прошёл проверку HTML');
      if(epoch!==cloudEpoch)return false;
    }
    cloudKey=key;pendingCloudKey=null;
    let storageWarning='';
    let keySaved=true;
    if(remember){try{await cloud.keyStore('put',key);}catch{keySaved=false;storageWarning=' Ключ не удалось сохранить: при следующем посещении подключите его снова.';}}
    if(epoch!==cloudEpoch)return false;
    if(keySaved&&result.record){try{await cloud.cacheStore('put',result.record);}catch{storageWarning+=' Зашифрованный кэш недоступен; при повторном входе архив будет загружен снова.';}}
    if(epoch!==cloudEpoch)return false;
    cloudStatus.textContent=(result.offline?'Сеть или обновление недоступны. Открыта последняя проверенная зашифрованная копия: ':'Подключено к GitHub: ')+result.manifest.translated+' / '+result.manifest.pages+' русских HTML. '+(result.unchanged?'Уже открыта актуальная версия.':result.cached?'Сборка открыта из зашифрованного кэша.':'Сборка открыта и проверена.')+storageWarning;
    const older=archiveVersion(result.manifest.zipSha256,versionStatus.dataset.baseline,versionStatus.dataset.extended)==='other';setConnectionLabel(result.offline?'Офлайн-копия':older?'Предыдущая сборка':'Актуальная сборка',result.offline||older?'warning':'online');
    settingsSummary.textContent='Настройки архива · '+result.manifest.translated+' / '+result.manifest.pages+' RU';settings.open=false;
    if(renderError)cloudStatus.textContent+=' Архив расшифрован, но текущая страница не отобразилась. Выберите другую страницу; причина указана ниже.';
    if(archiveVersion(result.manifest.zipSha256,versionStatus.dataset.baseline,versionStatus.dataset.extended)==='other')cloudStatus.textContent+=' Каталог сайта новее доступной сборки; часть новых страниц может отсутствовать.';
    return true;
  }catch(e){if(epoch===cloudEpoch){setConnectionLabel(review?'Обновление не удалось':'Ошибка подключения','warning');settings.open=true;if(e?.code==='KEY_MISMATCH'&&pendingCloudKey===key)pendingCloudKey=null;cloudStatus.textContent='Не удалось открыть из GitHub: '+(e?.message||'ошибка загрузки')+(review?' Текущая копия сохранена.':'')+(pendingCloudKey===key?' Ключ сохранён только в памяти этой вкладки. Нажмите «Открыть / проверить обновление» для повторной попытки.':'');}return false;}
  finally{cloudBusy=false;syncCloud();}
}
async function initCloud(){
  syncCloud();
  if(!globalThis.crypto?.subtle){cloudStatus.textContent='WebCrypto недоступен. Для проверки ключа и ZIP нужен современный браузер и защищённый HTTPS-адрес.';return;}
  if(!cloud){cloudStatus.textContent='Скрипт облачного загрузчика не загружен. Обновите страницу или используйте резервный ZIP.';await loadStored(true);return;}
  const token=generation,epoch=cloudEpoch;
  try{const key=await cloud.keyStore('get');if(token!==generation||epoch!==cloudEpoch||cloudImporting)return;if(key){cloudKey=key;syncCloud();if(await loadCloud(key))return;}else cloudStatus.textContent='Подключите личный ключ один раз. После этого архив будет загружаться автоматически.';}
  catch(e){if(epoch!==cloudEpoch||cloudImporting)return;cloudStatus.textContent='Хранилище ключа недоступно. Выберите ключ заново или откройте ZIP вручную.';}
  if(token===generation&&epoch===cloudEpoch&&!review&&!cloudImporting)await loadStored(true);
}
function updateDiagnostics(){
  if(!diagnosticText)return;
  let deflate=false;try{new DecompressionStream('deflate-raw');deflate=true;}catch{}
  const script=[...document.scripts].find(s=>s.getAttribute('src')?.startsWith('private-review.js?'));
  const version=script?new URL(script.src).searchParams.get('v'):'unknown';
  const yes=v=>v?'да':'нет';
  diagnosticText.value=[
    'Версия просмотрщика: '+version,
    'Защищённый контекст: '+yes(globalThis.isSecureContext),
    'WebCrypto: '+yes(globalThis.crypto?.subtle),
    'Deflate-raw: '+yes(deflate),
    'IndexedDB API: '+yes(globalThis.indexedDB),
    'Облачный загрузчик: '+yes(cloud),
    'Ключ в памяти: '+yes(cloudKey||pendingCloudKey),
    'Проверенный архив открыт: '+yes(review),
    'Статус: '+cloudStatus.textContent
  ].join('\n');
}
if(diagnosticPanel&&diagnosticText&&diagnosticCopy){
  diagnosticPanel.addEventListener('toggle',()=>{if(diagnosticPanel.open)updateDiagnostics();});
  new MutationObserver(()=>{if(diagnosticPanel.open)updateDiagnostics();}).observe(cloudStatus,{childList:true,characterData:true,subtree:true});
  diagnosticCopy.addEventListener('click',async()=>{updateDiagnostics();try{await navigator.clipboard.writeText(diagnosticText.value);diagnosticResult.textContent='Диагностика скопирована.';}catch{diagnosticText.focus();diagnosticText.select();diagnosticResult.textContent='Текст выделен. Нажмите Ctrl+C.';}});
}
cloudInput.addEventListener('change',async()=>{
  const selected=cloudInput.files[0];cloudInput.value='';if(!selected||cloudBusy||cloudImporting)return;
  const epoch=++cloudEpoch;pendingCloudKey=null;cloudImporting=true;syncCloud();cloudStatus.textContent='Проверяю выбранный ключ…';
  try{if(selected.size>8192)throw Error('Выберите файл .pem, а не ZIP');const key=await cloud.importKey(await selected.text());if(epoch!==cloudEpoch)return;pendingCloudKey=key;await loadCloud(key,true);}
  catch(e){if(epoch===cloudEpoch)cloudStatus.textContent='Не удалось подключить ключ: '+(e?.message||'неверный файл');}
  finally{cloudImporting=false;syncCloud();}
});
cloudRefresh.addEventListener('click',()=>{if(pendingCloudKey)loadCloud(pendingCloudKey,true);else if(cloudKey)loadCloud(cloudKey);});
cloudForget.addEventListener('click',async()=>{
  if(cloudBusy)return;cloudBusy=true;syncCloud();
  cloudKey=null;pendingCloudKey=null;rememberPosition=false;savedMode.checked=false;prefs={version:1,last:'',favorites:[]};favoritesOnly.checked=false;writePrefs();if(cloudMode)resetView();
  try{await cloud.keyStore('delete');cloudStatus.textContent='Ключ удалён с этого устройства вместе с зашифрованным кэшем. Личный архив закрыт.';}
  catch(e){cloudStatus.textContent='Ключ закрыт в этой вкладке, но не удалось удалить сохранённые данные: '+(e?.message||'ошибка хранилища')+'. Очистите данные этого сайта в настройках браузера, если нужно удалить сохранённый ключ.';}
  finally{cloudBusy=false;syncCloud();}
});
file.addEventListener('change',()=>{if(file.files.length){++cloudEpoch;const selected=file.files[0];file.value='';openBlob(selected,selected.name);}});
for(const type of ['dragenter','dragover'])drop.addEventListener(type,e=>{if(e.dataTransfer?.types.includes('Files')){e.preventDefault();drop.classList.add('is-dragging');e.dataTransfer.dropEffect='copy';}});
drop.addEventListener('dragleave',()=>drop.classList.remove('is-dragging'));drop.addEventListener('drop',e=>{e.preventDefault();drop.classList.remove('is-dragging');const files=e.dataTransfer?.files;if(files?.length===1){++cloudEpoch;openBlob(files[0],files[0].name);}else updateStatus.textContent='Выберите один архив ZIP.';});
focus.addEventListener('click',()=>setFocus(focus.getAttribute('aria-pressed')!=='true'));
document.addEventListener('keydown',e=>{if(e.key==='Escape'&&focus.getAttribute('aria-pressed')==='true')setFocus(false);});
save.addEventListener('click',async()=>{if(opening||storageBusy||!reviewBlob||cloudMode)return;storageBusy=true;syncStorage();try{await saveCurrent();}catch(e){storageError(e);}finally{storageBusy=false;syncStorage();}});
restoreSaved.addEventListener('click',()=>loadStored());forget.addEventListener('click',async()=>{if(storageBusy)return;storageBusy=true;syncStorage();try{await archiveCache('delete');hasStored=false;autoSave.checked=false;storageStatus.textContent='Сохранённая копия удалена. Текущий просмотр можно закрыть отдельно.';}catch(e){storageError(e);}finally{storageBusy=false;syncStorage();}});
savedMode.addEventListener('change',()=>{rememberPosition=savedMode.checked;if(rememberPosition&&current)prefs.last=pageId(current);else prefs.last='';writePrefs();updateFavorites();});
favorite.addEventListener('click',()=>{if(!current)return;const id=pageId(current);prefs.favorites=prefs.favorites.includes(id)?prefs.favorites.filter(x=>x!==id):[id,...prefs.favorites].slice(0,200);writePrefs();renderList();});
favoritesOnly.addEventListener('change',()=>{if(favoritesOnly.checked){scope.value='';search.value='';language.value='';visualFilter.value='';bodySearch.checked=false;}renderList();});
siteSwitch.addEventListener('change',()=>{if(siteSwitch.value)openSiteStart(siteSwitch.value,true);else updateBreadcrumb(review?.pages.get(current));});siteHome.addEventListener('click',()=>{const p=review?.pages.get(current);if(p)openSiteStart(p.scope);});allSites.addEventListener('click',()=>{scope.value='';resetFilters();renderList(current);setFocus(false);setSidebar(true);revealActivePage();search.focus({preventScroll:true});});
resume.addEventListener('click',()=>{const path=review&&bookmarkTarget(review.pages,'#page='+prefs.last);if(path)navigate(path);});
copyLink.addEventListener('click',async()=>{if(!current)return;const url=new URL(location.href);url.hash=pageBookmark(current);try{await navigator.clipboard.writeText(url.href);notice.textContent='Ссылка скопирована.';}catch{notice.textContent='Откройте «Ссылка» и скопируйте адрес из адресной строки.';}});
zoom.addEventListener('change',()=>applyViewOptions(frame.contentDocument));
fitWidth.addEventListener('click',()=>{zoom.value='fit';applyViewOptions(frame.contentDocument);});
skipContent.addEventListener('click',()=>{if(contentTarget?.isConnected){contentTarget.scrollIntoView({block:'start',inline:'nearest'});frame.focus({preventScroll:true});}});
linkHints.addEventListener('change',()=>applyViewOptions(frame.contentDocument));
readingStyle.addEventListener('change',()=>applyViewOptions(frame.contentDocument));
adaptiveStyle.addEventListener('change',()=>applyViewOptions(frame.contentDocument));layoutRepair.addEventListener('click',()=>{readingStyle.checked=true;applyViewOptions(frame.contentDocument);});
galleryOpen.addEventListener('click',()=>{gallery.hidden=!gallery.hidden;if(!gallery.hidden){renderGallery();gallery.scrollIntoView({block:'nearest'});}else galleryList.replaceChildren();});
el('reader-gallery-close').addEventListener('click',()=>{gallery.hidden=true;galleryList.replaceChildren();galleryOpen.focus();});
imagePrev.addEventListener('click',()=>moveImage(-1));imageNext.addEventListener('click',()=>moveImage(1));lightbox.addEventListener('keydown',e=>{if(e.key==='ArrowLeft'||e.key==='ArrowRight'){e.preventDefault();moveImage(e.key==='ArrowLeft'?-1:1);}});
el('reader-image-close').addEventListener('click',()=>lightbox.close());lightbox.addEventListener('close',()=>{imageIndex=-1;lightboxImage.removeAttribute('src');lightboxCaption.textContent='';imageCounter.textContent='';});
el('reader-clear-filters').addEventListener('click',()=>{resetFilters();renderList();});
el('reader-empty-reset').addEventListener('click',()=>{scope.value='';resetFilters();renderList();});
function handleFindKey(e){if(!review||frame.hidden)return;if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='f'){e.preventDefault();toggleFind(true);}else if(e.key==='Escape'&&!findPanel.hidden){e.preventDefault();toggleFind(false);}}
document.addEventListener('keydown',handleFindKey);findToggle.addEventListener('click',()=>toggleFind(findPanel.hidden));findClose.addEventListener('click',()=>toggleFind(false));findInput.addEventListener('input',()=>scanFind(true));findInput.addEventListener('keydown',e=>{if(e.key==='Enter'){e.preventDefault();moveFind(e.shiftKey?-1:1);}});findPrev.addEventListener('click',()=>moveFind(-1));findNext.addEventListener('click',()=>moveFind(1));sortPages.addEventListener('change',()=>renderList());
search.addEventListener('input',()=>renderList());bodySearch.addEventListener('change',()=>renderList());scope.addEventListener('change',()=>{resetFilters();if(scope.value&&openSiteStart(scope.value))return;renderList();});language.addEventListener('change',()=>renderList());visualFilter.addEventListener('change',()=>renderList());back.addEventListener('click',()=>moveHistory(-1));forward.addEventListener('click',()=>moveHistory(1));select.addEventListener('change',()=>show(select.value));prev.addEventListener('click',()=>{if(select.selectedIndex>0){select.selectedIndex--;show(select.value);}});next.addEventListener('click',()=>{if(select.selectedIndex<select.options.length-1){select.selectedIndex++;show(select.value);}});
el('private-review-close').addEventListener('click',()=>{file.value='';resetView();});window.addEventListener('hashchange',followBookmark);document.addEventListener('click',e=>{const a=e.target.closest?.('#site-chooser a');if(a&&a.pathname===location.pathname&&a.hash===location.hash&&a.hash.startsWith('#site='))followBookmark();});bookmark.addEventListener('click',()=>{if(bookmark.hash===location.hash)openBookmark();});window.addEventListener('pagehide',()=>{captureScroll();clearBlobs();});window.addEventListener('pageshow',e=>{if(e.persisted&&review&&current&&!frame.hidden){const entry=history.current();show(current,entry?.fragment||'',false,entry?.position||null);}});syncStorage();openBookmark();initCloud();
})();
