'use strict';
const assert=require('node:assert/strict');
const {createHash}=require('node:crypto');
const {zip}=require('./private-review.test.cjs');

module.exports=async function readerOfficialFrontTypo(browser,base){
 const context=await browser.newContext({viewport:{width:1366,height:768},serviceWorkers:'block'});
 const errors=[];let external=0;
 try{
  await context.route('**/*',route=>{if(new URL(route.request().url()).origin!==base){external++;return route.abort();}return route.continue();});
  const page=await context.newPage();page.on('pageerror',error=>errors.push(String(error)));
  const prefix='raw_import/official-front-fixture--12345678/clean/pages/';
  const cases=[{}, {id:'6283',capture:'20130523122811',size:'3'}, {id:'6362',capture:'20130523130347',size:'3'},
   {protocol:'https:'}, {capture:'20130523133549'}, {scope:'other.example/'}, {size:'3'}, {color:'#00FF00'},
   {extra:' onclick="window.__legacyRan=1"'}, {element:true}, {nested:true}, {twice:true}];
  const paths=cases.map((_,i)=>prefix+(i+1).toString(16).repeat(24)+'.html');
  const html=cases.map((c,i)=>{
   const front='<front color="'+(c.color||'#FF6600')+'" size="'+(c.size||'4')+'"'+(c.extra||'')+'>'+
    (c.element?'<span>Синтетическое название</span>':'Синтетическое название')+'</front>';
   return '<!doctype html><html><head><title>Проверка имени '+i+'</title><style>.topics_main{color:#123456;font:14px Arial}</style></head><body>'+
    '<h1 id="case-'+i+'">Проверка '+i+'</h1><div class="topics_main">'+(c.nested?'<div>':'')+'<b>До '+front+(c.twice?front:'')+' после</b>'+(c.nested?'</div>':'')+'</div></body></html>';
  });
  const manifest={version:1,status:'private-review-only',pages:paths.map((path,i)=>({path,scope:cases[i].scope||'pandorasaga.com/',
   url:(cases[i].protocol||'http:')+'//pandorasaga.com/top/information_detail.action?id='+(cases[i].id||'6216'),
   capture:cases[i].capture||'20130523133548',title:'Проверка имени '+i,status:'translated',visual:{placeholderImages:0,emptyCssReferences:0},
   outputSha256:createHash('sha256').update(html[i]).digest('hex')}))};
  const bytes=zip([['review-manifest.json',JSON.stringify(manifest)],...paths.map((path,i)=>[path,html[i]])]);
  await page.goto(base+'/private-review.html#page='+ '1'.repeat(24));await page.locator('.reader-manual summary').click();
  await page.locator('#private-review-file').setInputFiles({name:'synthetic-front-typo.zip',mimeType:'application/zip',buffer:bytes});
  const frame=page.frameLocator('#private-review-frame');await frame.locator('#case-0').waitFor({state:'attached'});
  await page.locator('#reader-settings').evaluate(e=>e.open=false);
  for(let i=0;i<cases.length;i++){
   if(i){await page.evaluate(id=>location.hash='#page='+id,(i+1).toString(16).repeat(24));await frame.locator('#case-'+i).waitFor({state:'attached'});}
   const text=await frame.locator('.topics_main').textContent();
   assert.equal(text,i<3?'До Синтетическое название после':'До  после','only the three pinned source shapes retain the typo-wrapped name: '+i);
   assert.equal(await frame.locator('front,[onclick]').count(),0);
   if(i<3){assert.equal(await frame.locator('.topics_main > b').evaluate(e=>getComputedStyle(e).color),'rgb(18, 52, 86)','the unknown tag did not originally apply font attributes');}
  }
  await page.locator('#reader-sidebar-toggle').click();await page.locator('#reader-filters').evaluate(e=>e.open=true);
  await page.locator('#private-review-body-search').check();await page.locator('#private-review-search').fill('Синтетическое название');
  await page.waitForFunction(()=>document.getElementById('private-review-page').options.length===3);
  assert.deepEqual(await page.locator('#private-review-page option').evaluateAll(options=>options.map(o=>o.value).sort()),paths.slice(0,3).sort());
  assert.equal(external,0);assert.deepEqual(errors,[]);
 }finally{await context.close();}
};
