'use strict';
const assert=require('node:assert/strict');
const {createHash}=require('node:crypto');
const {zip}=require('./private-review.test.cjs');

// The historical pager uses 20px cells and image-only links. Long page titles
// must remain accessible without becoming a many-hundred-pixel visible label.
module.exports=async function readerPagination(browser,base){
 const context=await browser.newContext({viewport:{width:1366,height:768},serviceWorkers:'block'});
 const errors=[];let external=0;
 try{
  await context.route('**/*',route=>{if(new URL(route.request().url()).origin!==base){external++;return route.abort();}return route.continue();});
  const page=await context.newPage();page.on('pageerror',e=>errors.push(String(e)));
  const ids=['a','b','c','d','e','f'].map(s=>s.repeat(24));
  const prefix='raw_import/pandorasaga.com--fixture/clean/',paths=ids.map(id=>prefix+'pages/'+id+'.html');
  const image=prefix+'assets/'+ '1'.repeat(24)+'.gif',source='/community/screen_shot_list.action';
  const urls=['https://pandorasaga.com'+source+'?page=2&category=all&view=grid',
   'http://pandorasaga.com'+source+'?view=grid&category=all&page=3',
   'https://pandorasaga.com'+source+'?page=4&category=other&view=grid',
   'https://pandorasaga.com/community/fansite_list.action?page=3&category=all&view=grid',
   'https://fan.example'+source+'?page=2&category=all&view=grid',
   'https://fan.example'+source+'?page=3&category=all&view=grid'];
  const img=(alt='',missing=true)=>'<img '+(missing?'data-archive-missing="true" ':'')+'src="../assets/'+ '1'.repeat(24)+'.gif" alt="'+alt+'">';
  const a=(id,to,alt='',missing=true)=>'<a id="'+id+'"'+(to===null?'':' href="'+ids[to]+'.html"')+'>'+img(alt,missing)+'</a>';
  const table=(id,link,cls='pagenumber',width='20')=>'<table id="'+id+'" class="'+cls+'"><tr><td width="'+width+'">'+link+'</td></tr></table>';
  const css='<style>body{font:12px Arial,sans-serif}.pagenumber,.other-pager{width:20px;table-layout:fixed;border-collapse:collapse}.pagenumber td,.other-pager td{padding:0}#normal{width:220px}#unaltered-label{width:80px}</style>';
  const official=css+'<h1 id="fixture-'+ids[0]+'">Список</h1>'+
   table('valid',a('number-link',1))+table('next',a('next-link',1,'Далее'))+
   table('lost',a('unavailable-back',null,'Назад'))+
   table('query',a('different-query',2))+table('route',a('different-route',3))+
   table('outside',a('outside-pager',1),'other-pager')+
   table('other-width',a('wide-cell',1),'pagenumber','80')+
   table('ordinary', '<a id="text-link" href="'+ids[1]+'.html">Существующий текст</a>')+
   table('preserved',a('saved-image',1,'Далее',false))+
   '<a id="normal" href="'+ids[1]+'.html">'+img('Обычная ссылка')+'</a>';
  const html=[official,css+'<h1 id="fixture-'+ids[1]+'">Следующая страница</h1>'+a('return',0),
   '<h1 id="fixture-'+ids[2]+'">Другая категория</h1>','<h1 id="fixture-'+ids[3]+'">Другой список</h1>',
   css+'<h1 id="fixture-'+ids[4]+'">Фан-сайт</h1>'+table('fan-pager',a('fan-link',5)),
   '<h1 id="fixture-'+ids[5]+'">Следующая страница фан-сайта</h1>'].map(s=>'<!doctype html><html><body>'+s+'</body></html>');
  const long='Полное историческое название списка снимков экрана и подробности архивной страницы';
  const manifest={version:1,status:'private-review-only',pages:paths.map((path,i)=>({path,scope:i<4?'pandorasaga.com/':'fan.example/',url:urls[i],
   title:long+' · '+urls[i],status:'translated',visual:{placeholderImages:10,emptyCssReferences:0},
   outputSha256:createHash('sha256').update(html[i]).digest('hex')}))};
  const bytes=zip([['review-manifest.json',JSON.stringify(manifest)],...paths.map((path,i)=>[path,html[i]]),
   [image,Buffer.from('R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7','base64')]]);
  const originalHash=createHash('sha256').update(bytes).digest('hex');
  await page.goto(base+'/private-review.html#page='+ids[0]);
  await page.locator('.reader-manual summary').click();
  // The reader clears the input after accepting a file so the same archive can
  // be selected again. Retain the immutable File before its normal handler runs.
  await page.locator('#private-review-file').evaluate(input=>{
   input.addEventListener('change',()=>{window.paginationSourceFile=input.files[0];},{capture:true,once:true});
  });
  await page.locator('#private-review-file').setInputFiles({name:'synthetic-pagination.zip',mimeType:'application/zip',buffer:bytes});
  const frame=page.frameLocator('#private-review-frame');
  await frame.locator('#fixture-'+ids[0]).waitFor({state:'attached'});
  await page.locator('#reader-settings').evaluate(e=>e.open=false);
  const numeric=frame.locator('#number-link .archive-fallback-link');
  const rect=await numeric.boundingBox();
  assert(rect&&rect.height<=32,'a 20px official page-number cell must not expand beyond 100px from its full title; actual '+rect?.height);
  assert(rect.width<=20,'fallback padding and border must stay inside the 20px pager cell');
  assert.equal(await numeric.textContent(),'3');
  assert.equal(await frame.locator('#next-link .archive-fallback-link').textContent(),'→');
  assert.equal(await frame.locator('#unavailable-back .archive-fallback-link').textContent(),'←');
  assert.equal(await frame.locator('#unavailable-back').getAttribute('href'),null);
  assert.equal(await frame.locator('#unavailable-back').getAttribute('data-review-path'),null);
  assert((await frame.locator('#unavailable-back').getAttribute('aria-label')).includes('Назад'));
  assert((await frame.locator('#unavailable-back').getAttribute('title')).includes('Переход не сохранён'));
  for(const id of ['number-link','next-link']){
   assert((await frame.locator('#'+id).getAttribute('aria-label')).includes(manifest.pages[1].title));
   assert((await frame.locator('#'+id).getAttribute('title')).includes(manifest.pages[1].title));
   assert.equal(await frame.locator('#'+id).getAttribute('data-review-path'),paths[1]);
  }
  assert((await frame.locator('#next-link').getAttribute('aria-label')).includes('Далее'));
  for(const [id,index] of [['different-query',2],['different-route',3],['outside-pager',1],['wide-cell',1],['normal',1]]){
   assert.equal(await frame.locator('#'+id+' .archive-fallback-link').textContent(),manifest.pages[index].title.slice(0,240));
   assert.equal(await frame.locator('#'+id).getAttribute('data-reader-pagination'),null);
  }
  assert.equal(await frame.locator('#text-link').textContent(),'Существующий текст');
  assert.equal(await frame.locator('#text-link .archive-fallback-link,#saved-image .archive-fallback-link').count(),0);
  const capturedImage=await frame.locator('#number-link img').evaluate(e=>e.outerHTML);
  await page.locator('#reader-display-menu summary').click();
  await page.locator('#reader-adaptive-style').uncheck();
  assert.equal(await numeric.isVisible(),false);assert(await frame.locator('#number-link img').isVisible());
  await page.locator('#reader-adaptive-style').check();
  assert.equal(await numeric.textContent(),'3');assert(await numeric.isVisible());
  assert.equal(await frame.locator('#number-link img').evaluate(e=>e.outerHTML),capturedImage,'toggling only changes preview presentation, not the captured image markup');
  await page.locator('#reader-display-menu summary').click();
  assert.equal(await page.locator('#private-review-file').evaluate(e=>e.files.length),0,'the file input is cleared after the verified archive opens');
  const uploadedHash=await page.evaluate(async()=>Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',await window.paginationSourceFile.arrayBuffer())),b=>b.toString(16).padStart(2,'0')).join(''));
  assert.equal(uploadedHash,originalHash,'the source ZIP remains byte-for-byte unchanged');
  await frame.locator('#unavailable-back').click();
  assert((await page.locator('#reader-page-notice').textContent()).includes('не ведёт'));
  assert.equal(new URL(page.url()).hash,'#page='+ids[0]);
  await frame.locator('#number-link').focus();await page.keyboard.press('Enter');
  await frame.locator('#fixture-'+ids[1]).waitFor({state:'attached'});
  assert.equal(new URL(page.url()).hash,'#page='+ids[1],'Enter activates the surviving local target');
  await page.locator('#private-review-back').click();await frame.locator('#fixture-'+ids[0]).waitFor({state:'attached'});
  await frame.locator('#next-link').click();await frame.locator('#fixture-'+ids[1]).waitFor({state:'attached'});
  await page.evaluate(id=>{location.hash='#page='+id;},ids[4]);await frame.locator('#fixture-'+ids[4]).waitFor({state:'attached'});
  assert.equal(await frame.locator('#fan-link .archive-fallback-link').textContent(),manifest.pages[5].title.slice(0,240));
  assert.equal(await frame.locator('#fan-link').getAttribute('data-reader-pagination'),null);
  assert.equal(external,0);assert.deepEqual(errors,[]);
 }finally{await context.close();}
};
