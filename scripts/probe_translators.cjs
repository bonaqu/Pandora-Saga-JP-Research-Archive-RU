/* Probe external full-page translation from browser; no copying of source content. */
'use strict';
const {chromium}=require('playwright-core');
(async()=>{
 const browser=await chromium.launch({executablePath:process.env.CHROME_BIN||'/usr/bin/google-chrome',headless:true,args:['--no-sandbox']});
 try{
 const sources=[['wiki','https://wikiwiki.jp/vippandora/'],['archive','https://web.archive.org/web/20101127185038/https://pandorasaga.com/community/community1_2.html']];
 for(const [type,src] of sources){
  for(const provider of ['yandex','google']){
   const u=provider==='yandex'?'https://translate.yandex.ru/translate?view=compact&url='+encodeURIComponent(src)+'&lang=ja-ru':'https://translate.google.com/translate?sl=ja&tl=ru&u='+encodeURIComponent(src);
   const p=await browser.newPage({locale:'ru-RU'});const x={source:type,provider,status:'unconfirmed'};
   try{
    const response=await p.goto(u,{waitUntil:'domcontentloaded',timeout:22000});
    await p.waitForTimeout(3000);
    const v=await p.evaluate(()=>{let s=document.body?.innerText||'';return {russian:(s.match(/[А-Яа-яЁё]/g)||[]).length,japanese:(s.match(/[\u3040-\u30ff\u3400-\u9fff]/g)||[]).length,characters:s.length}});
    x.http=response?.status()??null;x.finalHost=(new URL(p.url())).hostname;x.characters=v.characters;x.russian=v.russian;x.japanese=v.japanese;
    x.status=v.russian>120&&v.japanese<v.russian?'translation-indicated':'not-confirmed-by-page';
   }catch(e){x.status='request-failed';x.error=String(e?.message||e).slice(0,95)}
   console.log(JSON.stringify(x));await p.close();
  }
 }
 }finally{await browser.close()}
})().catch(e=>{console.error(String(e));process.exitCode=1});
