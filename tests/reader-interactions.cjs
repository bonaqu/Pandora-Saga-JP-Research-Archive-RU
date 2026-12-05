'use strict';
const assert=require('node:assert/strict');
const {createHash}=require('node:crypto');
const {zip}=require('./private-review.test.cjs');

// Reproduce verified historical structures with synthetic text only. No private
// archive HTML, captures, image bytes, keys or source URLs enter this fixture.
module.exports=async function readerInteractions(browser,base){
 const context=await browser.newContext({viewport:{width:1366,height:768},serviceWorkers:'block'});
 const errors=[];let external=0;
 try{
  await context.route('**/*',route=>{if(new URL(route.request().url()).origin!==base){external++;return route.abort();}return route.continue();});
  const page=await context.newPage();page.on('pageerror',error=>errors.push(String(error)));
  const raster='data:image/gif;base64,R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7';
  const ids=['a','b','c','d','e'].map(x=>x.repeat(24));
  const paths=ids.map(id=>'raw_import/synthetic--12345678/clean/pages/'+id+'.html');
  const banner='<div id="fc2_bottom_bnr" style="position:fixed;z-index:10000;bottom:0;left:0;width:100%;height:118px;background:rgba(0,0,0,.7)"><p>Синтетический баннер</p><span id="fc2_bottom_bnr_close" style="position:absolute;right:0;top:0;padding:8px;cursor:pointer" onclick="window.open(\'https://untrusted.invalid/\')">×</span></div>';
  const html=ids.map((id,i)=>'<!doctype html><html><head>'+(i===4?'<link rel="stylesheet"><style>#wide-layout{width:auto!important}#bodySlot{display:block!important}.main_right{width:auto!important}</style>':'')+'<style>#data-raster{background-image:url('+raster+');width:10px;height:10px}</style></head><body><div id="fixture-'+id+'"></div><div id="wide-layout" style="width:1920px"><div id="headerflash" style="height:410px">Исторический верх страницы</div><div id="bodySlot" style="display:flex"><div id="content" style="width:220px">Сайдбар</div><div class="main_right" style="width:1200px;min-height:1800px"><div class="page_pankuzu">Раздел › Главная</div><h1>Содержимое страницы</h1><p>visible-needle</p><div style="display:none">visible-needle</div><p style="visibility:hidden">visible-needle</p><div style="opacity:0"><p>visible-needle</p></div><details id="closed-section"><summary>Дополнение</summary><p>visible-needle</p></details><div id="data-raster"></div><a id="repeated-logo" href="https://untrusted.invalid/unarchived"><img data-archive-missing="true" alt="Один логотип"><img data-archive-missing="true" alt="Один логотип"><img data-archive-missing="true" alt="Один логотип"></a><button id="captured-button" onclick="alert(1)">Старый скрипт</button><a id="local-next" href="'+ids[1]+'.html">Следующая страница</a></div>'+(i===3?'<div class="main_right">Неоднозначный второй блок</div>':'')+'</div></div>'+([0,1,4].includes(i)?banner:'')+'</body></html>');
  const scopes=['example.blog1.fc2.com/','example.blog1.fc2.com/','pandorasaga.com/','pandorasaga.com/','other.example/'];
  const manifest={version:1,status:'private-review-only',pages:paths.map((path,i)=>({path,scope:scopes[i],url:'https://'+scopes[i]+'page-'+i+'.html',title:'Синтетическая страница '+i,status:'translated',visual:{placeholderImages:0,emptyCssReferences:i===3?2:0},outputSha256:createHash('sha256').update(html[i]).digest('hex')}))};
  const buffer=zip([['review-manifest.json',JSON.stringify(manifest)],...paths.map((path,i)=>[path,html[i]])]);
  await page.goto(base+'/private-review.html#page='+ids[0]);
  await page.locator('.reader-manual summary').click();
  const upload=()=>page.locator('#private-review-file').setInputFiles({name:'synthetic-interactions.zip',mimeType:'application/zip',buffer});
  await upload();const frame=page.frameLocator('#private-review-frame');
  await frame.locator('#fixture-'+ids[0]).waitFor({state:'attached'});await page.locator('#reader-settings').evaluate(e=>e.open=false);
  const open=async index=>{await page.evaluate(id=>{location.hash='#page='+id;},ids[index]);await frame.locator('#fixture-'+ids[index]).waitFor({state:'attached'});};
  const fits=()=>page.waitForFunction(()=>{const d=document.getElementById('private-review-frame').contentDocument,w=d.defaultView.innerWidth;return d.scrollingElement.scrollWidth<=w+2&&Math.abs(Number(d.documentElement.style.zoom)-Math.min(1,w/1928))<.002;});
  const scale=()=>frame.locator('html').evaluate(e=>Number(e.style.zoom));

  assert.equal(await frame.locator('#repeated-logo .archive-fallback-link').textContent(),'Один логотип','responsive logo alternatives must not repeat the same fallback label');
  assert(await page.locator('#reader-fit-width').isVisible());
  assert.equal(await page.locator('#reader-skip-content').isVisible(),false,'FC2 content must not use an inferred official target');
  await page.locator('#reader-fit-width').click();await fits();
  const initialScale=await scale();assert(initialScale>0&&initialScale<0.75);
  assert.equal(await frame.locator('#wide-layout').evaluate(e=>getComputedStyle(e).width),'1920px','fit preserves the authored layout width');
  const initialScroll=await frame.locator('html').evaluate(e=>{e.ownerDocument.scrollingElement.scrollTop=500;return e.ownerDocument.scrollingElement.scrollTop;});
  const relativeScroll=async()=>{const currentScale=await scale(),currentScroll=await frame.locator('html').evaluate(e=>e.ownerDocument.scrollingElement.scrollTop);assert(Math.abs(currentScroll-initialScroll*currentScale/initialScale)<=2,'fit must preserve the relative reading position');};
  await page.locator('#reader-sidebar-toggle').click();await fits();assert((await scale())<initialScale,'fit must follow the narrower sidebar layout');await relativeScroll();
  await page.locator('#private-review-focus').click();await fits();assert((await scale())>=initialScale,'fit must follow focus mode width');await relativeScroll();
  await page.locator('#private-review-focus').click();await fits();
  await page.locator('#reader-sidebar-toggle').click();await fits();
  const readingPosition=await frame.locator('html').evaluate(e=>{e.ownerDocument.scrollingElement.scrollTop=350;return e.ownerDocument.scrollingElement.scrollTop;});
  await open(1);await fits();await page.locator('#private-review-back').click();await frame.locator('#fixture-'+ids[0]).waitFor({state:'attached'});await fits();
  assert(Math.abs(await frame.locator('html').evaluate(e=>e.ownerDocument.scrollingElement.scrollTop)-readingPosition)<=2,'history must restore scroll while fit mode stays selected');
  await page.setViewportSize({width:390,height:844});await fits();assert((await scale())<0.25,'fit supports genuinely wide pages on mobile');
  await page.setViewportSize({width:1366,height:768});await fits();
  await page.locator('#reader-display-menu summary').click();await page.locator('#reader-zoom').selectOption('100');
  assert.equal(await scale(),1);await page.locator('#reader-display-menu summary').click();

  assert.equal(await frame.locator('#fc2_bottom_bnr_close').getAttribute('role'),'button');
  assert.equal(await frame.locator('#fc2_bottom_bnr_close').getAttribute('aria-label'),'Закрыть нижний баннер');
  assert.equal(await frame.locator('#fc2_bottom_bnr_close').getAttribute('onclick'),null);
  assert(await frame.locator('#captured-button').isDisabled());
  await frame.locator('#fc2_bottom_bnr_close').focus();await page.keyboard.press('Space');
  assert.equal(await frame.locator('#fc2_bottom_bnr').isVisible(),false,'keyboard close releases the occluded reading area');
  await open(1);assert.equal(await frame.locator('#fc2_bottom_bnr').isVisible(),false,'dismissal survives same-site navigation');
  await open(4);assert(await frame.locator('#fc2_bottom_bnr').isVisible());
  assert.equal(await frame.locator('#fc2_bottom_bnr_close').getAttribute('role'),null,'unrelated pages do not gain actions from matching IDs');
  assert.equal(await page.locator('#reader-fit-width').isVisible(),false);
  assert.equal(await frame.locator('html').getAttribute('data-reader-missing-styles'),'1');
  assert.equal(await frame.locator('html').getAttribute('data-reader-readable'),null,'missing CSS cannot silently replace the captured design');
  assert(await page.locator('#reader-layout-repair').isVisible(),'a removed missing stylesheet still offers the readable mode');
  await page.locator('#reader-layout-repair').click();assert.equal(await frame.locator('html').getAttribute('data-reader-readable'),'true');
  await page.locator('#reader-display-menu summary').click();await page.locator('#reader-reading-style').uncheck();await page.locator('#reader-display-menu summary').click();

  await open(2);assert(await page.locator('#reader-skip-content').isVisible());
  await page.locator('#reader-skip-content').click();
  assert(await frame.locator('.main_right').evaluate(e=>Math.abs(e.getBoundingClientRect().top)<=1));
  assert.equal(await frame.locator('#headerflash').evaluate(e=>getComputedStyle(e).height),'410px','skip must not remove or shrink the captured header');
  await page.locator('#reader-find-toggle').click();await page.locator('#reader-find-input').fill('visible-needle');
  assert.equal(await page.locator('#reader-find-count').textContent(),'1 / 1','hidden scripts data and closed details cannot produce invisible matches');
  await frame.locator('#closed-section summary').click();await page.locator('#reader-find-input').fill('visible-needle');
  assert.equal(await page.locator('#reader-find-count').textContent(),'1 / 2');
  await page.locator('#reader-find-close').click();
  assert.equal(await frame.locator('#data-raster').evaluate(async e=>{const ref=getComputedStyle(e).backgroundImage.slice(5,-2),image=new Image();image.src=ref;await image.decode();return image.naturalWidth;}),1,'the preserved CSS raster must decode in the sandbox');
  await open(3);assert.equal(await page.locator('#reader-skip-content').isVisible(),false,'ambiguous main columns cannot be guessed');
  await page.locator('#reader-fit-width').click();await fits();
  assert(await page.locator('#reader-layout-repair').isVisible(),'registered empty CSS references offer help even after width is fitted');
  assert.equal(await frame.locator('html').getAttribute('data-reader-readable'),null);
  await page.locator('#private-review-close').click();await upload();
  await open(0);assert(await frame.locator('#fc2_bottom_bnr').isVisible(),'closing the archive clears session dismissals');
  await page.locator('#reader-settings').evaluate(e=>e.open=false);
  await frame.locator('#fc2_bottom_bnr_close').click();assert.equal(await frame.locator('#fc2_bottom_bnr').isVisible(),false,'pointer close works too');
  assert.equal(external,0);assert.deepEqual(errors,[]);
 }finally{await context.close();}
};
