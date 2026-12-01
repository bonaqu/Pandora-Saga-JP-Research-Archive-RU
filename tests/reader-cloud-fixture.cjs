'use strict';
const {generateKeyPairSync,randomBytes,createCipheriv,createHash,publicEncrypt,constants}=require('node:crypto');
function encryptedFixture(clear,keypair,{partCount=2,pages=2,translated=1}={}){
 const pair=keypair||generateKeyPairSync('rsa',{modulusLength:3072});
 const aes=randomBytes(32),nonce=randomBytes(12),c=createCipheriv('aes-256-gcm',aes,nonce);
 const cipher=Buffer.concat([c.update(clear),c.final(),c.getAuthTag()]);
 const wrapped=publicEncrypt({key:pair.publicKey,padding:constants.RSA_PKCS1_OAEP_PADDING,oaepHash:'sha256'},aes);
 const sha=b=>createHash('sha256').update(b).digest('hex');
 const parts=Array.from({length:partCount},(_,i)=>cipher.subarray(Math.floor(cipher.length*i/partCount),Math.floor(cipher.length*(i+1)/partCount)));
 const manifest={version:1,algorithm:'RSA-OAEP-3072-SHA256+A256GCM',zipSha256:sha(clear),zipBytes:clear.length,ciphertextSha256:sha(cipher),ciphertextBytes:cipher.length,wrappedKey:wrapped.toString('base64'),nonce:nonce.toString('base64'),filename:'Pandora-Saga-RU-Private-Review-test.zip',pages,translated,parts:parts.map((p,i)=>({file:'part-'+String(i).padStart(3,'0')+'.bin',bytes:p.length,sha256:sha(p)}))};
 return {manifest,cipher,parts,pair,pem:pair.privateKey.export({type:'pkcs8',format:'pem'})};
}
module.exports={encryptedFixture};
