/* Owner-only release reader: ciphertext over HTTPS; the private key stays in this browser. */
'use strict';
(()=>{
const LIMIT=192*1024*1024, SHA=/^[a-f0-9]{64}$/, PART=/^part-\d{3}\.bin$/;
const fail=message=>{throw new Error(message)};
function decode64(s){
  if(typeof s!=='string'||s.length>16384||!/^[A-Za-z0-9+/]+={0,2}$/.test(s)||s.length%4)fail('Некорректный формат ключа или манифеста');
  return Uint8Array.from(atob(s),x=>x.charCodeAt(0));
}
async function sha(b){return [...new Uint8Array(await crypto.subtle.digest('SHA-256',b))].map(x=>x.toString(16).padStart(2,'0')).join('');}
function validate(m){
  if(!m||m.version!==1||m.algorithm!=='RSA-OAEP-3072-SHA256+A256GCM'||!SHA.test(m.zipSha256||'')||!SHA.test(m.ciphertextSha256||'')||
    !Number.isSafeInteger(m.zipBytes)||m.zipBytes<22||m.zipBytes>LIMIT||m.ciphertextBytes!==m.zipBytes+16||
    !Array.isArray(m.parts)||!m.parts.length||m.parts.length>512||!/^Pandora-Saga-RU-Private-Review-[a-zA-Z0-9-]+\.zip$/.test(m.filename||'')||
    !Number.isSafeInteger(m.pages)||m.pages<1||m.pages>10000||!Number.isSafeInteger(m.translated)||m.translated<0||m.translated>m.pages||
    decode64(m.wrappedKey).length!==384||decode64(m.nonce).length!==12)fail('Некорректный манифест облачного архива');
  let sum=0;
  for(const [i,p] of m.parts.entries()){
    if(!p||!PART.test(p.file)||p.file!=='part-'+String(i).padStart(3,'0')+'.bin'||!Number.isSafeInteger(p.bytes)||p.bytes<1||p.bytes>1024*1024||!SHA.test(p.sha256||''))fail('Некорректная часть облачного архива');
    sum+=p.bytes;
  }
  if(sum!==m.ciphertextBytes)fail('Размер облачного архива не совпадает');
  return m;
}
async function importKey(pem){
  if(typeof pem!=='string'||pem.length>8192)fail('Выберите файл ключа просмотрщика .pem');
  const match=pem.trim().match(/^-----BEGIN PRIVATE KEY-----\s+([A-Za-z0-9+/=\r\n]+)\s+-----END PRIVATE KEY-----$/);
  if(!match)fail('Нужен ключ просмотрщика в формате PKCS#8 PEM');
  let key;try{key=await crypto.subtle.importKey('pkcs8',decode64(match[1].replace(/\s/g,'')),{name:'RSA-OAEP',hash:'SHA-256'},false,['decrypt']);}catch{fail('Не удалось прочитать RSA-ключ просмотрщика. Нужен исходный файл PKCS#8 PEM, а не сертификат или ключ облачного импорта.');}
  if(key.algorithm.modulusLength!==3072)fail('Неверный размер ключа просмотрщика');
  return key;
}
async function unwrap(m,key){
  let raw;
  try{raw=await crypto.subtle.decrypt({name:'RSA-OAEP'},key,decode64(m.wrappedKey));}
  catch{const e=new Error('Ключ не подходит к этой сборке. Выберите именно личный ключ просмотрщика, а не ключ облачного импорта.');e.code='KEY_MISMATCH';throw e;}
  try{return await crypto.subtle.importKey('raw',raw,{name:'AES-GCM'},false,['decrypt']);}
  finally{new Uint8Array(raw).fill(0);}
}
async function decrypt(m,cipher,key){
  validate(m);
  if(cipher.byteLength!==m.ciphertextBytes||await sha(cipher)!==m.ciphertextSha256)fail('Облачная копия повреждена');
  return decryptAuthenticated(m,cipher,await unwrap(m,key));
}
async function decryptAuthenticated(m,cipher,aes){
  let clear;
  try{clear=await crypto.subtle.decrypt({name:'AES-GCM',iv:decode64(m.nonce),tagLength:128},aes,cipher);}
  catch{fail('Проверка подлинности архива не пройдена');}
  if(clear.byteLength!==m.zipBytes||await sha(clear)!==m.zipSha256)fail('Контрольная сумма ZIP не совпадает');
  return clear;
}
async function boundedFetch(url,max,signal){
  // Large releases can take longer than ninety seconds while still making
  // progress. Bound inactivity per request, including the wait for headers;
  // progress in another worker must never keep a stalled request alive.
  const request=new AbortController(),abort=()=>request.abort(signal?.reason);
  let timer,reader;
  const progress=()=>{clearTimeout(timer);timer=setTimeout(()=>request.abort(),90000);};
  if(signal?.aborted)abort();else signal?.addEventListener('abort',abort,{once:true});
  progress();
  try{
    const res=await fetch(url,{cache:'no-store',credentials:'same-origin',redirect:'error',signal:request.signal});
    if(!res.ok)fail('Облачный архив недоступен (HTTP '+res.status+')');
    // Content-Length describes the encoded HTTP representation, not the decoded Fetch body.
    // gzip/deflate framing can enlarge incompressible ciphertext. Cap decoded bytes instead.
    const label=new URL(url).pathname.split('/').pop();
    if(!res.body)fail('Пустой ответ сервера');
    progress();reader=res.body.getReader();const chunks=[];let total=0;
    while(true){
      const {done,value}=await reader.read();if(done)break;
      total+=value.length;if(total>max)fail(label+': распакованный ответ превышает допустимый размер ('+total+' > '+max+' байт)');
      if(value.length){progress();chunks.push(value);}
    }
    const out=new Uint8Array(total);let off=0;for(const c of chunks){out.set(c,off);off+=c.length;}return out;
  }finally{
    clearTimeout(timer);signal?.removeEventListener('abort',abort);
    if(reader)await reader.cancel().catch(()=>{});
  }
}
async function cachedRelease(record,key,expected=null){
  if(!record||record.version!==1||!(record.cipher instanceof Uint8Array))fail('Нет проверенной зашифрованной копии');
  const m=validate(record.manifest);
  if(expected&&(m.ciphertextSha256!==expected.ciphertextSha256||m.zipSha256!==expected.zipSha256||m.wrappedKey!==expected.wrappedKey||m.nonce!==expected.nonce))fail('Сохранена другая версия');
  const manifest=expected||m;
  return {manifest,blob:new Blob([await decrypt(manifest,record.cipher,key)],{type:'application/zip'}),cached:true};
}
async function download(key,progress=()=>{},currentHash='',record=null){
  const base=new URL('reader-release/',location.href);
  if(base.origin!==location.origin)fail('Недопустимый адрес архива');
  const ctrl=new AbortController();
  try{
    let m;
    try{m=validate(JSON.parse(new TextDecoder('utf-8',{fatal:true}).decode(await boundedFetch(new URL('manifest.json',base),256*1024,ctrl.signal))));}
    catch(e){
      if(!currentHash&&record){try{return {...await cachedRelease(record,key),offline:true};}catch{}}
      throw e;
    }
    if(currentHash===m.zipSha256)return {manifest:m,unchanged:true};
    if(record){try{progress(0,m.parts.length,'cache');return await cachedRelease(record,key,m);}catch{/* Cache is stale or invalid; download authenticated bytes. */}}
    progress(0,m.parts.length,'key');
    const aes=await unwrap(m,key);
    progress(0,m.parts.length,'parts');
    const cipher=new Uint8Array(m.ciphertextBytes),offsets=[];let offset=0;
    for(const p of m.parts){offsets.push(offset);offset+=p.bytes;}
    let next=0,done=0;
    async function worker(){
      while(next<m.parts.length){
        const i=next++,p=m.parts[i],partUrl=new URL(p.file,base);partUrl.searchParams.set('v',m.ciphertextSha256);
        const b=await boundedFetch(partUrl,p.bytes,ctrl.signal);
        if(b.byteLength!==p.bytes)fail(p.file+': неверный размер ('+b.byteLength+' вместо '+p.bytes+' байт)');
        if(await sha(b)!==p.sha256)fail(p.file+': контрольная сумма не совпадает');
        cipher.set(b,offsets[i]);progress(++done,m.parts.length,'parts');
      }
    }
    try{await Promise.all(Array.from({length:Math.min(4,m.parts.length)},()=>worker()));}
    catch(e){
      ctrl.abort();
      if(!currentHash&&record){try{return {...await cachedRelease(record,key),offline:true};}catch{}}
      throw e;
    }
    progress(m.parts.length,m.parts.length,'decrypt');
    if(cipher.byteLength!==m.ciphertextBytes||await sha(cipher)!==m.ciphertextSha256)fail('Облачная копия повреждена');
    return {manifest:m,blob:new Blob([await decryptAuthenticated(m,cipher,aes)],{type:'application/zip'}),record:{version:1,manifest:m,cipher}};
  }finally{ctrl.abort();}
}
async function storage(action,slot,value){
  if(!['get','put','delete'].includes(action)||!['reader','cipher'].includes(slot))fail('Некорректная операция хранилища');
  const db=await new Promise((resolve,reject)=>{
    const req=indexedDB.open('pandora-reader-key-v1',1);let stopped=false;
    const timer=setTimeout(()=>{stopped=true;reject(new Error('Хранилище ключа не отвечает'));},5000);
    req.onupgradeneeded=()=>req.result.createObjectStore('keys');
    req.onsuccess=()=>{clearTimeout(timer);if(stopped)req.result.close();else resolve(req.result);};req.onerror=()=>{clearTimeout(timer);reject(req.error);};req.onblocked=()=>{clearTimeout(timer);stopped=true;reject(new Error('Хранилище ключа занято'));};
  });
  try{return await new Promise((resolve,reject)=>{
    const tx=db.transaction('keys',action==='get'?'readonly':'readwrite'),s=tx.objectStore('keys');
    const req=action==='get'?s.get(slot):action==='put'?s.put(value,slot):s.delete(slot);
    if(action==='delete'&&slot==='reader')s.delete('cipher');
    const timer=setTimeout(()=>{try{tx.abort();}catch{}reject(new Error('Хранилище ключа не отвечает'));},5000);
    tx.oncomplete=()=>{clearTimeout(timer);resolve(req.result);};tx.onerror=()=>{clearTimeout(timer);reject(tx.error);};tx.onabort=()=>{clearTimeout(timer);reject(tx.error||new Error('Операция отменена'));};
  });}finally{db.close();}
}
const keyStore=(action,key)=>storage(action,'reader',key);
async function cacheStore(action,record){
  if(action==='put'){
    if(!record||record.version!==1||!(record.cipher instanceof Uint8Array))fail('Нет проверенной зашифрованной копии');
    const manifest=validate(record.manifest);
    if(record.cipher.byteLength!==manifest.ciphertextBytes)fail('Размер зашифрованного кэша не совпадает');
    // IndexedDB serializes typed arrays inline and caps a single value below
    // the reader's 192 MiB release limit. Blob bytes are stored separately;
    // persist only ciphertext and its manifest, never the decrypted ZIP.
    return storage(action,'cipher',{version:1,manifest,cipher:new Blob([record.cipher],{type:'application/octet-stream'})});
  }
  const saved=await storage(action,'cipher',record);
  if(action==='get'&&saved?.cipher instanceof Blob){
    if(saved.version!==1)fail('Нет проверенной зашифрованной копии');
    const manifest=validate(saved.manifest);
    if(saved.cipher.size!==manifest.ciphertextBytes)fail('Размер зашифрованного кэша не совпадает');
    return {version:1,manifest,cipher:new Uint8Array(await saved.cipher.arrayBuffer())};
  }
  // Previously saved Uint8Array records keep their existing read path.
  // cachedRelease still authenticates either representation before opening it.
  return saved;
}
const api={validate,importKey,decrypt,download,keyStore,cacheStore,boundedFetch,cachedRelease};
if(typeof module!=='undefined'&&module.exports)module.exports=api;
else globalThis.PandoraReaderCloud=Object.freeze(api);
})();
