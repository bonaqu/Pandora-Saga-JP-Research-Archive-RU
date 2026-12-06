'use strict';
const assert=require('node:assert/strict');
const {createHash}=require('node:crypto');
const {zip}=require('./private-review.test.cjs');

// Synthetic speech balloons reproduce the retained fixed-height layout. The
// final text line fits, but its six-pixel lower border lies below the clip box.
module.exports=async function readerOfficialBeginner(browser,base){
 const context=await browser.newContext({viewport:{width:1366,height:768},serviceWorkers:'block'});
 const errors=[];let external=0;
 try{
  await context.route('**/*',route=>{if(new URL(route.request().url()).origin!==base){external++;return route.abort();}return route.continue();});
  const page=await context.newPage();page.on('pageerror',error=>errors.push(String(error)));
  const cases=[{}, {https:true}, {scope:'other.example/'}, {path:'/beginner/unrelated.html'}, {status:'no-compatible-edition'},
   {fitting:true}, {differentShape:true}, {positioned:true}, {hidden:true}, {query:'?other=1'}, {wrongCredit:true}];
  const paths=cases.map((_,i)=>'raw_import/beginner-fixture--12345678/clean/pages/'+(i+1).toString(16).repeat(24)+'.html');
  const url=c=>(c.https?'https':'http')+'://pandorasaga.com'+(c.path||'/beginner/beg_guide01.html')+(c.query||'');
  const capture='20101127133950';
  const html=cases.map((c,i)=>'<!doctype html><html><head><title>Руководство '+i+'</title><style>'+ 
   'body{margin:0;color:#3d281b;background:#3e291c;font:12px/20px Arial}.beg_com_all{width:573px;height:112px;margin-top:10px}'+
   '.beg_com_left{width:447px;height:112px;float:left;overflow:hidden;'+(c.positioned?'position:absolute;':'')+'}'+
   '.beg_com_right{width:119px;height:112px;float:left}.clear{clear:both}.beg_com_top,.beg_com_bottom{height:6px;background:#0a5671}'+
   '.beg_com_middle{padding:5px 8px;line-height:20px;background:#4689aa;color:white}.beg_com_left table{border-collapse:collapse}.beg_com_left td{padding:0}'+
   '.floater{float:left;width:580px;height:220px}</style></head><body><h1 id="case-'+i+'">Руководство</h1>'+ 
   '<div class="beg_com_all"'+(c.hidden?' style="opacity:0"':'')+'><div class="beg_com_left"><table width="447" height="112"><tr><td valign="middle"><div>'+
   '<div class="beg_com_top"></div><div class="beg_com_middle">'+Array.from({length:c.fitting?3:5},(_,n)=>'Синтетический совет '+n).join('<br>')+'</div><div class="beg_com_bottom"></div>'+
   (c.differentShape?'<div></div>':'')+'</div></td></tr></table></div><div class="beg_com_right"></div><div class="clear"></div></div>'+ 
   '<p id="after-balloon">Следующий раздел</p><div class="floater"></div><footer data-archive-credit="true">Первоисточник: '+(c.wrongCredit?'https://other.invalid/':url(c))+' · архивная дата: '+capture+' · русская редакция.</footer></body></html>');
  const manifest={version:1,status:'private-review-only',pages:paths.map((path,i)=>({path,scope:cases[i].scope||'pandorasaga.com/',url:url(cases[i]),capture,title:'Руководство '+i,
   status:cases[i].status||'translated',visual:{placeholderImages:0,emptyCssReferences:0},outputSha256:createHash('sha256').update(html[i]).digest('hex')}))};
  const bytes=zip([['review-manifest.json',JSON.stringify(manifest)],...paths.map((path,i)=>[path,html[i]])]);
  await page.goto(base+'/private-review.html#page='+'1'.repeat(24));await page.locator('.reader-manual summary').click();
  await page.locator('#private-review-file').setInputFiles({name:'synthetic-beginner.zip',mimeType:'application/zip',buffer:bytes});
  const frame=page.frameLocator('#private-review-frame');await frame.locator('#case-0').waitFor({state:'attached'});await page.locator('#reader-settings').evaluate(e=>e.open=false);
  const measure=()=>frame.locator('.beg_com_all').evaluate(row=>{const left=row.querySelector('.beg_com_left'),border=row.querySelector('.beg_com_bottom'),after=row.ownerDocument.getElementById('after-balloon');return {
   fitted:left.hasAttribute('data-reader-beginner-comment'),height:left.clientHeight,width:left.clientWidth,scroll:left.scrollHeight,
   leftBottom:left.getBoundingClientRect().bottom,borderBottom:border.getBoundingClientRect().bottom,rowBottom:row.getBoundingClientRect().bottom,afterTop:after.getBoundingClientRect().top,text:left.textContent,html:left.innerHTML,
   textRepair:left.hasAttribute('data-reader-clipped')};});
  const fitted=await measure();assert(fitted.fitted,'a clipped decorative border expands the matching retained balloon');
  assert.equal(fitted.textRepair,false,'the fixture reproduces decoration clipping while all text already fits');
  assert(fitted.borderBottom<=fitted.leftBottom+1);assert(fitted.leftBottom<=fitted.rowBottom+1);assert(fitted.afterTop>=fitted.borderBottom);assert.equal(fitted.width,447);assert(fitted.height>112);
  const credit=frame.locator('footer');assert.equal(await credit.getAttribute('data-archive-credit'),'true');
  const creditInfo=await credit.evaluate(e=>{const s=getComputedStyle(e);return {color:s.color,bg:s.backgroundColor,top:e.getBoundingClientRect().top,floatBottom:e.previousElementSibling.getBoundingClientRect().bottom};});
  assert.equal(creditInfo.color,'rgb(53, 43, 34)');assert.equal(creditInfo.bg,'rgb(248, 242, 231)');assert(creditInfo.top>=creditInfo.floatBottom,'credit clears preceding floats');
  await page.locator('#reader-display-menu').evaluate(e=>e.open=true);await page.locator('#reader-adaptive-style').uncheck();
  const original=await measure();assert(!original.fitted);assert.equal(original.height,112);assert(original.borderBottom>original.leftBottom+1);assert.equal(original.text,fitted.text);assert.equal(original.html,fitted.html);
  assert.equal(await credit.evaluate(e=>getComputedStyle(e).backgroundColor),'rgba(0, 0, 0, 0)','original view removes added credit styling');
  await page.locator('#reader-adaptive-style').check();assert((await measure()).fitted);
  await page.locator('#reader-reading-style').check();assert(!(await measure()).fitted);await page.locator('#reader-reading-style').uncheck();assert((await measure()).fitted);
  await page.locator('#reader-zoom').selectOption('fit');await page.setViewportSize({width:390,height:844});
  await page.waitForFunction(()=>{const d=document.getElementById('private-review-frame').contentDocument;return d.querySelector('.beg_com_bottom').getBoundingClientRect().bottom<=d.querySelector('.beg_com_left').getBoundingClientRect().bottom+1;});
  await page.setViewportSize({width:1366,height:768});await page.locator('#reader-zoom').selectOption('100');await page.locator('#reader-display-menu').evaluate(e=>e.open=false);
  for(let i=1;i<cases.length;i++){
   await page.evaluate(id=>location.hash='#page='+id,(i+1).toString(16).repeat(24));await frame.locator('#case-'+i).waitFor({state:'attached'});
   assert.equal((await measure()).fitted,i===1||i===10,'only visible overflowing balloons on known official guide routes are adapted: '+i);
   assert.equal(await credit.getAttribute('data-archive-credit'),cases[i].wrongCredit?null:'true','credit marker requires exact metadata: '+i);
  }
  assert.equal(external,0);assert.deepEqual(errors,[]);
 }finally{await context.close();}
};
