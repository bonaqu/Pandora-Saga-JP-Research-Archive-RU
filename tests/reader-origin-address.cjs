'use strict';
const assert=require('node:assert/strict');
const {createHash}=require('node:crypto');
const {zip}=require('./private-review.test.cjs');

// Only synthetic source metadata and HTML. Exact source URLs stay inside the
// uploaded archive; the generated public reader has no new source URL list.
module.exports=async function readerOriginAddress(browser,base){
 const context=await browser.newContext({viewport:{width:1366,height:768},serviceWorkers:'block'});
 const errors=[];let external=0;
 try{
  await context.route('**/*',route=>{if(new URL(route.request().url()).origin!==base){external++;return route.abort();}return route.continue();});
  const page=await context.newPage();page.on('pageerror',error=>errors.push(String(error)));
  const ids=['1','2','3','4','5','6','7'].map(x=>x.repeat(24));
  const paths=ids.map(id=>'raw_import/synthetic-origin--12345678/clean/pages/'+id+'.html');
  const scopes=['pandorasaga.com/','pandorasaga.com/','blog.example/author/'+('long-section-'.repeat(18))+'/',
   'unsafe.example/<svg/onload=parent.originInjected=1>/','legacy.example/','unsafe-url.example/','credentials.example/'];
  const urls=['http://pandorasaga.com/synthetic-guide.html?mode=1&target=%23a',
   'https://pandorasaga.com/synthetic-next.html?word=%E6%97%A5#section',
   'https://'+scopes[2]+'entry.html?label='+('long-value-'.repeat(24)),
   'https://unsafe.example/<svg/onload=parent.originInjected=1>?encoded=%E6%97%A5#part',
   undefined,'javascript:parent.originInjected=1','https://synthetic-user:synthetic-secret@credentials.example/entry'];
  const html=ids.map((id,i)=>'<!doctype html><html><body style="min-height:1800px"><h1 id="fixture-'+id+'">Синтетическая страница '+i+'</h1><a id="local-next" href="'+ids[1]+'.html">Следующая страница</a></body></html>');
  const manifest={version:1,status:'private-review-only',pages:paths.map((path,i)=>({path,scope:scopes[i],url:urls[i],
   title:'Синтетическая страница '+i,status:'translated',visual:{placeholderImages:0,emptyCssReferences:0},
   outputSha256:createHash('sha256').update(html[i]).digest('hex')}))};
  const archive=m=>zip([['review-manifest.json',JSON.stringify(m)],...paths.map((path,i)=>[path,html[i]])]);
  await page.goto(base+'/private-review.html#page='+ids[0]);
  const origin=page.locator('#reader-site-origin'),scope=page.locator('#reader-origin-address');
  const exact=page.locator('#reader-source-page-url'),sourcePage=page.locator('#reader-source-page');
  assert.equal(await origin.isVisible(),false);
  assert.equal(await scope.textContent(),'');assert.equal(await exact.textContent(),'');
  assert.equal((await page.content()).includes('synthetic-guide.html'),false,'exact source URLs must not be generated into the public shell');
  await page.locator('.reader-manual summary').click();
  const upload=m=>page.locator('#private-review-file').setInputFiles({name:'synthetic-origin.zip',mimeType:'application/zip',buffer:archive(m)});
  await upload(manifest);
  const frame=page.frameLocator('#private-review-frame');
  const opened=async i=>{await frame.locator('#fixture-'+ids[i]).waitFor({state:'attached'});assert.equal(await scope.textContent(),scopes[i].replace(/\/$/,''));};
  const open=async i=>{await page.evaluate(id=>{location.hash='#page='+id;},ids[i]);await opened(i);};
  await opened(0);await page.locator('#reader-settings').evaluate(e=>e.open=false);
  assert(await origin.isVisible());assert.equal(await exact.textContent(),urls[0]);
  assert.equal(await page.locator('#reader-metadata').getAttribute('open'),null,'the site address is visible without opening page details');
  assert.equal(await page.locator('#reader-site-origin a,#reader-source-page a').count(),0,'historical addresses are inert text');
  await page.locator('#reader-metadata summary').click();assert(await sourcePage.isVisible());
  await frame.locator('#local-next').click();await opened(1);assert.equal(await exact.textContent(),urls[1]);
  await page.locator('#private-review-back').click();await opened(0);assert.equal(await exact.textContent(),urls[0]);
  await page.locator('#reader-site-switch').selectOption(scopes[2]);await opened(2);assert.equal(await exact.textContent(),urls[2]);
  assert.equal(new URL(page.url()).hash,'#page='+ids[2]);
  assert.equal(await page.locator('#private-review-bookmark').getAttribute('href'),'#page='+ids[2]);

  await page.setViewportSize({width:360,height:780});
  assert(await origin.isVisible());assert(await sourcePage.isVisible());
  assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),'long source addresses must not widen the mobile shell');
  assert(await sourcePage.evaluate(e=>e.scrollWidth<=e.clientWidth+1),'long exact source URL wraps inside the page details');
  await page.locator('#private-review-focus').click();
  assert.equal(await page.locator('#reader-current-title').isVisible(),false);
  assert(await origin.isVisible(),'the source site stays visible in page-only mode');
  const top=(await origin.boundingBox()).y;
  await frame.locator('body').evaluate(e=>{e.ownerDocument.scrollingElement.scrollTop=500;});
  assert.equal((await origin.boundingBox()).y,top,'scrolling historical content must not hide its source label');
  assert((await origin.boundingBox()).y+(await origin.boundingBox()).height<=780);
  await page.locator('#private-review-focus').click();
  await page.setViewportSize({width:1366,height:768});

  await open(3);assert.equal(await exact.textContent(),urls[3]);
  assert.equal(await scope.locator('*').count(),0);assert.equal(await exact.locator('*').count(),0);
  assert.equal(await page.evaluate(()=>window.originInjected),undefined,'source metadata is inserted with textContent, never parsed as markup');
  assert.equal(await page.locator('#reader-site-origin a,#reader-source-page a').count(),0);
  const corrupted=JSON.parse(JSON.stringify(manifest));corrupted.pages[0].outputSha256='0'.repeat(64);
  await upload(corrupted);await page.waitForFunction(()=>document.getElementById('private-review-update-status').textContent.includes('SHA-256'));
  assert.equal(await scope.textContent(),scopes[3].replace(/\/$/,''));assert.equal(await exact.textContent(),urls[3],'an unverified replacement cannot replace the current source identity');
  for(const i of [4,5,6]){await open(i);assert.equal(await sourcePage.isVisible(),false);assert.equal(await exact.textContent(),'');assert(await origin.isVisible());}
  await open(2);
  await page.locator('#reader-sidebar-toggle').click();await page.locator('#private-review-search').fill('no-synthetic-page-matches-this');
  assert.equal(await origin.isVisible(),false);assert.equal(await scope.textContent(),'');assert.equal(await exact.textContent(),'','empty results must not retain the last page URL');
  await page.locator('#private-review-search').fill('');await opened(2);assert.equal(await exact.textContent(),urls[2]);
  await page.locator('#private-review-close').click();
  assert.equal(await scope.textContent(),'');assert.equal(await exact.textContent(),'');assert.equal(await origin.isVisible(),false);
  assert.equal(await page.evaluate(()=>localStorage.getItem('pandora-reader-preferences-v1')),null,'showing a source address does not persist it');
  assert.equal(external,0,'source labels never request historical URLs');assert.deepEqual(errors,[]);
 }finally{await context.close();}
};
