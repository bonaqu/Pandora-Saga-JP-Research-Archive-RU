'use strict';
const assert=require('node:assert/strict');
const {createHash}=require('node:crypto');
const {zip}=require('./private-review.test.cjs');

module.exports=async function readerOfficialBodyTypo(browser,base){
 const context=await browser.newContext({viewport:{width:1366,height:768},serviceWorkers:'block'});
 const errors=[];let external=0;
 try{
  await context.route('**/*',route=>{if(new URL(route.request().url()).origin!==base){external++;return route.abort();}return route.continue();});
  const page=await context.newPage();page.on('pageerror',error=>errors.push(String(error)));
  const prefix='raw_import/official-body-fixture--12345678/clean/',art=prefix+'assets/'+ 'a'.repeat(24)+'.gif';
  const cases=[{}, {scope:'other.example/'}, {url:'https://pandorasaga.com/sp/efect/ice.html'}, {capture:'20101127180443'},
   {attrs:' title="unexpected wrapper"'}, {nested:true}, {twice:true}, {tag:'bodyy'}, {destination:true}];
  const paths=cases.map((_,i)=>prefix+'pages/'+(i+1).toString(16).repeat(24)+'.html');
  const html=cases.map((c,i)=>{
   const content='<p id="retained-text" onclick="window.__legacyRan=1">Синтетический холодок. Сохранённый текст.</p>'+
    '<img id="retained-art" width="64" height="48" src="../assets/'+ 'a'.repeat(24)+'.gif" onerror="window.__legacyRan=1">'+
    '<a id="retained-next" href="'+paths[8].split('/').pop()+'">Сохранённая ссылка</a>'+
    '<script>window.__legacyRan=1</script><iframe src="https://untrusted.invalid/frame"></iframe>'+
    '<unknown-child><p id="unsupported-text">Не допускать неизвестные дочерние элементы</p></unknown-child>'+
    '<a id="external-child" href="https://untrusted.invalid/">Внешний переход</a>';
   const tag=c.tag||'boby',wrapper='<'+tag+(c.attrs||'')+'>'+content+'</'+tag+'>';
   return '<!doctype html><html><head><title>Проверка опечатки '+i+'</title><style>body{font:14px Arial}</style></head>'+
    '<h1 id="case-'+i+'">Проверка '+i+'</h1>'+(c.destination?'<p id="destination">Обычная сохранённая страница</p>':c.nested?'<div>'+wrapper+'</div>':wrapper+(c.twice?wrapper:''))+'</html>';
  });
  const manifest={version:1,status:'private-review-only',pages:paths.map((path,i)=>({path,scope:cases[i].scope||'pandorasaga.com/',
   url:cases[i].url||(cases[i].destination?'http://pandorasaga.com/top/information_detail.action?id=539':'http://pandorasaga.com/sp/efect/ice.html'),
   capture:cases[i].capture||'20101127180442',title:'Проверка опечатки '+i,status:'translated',visual:{placeholderImages:0,emptyCssReferences:0},
   outputSha256:createHash('sha256').update(html[i]).digest('hex')}))};
  const bytes=zip([['review-manifest.json',JSON.stringify(manifest)],...paths.map((path,i)=>[path,html[i]]),
   [art,Buffer.from('R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7','base64')]]);
  await page.goto(base+'/private-review.html#page='+ '1'.repeat(24));await page.locator('.reader-manual summary').click();
  await page.locator('#private-review-file').setInputFiles({name:'synthetic-body-typo.zip',mimeType:'application/zip',buffer:bytes});
  const frame=page.frameLocator('#private-review-frame');await frame.locator('#case-0').waitFor({state:'attached'});
  await page.locator('#reader-settings').evaluate(e=>e.open=false);
  assert.equal(await frame.locator('#retained-text').count(),1,'the known inert typo must not erase the retained content');
  assert.equal(await frame.locator('#retained-text').textContent(),'Синтетический холодок. Сохранённый текст.');
  await frame.locator('#retained-art').evaluate(i=>i.decode());
  assert.equal(await frame.locator('#retained-art').evaluate(i=>i.naturalWidth),1);
  assert.equal(await frame.locator('boby,script,iframe,unknown-child,#unsupported-text').count(),0,'unwrapping must keep the ordinary sanitizer active');
  assert.equal(await frame.locator('[onclick],[onerror]').count(),0);
  assert.equal(await frame.locator('#external-child').getAttribute('href'),null);
  assert.equal(await frame.locator('#external-child').getAttribute('data-reader-unavailable'),'true');
  assert.equal(await frame.locator('body').evaluate(body=>body.ownerDocument.defaultView.__legacyRan),undefined);
  await frame.locator('#retained-next').click();await frame.locator('#destination').waitFor();
  await page.locator('#private-review-back').click();await frame.locator('#retained-text').waitFor();
  await page.locator('#private-review-forward').click();await frame.locator('#destination').waitFor();
  await page.locator('#private-review-back').click();await frame.locator('#retained-text').waitFor();
  await page.locator('#reader-sidebar-toggle').click();await page.locator('#reader-filters').evaluate(e=>e.open=true);
  await page.locator('#private-review-body-search').check();await page.locator('#private-review-search').fill('Синтетический холодок');
  await page.waitForFunction(()=>document.getElementById('private-review-page').options.length===1);
  assert.equal(await page.locator('#private-review-page').inputValue(),paths[0],'body search must index the same repaired content');
  await page.locator('#private-review-search').fill('');await page.locator('#private-review-body-search').uncheck();
  for(let i=1;i<8;i++){
   await page.evaluate(id=>location.hash='#page='+id,(i+1).toString(16).repeat(24));await frame.locator('#case-'+i).waitFor({state:'attached'});
   assert.equal(await frame.locator('#retained-text,#retained-art,#retained-next').count(),0,'a different identity or wrapper shape must not use the exception: '+i);
  }
  assert.equal(external,0);assert.deepEqual(errors,[]);
 }finally{await context.close();}
};
