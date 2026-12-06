'use strict';
const assert=require('node:assert/strict');
const {createHash}=require('node:crypto');
const {zip}=require('./private-review.test.cjs');

// Real top-level browser history and inert iframe documents, using only a
// synthetic official-site archive. No private key or historical page content.
module.exports=async function readerBrowserHistory(browser,base){
 const context=await browser.newContext({viewport:{width:1366,height:900},serviceWorkers:'block'});
 const errors=[];let external=0;
 try{
  await context.route('**/*',route=>{if(new URL(route.request().url()).origin!==base){external++;return route.abort();}return route.continue();});
  const page=await context.newPage();page.on('pageerror',error=>errors.push(String(error)));
  const ids=['1','2','3'].map(n=>n.repeat(24));
  const paths=ids.map(id=>'raw_import/synthetic-history--12345678/clean/pages/'+id+'.html');
  const html=ids.map((id,i)=>'<!doctype html><html lang="ru"><body style="min-height:3200px">'+
   '<h1 id="history-page-'+i+'">Синтетическая страница '+i+'</h1>'+
   '<a id="to-first" href="'+ids[0]+'.html">Начало</a> '+
   '<a id="to-second" href="'+ids[1]+'.html#chapter">Вторая страница</a> '+
   '<a id="to-third" href="'+ids[2]+'.html">Третья страница</a> '+
   '<a id="to-section" href="#section">Раздел</a> '+
   '<h2 id="chapter" style="margin-top:1000px">Глава</h2>'+
   '<h2 id="section" style="margin-top:800px">Раздел</h2></body></html>');
  const manifest={version:1,status:'private-review-only',pages:paths.map((path,i)=>({path,scope:'pandorasaga.com/',
   url:'http://pandorasaga.com/synthetic-history-'+i+'.html',title:'Синтетическая страница '+i,status:'translated',
   visual:{placeholderImages:0,emptyCssReferences:0},outputSha256:createHash('sha256').update(html[i]).digest('hex')}))};
  const archive=zip([['review-manifest.json',JSON.stringify(manifest)],...paths.map((path,i)=>[path,html[i]])]);
  await page.goto(base+'/library.html');
  await page.goto(base+'/private-review.html#page='+ids[0]);
  await page.locator('.reader-manual summary').click();
  await page.locator('#private-review-file').setInputFiles({name:'synthetic-history.zip',mimeType:'application/zip',buffer:archive});
  const frame=page.frameLocator('#private-review-frame');
  const click=selector=>page.evaluate(selector=>document.getElementById('private-review-frame').contentDocument.querySelector(selector).click(),selector);
  const scroll=()=>frame.locator('body').evaluate(e=>e.ownerDocument.scrollingElement.scrollTop);
  const scrollTo=y=>frame.locator('body').evaluate((e,y)=>{e.ownerDocument.scrollingElement.scrollTop=y;},y);
  const atScroll=y=>page.waitForFunction(y=>document.getElementById('private-review-frame')?.contentDocument?.scrollingElement?.scrollTop===y,y);
  const historyLength=()=>page.evaluate(()=>window.history.length);
  const snapshot=()=>page.evaluate(()=>({url:location.href,length:window.history.length,state:window.history.state,
   selected:document.getElementById('private-review-page')?.value,
   heading:document.getElementById('private-review-frame')?.contentDocument?.querySelector('h1')?.id}));
  const opened=async i=>{
   try{await page.waitForFunction(({path,id})=>document.getElementById('private-review-page')?.value===path&&
    !!document.getElementById('private-review-frame')?.contentDocument?.getElementById('history-page-'+id),{path:paths[i],id:i},{timeout:5000});}
   catch(error){assert.fail('Browser history must restore the selected page and visible archive document together: '+JSON.stringify(await snapshot()));}
   assert.equal(new URL(page.url()).hash,'#page='+ids[i]);
  };
  await opened(0);await page.locator('#reader-settings').evaluate(e=>e.open=false);
  const initialLength=await historyLength();
  assert(await page.locator('#private-review-back').isDisabled());assert(await page.locator('#private-review-forward').isDisabled());
  await scrollTo(310);
  await click('#to-second');await opened(1);
  const chapterPosition=await scroll();assert(chapterPosition>500,'a cross-page fragment opens at its actual heading');
  assert.equal(await historyLength(),initialLength+1,'one page visit creates one browser entry, without extra iframe entries');
  await page.evaluate(()=>window.history.back());
  await opened(0);
  await atScroll(310);
  await page.evaluate(()=>window.history.forward());await opened(1);
  await atScroll(chapterPosition);
  await page.locator('#private-review-back').click();await opened(0);await atScroll(310);
  await page.locator('#private-review-forward').click();await opened(1);await atScroll(chapterPosition);

  // Two visits to one page keep independent fragment and scroll state even
  // though their public opaque bookmark URLs are intentionally identical.
  await scrollTo(420);await click('#to-section');
  await page.waitForFunction(()=>document.getElementById('private-review-frame').contentDocument.scrollingElement.scrollTop>1000);
  const sectionPosition=await scroll();
  assert.equal(await historyLength(),initialLength+2);
  await page.evaluate(()=>window.history.back());await atScroll(420);await opened(1);
  await page.locator('#private-review-forward').click();await atScroll(sectionPosition);await opened(1);
  await scrollTo(888);await click('#to-third');await opened(2);
  assert.equal(await historyLength(),initialLength+3);
  await page.locator('#private-review-back').click();await opened(1);await atScroll(888);
  await page.evaluate(()=>window.history.back());await atScroll(420);
  await page.evaluate(()=>window.history.forward());await atScroll(888);
  await page.locator('#private-review-forward').click();await opened(2);

  // A new route after Back replaces the abandoned forward branch in both UI
  // controls and the browser. Traversal must never push a duplicate route.
  await page.locator('#private-review-back').click();await opened(1);await atScroll(888);
  await page.evaluate(()=>window.history.back());await atScroll(420);
  await click('#to-third');await opened(2);
  assert(await page.locator('#private-review-forward').isDisabled());
  assert.equal(await historyLength(),initialLength+2);
  await page.evaluate(()=>window.history.back());await opened(1);await atScroll(420);
  await page.evaluate(()=>window.history.forward());await opened(2);

  // A hash bookmark creates its own native entry. Handling both popstate and
  // hashchange must adopt that entry once, including after a saved ZIP reload.
  await page.evaluate(id=>{location.hash='#page='+id;},ids[0]);await opened(0);
  assert.equal(await historyLength(),initialLength+3);
  await page.locator('#private-review-back').click();await opened(2);
  await page.locator('#private-review-forward').click();await opened(0);
  const serializedState=JSON.stringify(await page.evaluate(()=>window.history.state));
  for(const privateValue of ['raw_import','pandorasaga.com','chapter','section','position','Синтетическая'])
   assert(!serializedState.includes(privateValue),'browser history must not persist source paths, text, fragments or scroll: '+privateValue);
  assert.equal(await page.locator('#private-review-bookmark').getAttribute('href'),'#page='+ids[0]);
  await page.locator('#reader-settings').evaluate(e=>e.open=true);
  await page.locator('#private-review-save').click();
  await page.waitForFunction(()=>!document.getElementById('private-review-forget').disabled);
  await page.reload();await opened(0);
  await page.locator('#private-review-back').click();await opened(2);
  await page.locator('#private-review-forward').click();await opened(0);
  await page.evaluate(()=>window.history.go(-3));await opened(0);
  await page.waitForFunction(()=>document.getElementById('private-review-back').disabled);
  await page.evaluate(()=>window.history.back());await page.waitForURL(base+'/library.html');
  assert.equal(external,0);assert.deepEqual(errors,[]);
 }finally{await context.close();}
};
