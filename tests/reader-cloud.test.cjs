'use strict';
const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const vm=require('node:vm');
const {webcrypto}=require('node:crypto');
const {encryptedFixture}=require('./reader-cloud-fixture.cjs');

// Test real encrypted downloads with virtual network time. No production
// timeout is shortened and no cryptographic check is replaced by a stub.
function clock(){
 let now=0,id=0;const pending=new Map();
 const flush=()=>new Promise(resolve=>setImmediate(resolve));
 return {
  get now(){return now;},get pending(){return pending.size;},
  setTimeout(fn,delay){const key=++id;pending.set(key,{at:now+delay,fn});return key;},
  clearTimeout(key){pending.delete(key);},
  async advance(ms){
   const end=now+ms;
   while(true){
    const due=[...pending].filter(([,timer])=>timer.at<=end).sort((a,b)=>a[1].at-b[1].at||a[0]-b[0])[0];
    if(!due)break;
    now=due[1].at;pending.delete(due[0]);due[1].fn();await flush();
   }
   now=end;await flush();
  }
 };
}
function reader(time,fetch){
 const context={module:{exports:{}},URL,Uint8Array,TextDecoder,Blob,AbortController,atob,
  crypto:webcrypto,location:{href:'https://archive.example/private-review.html',origin:'https://archive.example'},
  fetch,setTimeout:time.setTimeout,clearTimeout:time.clearTimeout};
 vm.runInNewContext(fs.readFileSync(require.resolve('../site/reader-cloud.js'),'utf8'),context);
 return context.module.exports;
}
async function until(predicate){
 for(let i=0;i<1000;i++){
  if(predicate())return;
  await new Promise(resolve=>setTimeout(resolve,1));
 }
 assert.fail('asynchronous operation did not reach the expected state');
}
function response(time,bytes,signal,{delay=60000,stall=false,chunkEvery=0}={}){
 let timer,finished=false;
 return new Response(new ReadableStream({
  start(controller){
   const aborted=()=>{
    if(finished)return;
    finished=true;time.clearTimeout(timer);controller.error(signal.reason);
   };
   if(signal.aborted){aborted();return;}
   signal.addEventListener('abort',aborted,{once:true});
   if(stall)return;
   let offset=0;
   const deliver=()=>{
    if(finished)return;
    const end=chunkEvery?Math.min(offset+1,bytes.length):bytes.length;
    controller.enqueue(bytes.subarray(offset,end));offset=end;
    if(offset===bytes.length){finished=true;signal.removeEventListener('abort',aborted);controller.close();}
    else timer=time.setTimeout(deliver,chunkEvery);
   };
   timer=time.setTimeout(deliver,delay);
  },
  cancel(){finished=true;time.clearTimeout(timer);}
 }));
}
const clear=Buffer.alloc(1024,65),fixture=encryptedFixture(clear,undefined,{partCount:8});
function network(time,options=()=>({})){const calls=[];return {calls,fetch:async(url,{signal})=>{
 const filename=new URL(url).pathname.split('/').pop();
 if(filename==='manifest.json')return new Response(JSON.stringify(fixture.manifest));
 const index=Number(filename.match(/^part-(\d{3})\.bin$/)?.[1]);
 assert(Number.isInteger(index)&&index<fixture.parts.length);
 calls.push({index,time:time.now,signal});
 return response(time,fixture.parts[index],signal,options(index));
 }};}

test('a healthy encrypted download can exceed ninety seconds across worker batches',async()=>{
 const time=clock(),net=network(time),cloud=reader(time,net.fetch),key=await cloud.importKey(fixture.pem);
 const completed=[];let result,error;
 const task=cloud.download(key,(done,total,phase)=>{if(phase==='parts'&&done)completed.push(done);}).then(value=>{result=value;},e=>{error=e;});
 await until(()=>net.calls.length===4);
 await time.advance(60000);await until(()=>net.calls.length===8||error);
 assert.equal(error,undefined);assert.equal(completed.length,4);
 await time.advance(60000);await task;
 assert.equal(error,undefined,'active downloads must not expire at a fixed overall ninety-second deadline');
 assert.deepEqual(Buffer.from(await result.blob.arrayBuffer()),clear);
 assert.equal(completed.at(-1),8);assert.equal(time.pending,0);
});

test('each active request has its own idle deadline despite other workers making progress',async()=>{
 const time=clock(),net=network(time,index=>index===0?{stall:true}:{delay:40000}),cloud=reader(time,net.fetch),key=await cloud.importKey(fixture.pem);
 let error;const task=cloud.download(key).catch(e=>{error=e;});
 await until(()=>net.calls.length===4);
 await time.advance(40000);await until(()=>net.calls.length===7||error);
 await time.advance(40000);await until(()=>net.calls.length===8||error);
 assert.equal(error,undefined);assert.equal(net.calls[0].signal.aborted,false);
 await time.advance(10000);await task;
 assert.equal(error?.name,'AbortError');assert.equal(net.calls[0].signal.aborted,true);
 assert.equal(net.calls[7].signal.aborted,true,'failed worker cancels remaining requests');
 assert.equal(time.pending,0);
});

test('received bytes extend a single request deadline and caller cancellation still wins',async()=>{
 const time=clock(),caller=new AbortController(),payload=Buffer.from([1,2,3]);
 const cloud=reader(time,async(_url,{signal})=>response(time,payload,signal,{delay:70000,chunkEvery:70000}));
 const task=cloud.boundedFetch(new URL('https://archive.example/part-000.bin'),3,caller.signal);
 for(let i=0;i<3;i++)await time.advance(70000);
 assert.deepEqual(Buffer.from(await task),payload);assert.equal(time.pending,0);
 const next=cloud.boundedFetch(new URL('https://archive.example/part-001.bin'),3,caller.signal);
 const rejected=assert.rejects(next,{name:'AbortError'});caller.abort();await rejected;
 assert.equal(time.pending,0);
});

test('waiting for response headers also expires and an already cancelled caller cannot start work',async()=>{
 const time=clock(),signals=[];
 const cloud=reader(time,async(_url,{signal})=>{
  signals.push(signal);
  return new Promise((_resolve,reject)=>{
   if(signal.aborted)reject(signal.reason);
   else signal.addEventListener('abort',()=>reject(signal.reason),{once:true});
  });
 });
 const task=cloud.boundedFetch(new URL('https://archive.example/manifest.json'),256*1024);
 const rejected=assert.rejects(task,{name:'AbortError'});
 await time.advance(89999);assert.equal(signals[0].aborted,false);
 await time.advance(1);await rejected;assert.equal(signals[0].aborted,true);assert.equal(time.pending,0);
 const caller=new AbortController();caller.abort();
 await assert.rejects(cloud.boundedFetch(new URL('https://archive.example/manifest.json'),256*1024,caller.signal),{name:'AbortError'});
 assert.equal(time.pending,0);
});
