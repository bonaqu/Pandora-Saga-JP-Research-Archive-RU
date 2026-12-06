'use strict';
const assert=require('node:assert/strict');
const {createHash}=require('node:crypto');
const {zip}=require('./private-review.test.cjs');

module.exports=async function readerOfficialWideTable(browser,base){
 const context=await browser.newContext({viewport:{width:1366,height:768},serviceWorkers:'block'});
 const errors=[];let external=0;
 try{
  await context.route('**/*',route=>{if(new URL(route.request().url()).origin!==base){external++;return route.abort();}return route.continue();});
  const page=await context.newPage();page.on('pageerror',error=>errors.push(String(error)));
  const prefix='raw_import/official-table-fixture--12345678/clean/pages/';
  const cases=[{}, {https:true}, {scope:'other.example/'}, {id:'3615'}, {capture:'20130523134658'},
   {status:'no-compatible-edition'}, {differentShape:true}, {fitting:true}, {positioned:true}, {nested:true}];
  const paths=cases.map((_,i)=>prefix+(i+1).toString(16).repeat(24)+'.html');
  const html=cases.map((c,i)=>{
   const cell=(value,attrs='')=>'<td'+attrs+'>'+value+'</td>';
   const table='<table id="statistics" bgcolor="white"><tr>'+cell('Уровень',' rowspan="3"')+[1,2,3].map(n=>cell('Группа '+n,' colspan="'+(c.differentShape?'4':'5')+'"')).join('')+'</tr><tr>'+
    [1,2,3].map(()=>cell('Эффект',' colspan="2"')+cell('А',' rowspan="2"')+cell('Б',' rowspan="2"')+cell('В',' rowspan="2"')).join('')+'</tr><tr>'+
    Array.from({length:6},(_,n)=>cell('Н'+n)).join('')+'</tr>'+Array.from({length:10},(_,r)=>'<tr>'+Array.from({length:16},(_,n)=>cell(String(r*16+n))).join('')+'</tr>').join('')+'</table>';
   return '<!doctype html><html><head><title>Таблица '+i+'</title><style>body{margin:0;font:14px Arial}.topics_main{width:650px;margin-left:240px}#statistics{border-collapse:collapse;'+(c.positioned?'position:absolute;':'')+'}#statistics td{min-width:'+(c.fitting?'10':'80')+'px;border:1px solid #333}</style></head><body>'+
    '<h1 id="case-'+i+'">Проверка '+i+'</h1><a id="before-table" href="#case-'+i+'">Перед таблицей</a><div class="topics_main">'+(c.nested?'<table><tr><td>'+table+'</td></tr></table>':table)+'</div><p id="after-table">После таблицы</p></body></html>';
  });
  const manifest={version:1,status:'private-review-only',pages:paths.map((path,i)=>({path,scope:cases[i].scope||'pandorasaga.com/',
   url:(cases[i].https?'https':'http')+'://pandorasaga.com/top/information_detail.action?id='+(cases[i].id||'3614'),
   capture:cases[i].capture||(cases[i].https?'20101127114213':'20130523134657'),title:'Таблица '+i,status:cases[i].status||'translated',
   visual:{placeholderImages:0,emptyCssReferences:0},outputSha256:createHash('sha256').update(html[i]).digest('hex')}))};
  const bytes=zip([['review-manifest.json',JSON.stringify(manifest)],...paths.map((path,i)=>[path,html[i]])]);
  await page.goto(base+'/private-review.html#page='+ '1'.repeat(24));await page.locator('.reader-manual summary').click();
  await page.locator('#private-review-file').setInputFiles({name:'synthetic-wide-table.zip',mimeType:'application/zip',buffer:bytes});
  const frame=page.frameLocator('#private-review-frame');await frame.locator('#case-0').waitFor({state:'attached'});await page.locator('#reader-settings').evaluate(e=>e.open=false);
  const measure=()=>frame.locator('#statistics').evaluate(table=>{const doc=table.ownerDocument,wrap=table.parentElement;return {
   html:table.outerHTML,text:table.textContent,width:table.getBoundingClientRect().width,font:getComputedStyle(table.querySelector('td')).fontSize,
   wrapper:wrap.hasAttribute('data-reader-table-scroll'),wrapperWidth:wrap.clientWidth,scrollWidth:wrap.scrollWidth,
   pageWidth:doc.scrollingElement.scrollWidth,viewport:doc.defaultView.innerWidth,rows:table.rows.length,cells:table.rows[3].cells.length};});
  const fitted=await measure();assert(fitted.wrapper,'the wide retained statistics grid gets a local scroll region');
  assert.equal(fitted.rows,13);assert.equal(fitted.cells,16);assert.equal(fitted.wrapperWidth,650);assert(fitted.scrollWidth>650);assert(fitted.pageWidth<=fitted.viewport+1);
  const scroll=frame.locator('[data-reader-table-scroll]');assert.equal(await scroll.getAttribute('role'),'region');assert.equal(await scroll.getAttribute('tabindex'),'0');assert(await scroll.getAttribute('aria-label'));
  await frame.locator('#before-table').focus();await page.keyboard.press('Tab');assert(await scroll.evaluate(e=>e.ownerDocument.activeElement===e));
  await page.keyboard.press('ArrowRight');await page.waitForFunction(()=>document.getElementById('private-review-frame').contentDocument.querySelector('[data-reader-table-scroll]').scrollLeft>0,null,{timeout:1500});
  await page.waitForTimeout(250); // Let the browser finish its native smooth key scroll before measuring a resize.
  const regionHandle=await scroll.elementHandle();
  const preservedPosition=await scroll.evaluate(e=>{e.scrollLeft=200;e.ownerDocument.defaultView.dispatchEvent(new Event('resize'));return e.scrollLeft;});
  await page.waitForTimeout(180);
  assert(await scroll.evaluate((e,previous)=>e===previous,regionHandle),'responsive reapplication keeps the existing region');await regionHandle.dispose();
  assert(await scroll.evaluate(e=>e.ownerDocument.activeElement===e),'responsive reapplication preserves keyboard focus on the scroll region');
  assert.equal(await scroll.evaluate(e=>e.scrollLeft),preservedPosition,'responsive reapplication preserves horizontal position');
  await scroll.evaluate(e=>e.scrollLeft=e.scrollWidth);assert(await scroll.evaluate(e=>{const cell=e.querySelector('tr:last-child td:last-child');return cell.getBoundingClientRect().right<=e.getBoundingClientRect().right+1;}),'the last column remains reachable');
  await page.locator('#reader-display-menu').evaluate(e=>e.open=true);await page.locator('#reader-adaptive-style').uncheck();
  const original=await measure();assert(!original.wrapper);assert.equal(original.html,fitted.html);assert.equal(original.text,fitted.text);assert.equal(original.font,fitted.font);assert.equal(original.width,fitted.width);assert(original.pageWidth>original.viewport);
  await page.locator('#reader-adaptive-style').check();assert((await measure()).wrapper);
  await page.locator('#reader-reading-style').check();assert(!(await measure()).wrapper);await page.locator('#reader-reading-style').uncheck();assert((await measure()).wrapper);
  await page.locator('#reader-display-menu').evaluate(e=>e.open=false);
  for(let i=1;i<cases.length;i++){
   await page.evaluate(id=>location.hash='#page='+id,(i+1).toString(16).repeat(24));await frame.locator('#case-'+i).waitFor({state:'attached'});
   assert.equal((await measure()).wrapper,i===1,'source identity, table structure and actual width are required: '+i);
  }
  assert.equal(external,0);assert.deepEqual(errors,[]);
 }finally{await context.close();}
};
