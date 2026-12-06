'use strict';
const assert=require('node:assert/strict');

// Run inside the smoke test's real browser after its synthetic encrypted
// release has opened. No owner's key, archive or plaintext fixture is saved.
module.exports=async function verifyEncryptedCacheStorage(page,manifest){
 const result=await page.evaluate(async expected=>{
  const cloud=globalThis.PandoraReaderCloud;
  const digest=async bytes=>[...new Uint8Array(await crypto.subtle.digest('SHA-256',bytes))].map(x=>x.toString(16).padStart(2,'0')).join('');
  const raw=async(action,value)=>{
   const db=await new Promise((resolve,reject)=>{const r=indexedDB.open('pandora-reader-key-v1',1);r.onsuccess=()=>resolve(r.result);r.onerror=()=>reject(r.error);});
   try{return await new Promise((resolve,reject)=>{
    const tx=db.transaction('keys',action==='get'?'readonly':'readwrite'),store=tx.objectStore('keys');
    const request=action==='get'?store.get('cipher'):store.put(value,'cipher');
    tx.oncomplete=()=>resolve(request.result);tx.onerror=()=>reject(tx.error);tx.onabort=()=>reject(tx.error);
   });}finally{db.close();}
  };
  const stored=await raw('get');
  if(!(stored?.cipher instanceof Blob))throw new Error('Ciphertext must persist as a Blob, not an inline typed array');
  const bytes=new Uint8Array(await stored.cipher.arrayBuffer()),key=await cloud.keyStore('get');
  const proof={storedKeys:Object.keys(stored).sort(),type:stored.cipher.constructor.name,size:stored.cipher.size,
   ciphertextSha256:await digest(bytes),keyExtractable:key.extractable};
  try{
   const normalized=await cloud.cacheStore('get');proof.normalizedTypedArray=normalized.cipher instanceof Uint8Array;
   proof.normalizedCiphertextSha256=await digest(normalized.cipher);
   const opened=await cloud.cachedRelease(normalized,key,expected);proof.blobZipSha256=await digest(await opened.blob.arrayBuffer());
   // Older versions stored the exact ciphertext inline. The new reader must
   // still authenticate and open that record without downloading it again.
   await raw('put',{...stored,cipher:bytes});
   const legacy=await cloud.cacheStore('get');proof.legacyTypedArray=legacy.cipher instanceof Uint8Array;
   proof.legacyZipSha256=await digest(await (await cloud.cachedRelease(legacy,key,expected)).blob.arrayBuffer());
   const corrupt=bytes.slice();corrupt[0]^=1;await raw('put',{...stored,cipher:new Blob([corrupt])});
   try{await cloud.cachedRelease(await cloud.cacheStore('get'),key,expected);}catch(error){proof.corruptBlobError=error.message;}
   await raw('put',{...stored,cipher:new Blob([bytes.subarray(1)])});
   try{await cloud.cacheStore('get');}catch(error){proof.wrongBlobSizeError=error.message;}
   // An unrelated plaintext field must never become part of the stored row.
   await cloud.cacheStore('put',{...normalized,blob:new Blob(['not ciphertext']),extra:'not cache metadata'});
   const rewritten=await raw('get');proof.rewrittenKeys=Object.keys(rewritten).sort();proof.rewrittenBlob=rewritten.cipher instanceof Blob;
   proof.rewrittenCiphertextSha256=await digest(await rewritten.cipher.arrayBuffer());
  }finally{await raw('put',stored);}
  return proof;
 },manifest);
 assert.deepEqual(result.storedKeys,['cipher','manifest','version']);
 assert.equal(result.type,'Blob');assert.equal(result.size,manifest.ciphertextBytes);
 assert.equal(result.ciphertextSha256,manifest.ciphertextSha256);assert.equal(result.keyExtractable,false);
 assert.equal(result.normalizedTypedArray,true);assert.equal(result.normalizedCiphertextSha256,manifest.ciphertextSha256);
 assert.equal(result.blobZipSha256,manifest.zipSha256);assert.equal(result.legacyTypedArray,true);assert.equal(result.legacyZipSha256,manifest.zipSha256);
 assert.equal(result.corruptBlobError,'Облачная копия повреждена');assert.equal(result.wrongBlobSizeError,'Размер зашифрованного кэша не совпадает');
 assert.deepEqual(result.rewrittenKeys,['cipher','manifest','version']);assert.equal(result.rewrittenBlob,true);
 assert.equal(result.rewrittenCiphertextSha256,manifest.ciphertextSha256);
 return result;
};
