'use strict';
const assert=require('node:assert/strict');
const {createHash}=require('node:crypto');
const {zip}=require('./private-review.test.cjs');

module.exports=async function readerOfficialWidget(browser,base){
 const context=await browser.newContext({viewport:{width:1366,height:768},serviceWorkers:'block'});
 const errors=[];let external=0;
 try{
  await context.route('**/*',route=>{if(new URL(route.request().url()).origin!==base){external++;return route.abort();}return route.continue();});
  const page=await context.newPage();page.on('pageerror',error=>errors.push(String(error)));
  const prefix='raw_import/official-widget-fixture--12345678/clean/pages/';
  const cases=[{}, {url:'https://pandorasaga.com/support/support6_1.html'}, {scope:'other.example/'},
   {extra:'<p>Сохранённая публикация</p>'}, {extra:'Дополнительный текст'}, {active:true}, {height:400},
   {widget:'other'}, {template:'main_body_base'}, {url:'https://pandorasaga.com/index.action?mode=other'},
   {url:'https://other.example/index.action'}, {url:'https://user:pass@pandorasaga.com/index.action'}, {status:'no-compatible-edition'}];
  const paths=cases.map((_,i)=>prefix+(i+1).toString(16).repeat(24)+'.html');
  const style='width:473px; height:350px; margin:16px auto 6px auto;';
  const label='Публикации с хештегом #Pandorasaga';
  const html=cases.map((c,i)=>'<!doctype html><html><head><title>Синтетический неактивный виджет</title><style>body{font:12px/17px Arial}.index_main{width:495px}.info_main{width:495px}</style></head><body><h1 id="case-'+i+'">Проверка '+i+'</h1><div class="'+(c.template||'body_shadow')+'"><div class="index_main"><div class="info_main"><div style="'+style.replace('350px',(c.height||350)+'px')+'">\n'+
   '<a class="twitter-timeline" data-dnt="true" data-widget-id="'+(c.widget||'261005737927512064')+'" lang="ja"'+(c.active?' href="'+paths[0].split('/').pop()+'"':'')+'>'+label+'</a>\n'+(c.extra||'')+'</div><p id="next-section">Следующий раздел</p></div></div></div></body></html>');
  const manifest={version:1,status:'private-review-only',pages:paths.map((path,i)=>({path,scope:cases[i].scope||'pandorasaga.com/',url:cases[i].url||'https://pandorasaga.com/index.action',title:'Виджет '+i,status:cases[i].status||'translated',visual:{placeholderImages:0,emptyCssReferences:0},outputSha256:createHash('sha256').update(html[i]).digest('hex')}))};
  const bytes=zip([['review-manifest.json',JSON.stringify(manifest)],...paths.map((path,i)=>[path,html[i]])]);
  await page.goto(base+'/private-review.html#page='+'1'.repeat(24));await page.locator('.reader-manual summary').click();
  await page.locator('#private-review-file').setInputFiles({name:'synthetic-official-widget.zip',mimeType:'application/zip',buffer:bytes});
  const frame=page.frameLocator('#private-review-frame');await frame.locator('#case-0').waitFor({state:'attached'});await page.locator('#reader-settings').evaluate(e=>e.open=false);
  const measure=()=>frame.locator('.twitter-timeline').evaluate(a=>{const box=a.parentElement,r=box.getBoundingClientRect(),text=a.getBoundingClientRect(),next=box.nextElementSibling.getBoundingClientRect();return {height:r.height,width:r.width,bottom:r.bottom,text:a.textContent,textHeight:text.height,textTop:text.top,textBottom:text.bottom,style:box.getAttribute('style'),html:box.innerHTML,marked:box.hasAttribute('data-reader-empty-official-timeline'),next:next.top,local:a.hasAttribute('data-review-path')};});
  const compact=await measure();assert(compact.marked);assert.equal(compact.text,label);assert.equal(compact.height,17);assert.equal(compact.width,473);assert(compact.textBottom<=compact.bottom);assert(compact.next>compact.bottom);assert.equal(compact.style,style);
  await page.locator('#reader-display-menu').evaluate(e=>e.open=true);await page.locator('#reader-adaptive-style').uncheck();
  const original=await measure();assert.equal(original.height,350);assert.equal(original.style,compact.style);assert.equal(original.html,compact.html);assert.equal(original.text,label);assert.equal(original.width,compact.width);assert.equal(original.next-compact.next,333);
  await page.locator('#reader-adaptive-style').check();assert.equal((await measure()).height,17);
  await page.locator('#reader-reading-style').check();const readable=await measure();assert.equal(readable.text,label);assert(readable.height<350);assert(readable.textBottom<=readable.bottom+1);
  await page.locator('#reader-reading-style').uncheck();await page.locator('#reader-adaptive-style').uncheck();assert.equal((await measure()).height,350);await page.locator('#reader-adaptive-style').check();
  await page.setViewportSize({width:390,height:844});await page.locator('#reader-zoom').selectOption('fit');await page.locator('#reader-display-menu').evaluate(e=>e.open=false);
  const mobile=await measure();assert(mobile.marked);assert(mobile.height<17);assert(mobile.textBottom<=mobile.bottom+1);assert.equal(mobile.text,label);
  await page.setViewportSize({width:1366,height:768});await page.locator('#reader-display-menu').evaluate(e=>e.open=true);await page.locator('#reader-zoom').selectOption('100');await page.locator('#reader-display-menu').evaluate(e=>e.open=false);
  for(let i=1;i<cases.length;i++){
   await page.evaluate(id=>location.hash='#page='+id,(i+1).toString(16).repeat(24));await frame.locator('#case-'+i).waitFor({state:'attached'});
   const state=await measure();assert.equal(state.marked,false,'Other pages, live links or additional content must remain unchanged: '+i);assert.equal(state.height,cases[i].height||350);assert.equal(state.text,label);
   if(cases[i].active)assert(state.local,'An available local link must remain available');
   if(cases[i].extra)assert(await frame.locator('.info_main').innerText().then(s=>s.includes(cases[i].extra.replace(/<[^>]+>/g,''))));
  }
  assert.equal(external,0);assert.deepEqual(errors,[]);
 }finally{await context.close();}
};
