'use strict';
const assert=require('node:assert/strict');
const {createHash}=require('node:crypto');
const {zip}=require('./private-review.test.cjs');

module.exports=async function readerOfficialTabFit(browser,base){
 const context=await browser.newContext({viewport:{width:1366,height:768},serviceWorkers:'block'});
 const errors=[];let external=0;
 try{
  await context.route('**/*',route=>{if(new URL(route.request().url()).origin!==base){external++;return route.abort();}return route.continue();});
  const page=await context.newPage();page.on('pageerror',error=>errors.push(String(error)));
  const prefix='raw_import/official-fit-fixture--12345678/clean/',other=prefix+'assets/1aab377e1b22402862cb0ff2.css',tabs=prefix+'assets/12a872006253c85a918db1d5.css';
  const options=[{}, {allOff:true}, {}, {}, {}, {extra:true}, {css:'.tab_menu_bg{width:350px}',long:true}, {noLink:true}, {css:'.tab_on{position:relative}'}, {lines:true}, {css:'.tab_menu_bg{display:flex}'}, {}, {short:true}];
  const paths=options.map((_,i)=>prefix+'pages/'+(i+1).toString(16).repeat(24)+'.html');
  // Synthetic CSS reproduces the retained fixed-height float/table model.
  const css='.tab_menu_bg{width:669px;height:51px;margin:10px auto;font:12px/16px Arial;color:#333;background:#abc}'+
   '.tab_menu_bg .tab_space{float:left;width:6px}'+
   '.tab_on,.tab_off,.tab_on_left,.tab_on_right,.tab_off_left,.tab_off_right{float:left;height:51px;background:#def}'+
   '.tab_on_left,.tab_on_right,.tab_off_left,.tab_off_right{width:12px}'+
   '.tab_menu_bg table{border:0;height:48px}.tab_menu_bg td{text-align:center;vertical-align:middle}.tab_on td{font-weight:bold}.tab_off a{display:block}';
  const html=options.map((o,i)=>{
   const tab=(kind,label)=>'<div class="'+kind+'_left"></div><div class="'+kind+'"><table><tr><td width="70px">'+label+'</td></tr></table></div><div class="'+kind+'_right"></div><div class="tab_space">&nbsp;</div>';
   const long=o.lines?'Строка 1<br>Строка 2<br>Строка 3<br>Строка 4':o.short?'Коротко':o.long?'Русская подпись, которой требуется значительно больше места среди остальных вкладок':'Длинная русская подпись вкладки';
   return '<!doctype html><html><head><title>Синтетический ряд вкладок</title>'+(!o.noLink?'<link rel="stylesheet" href="../assets/1aab377e1b22402862cb0ff2.css">':'')+
    '<style>.main_right{width:690px}.sub_mainbox{width:677px}'+(o.css||'')+'</style></head><body><h1 id="case-'+i+'">Проверка '+i+'</h1><div class="main_right"><div class="sub_mainbox"><div class="tab_menu_bg"><div class="tab_space">&nbsp;</div>'+
    tab('tab_off','<a id="tab-next" href="'+paths[1].split('/').pop()+'">Раздел 1</a>')+tab(o.allOff?'tab_off':'tab_on',long)+tab('tab_off','Раздел 3')+
    (o.extra?'<div class="unknown">Другой блок</div>':'')+'<br clear="all"></div><p id="article">Статья после вкладок</p></div></div></body></html>';
  });
  const manifest={version:1,status:'private-review-only',pages:paths.map((path,i)=>({path,scope:i===2?'other.example/':'pandorasaga.com/',
   url:i===3?'https://other.example/synthetic.html':i===4?'https://user:pass@pandorasaga.com/synthetic.html':'https://pandorasaga.com/gamedata/synthetic-'+i+'.html',
   title:'Вкладки '+i,status:i===11?'no-compatible-edition':'translated',visual:{placeholderImages:0,emptyCssReferences:0},outputSha256:createHash('sha256').update(html[i]).digest('hex')}))};
  const bytes=zip([['review-manifest.json',JSON.stringify(manifest)],...paths.map((path,i)=>[path,html[i]]),[other,'@import "12a872006253c85a918db1d5.css";'],[tabs,css]]);
  await page.goto(base+'/private-review.html#page='+ '1'.repeat(24));await page.locator('.reader-manual summary').click();
  await page.locator('#private-review-file').setInputFiles({name:'synthetic-tab-fit.zip',mimeType:'application/zip',buffer:bytes});
  const frame=page.frameLocator('#private-review-frame');await frame.locator('#case-0').waitFor({state:'attached'});await page.locator('#reader-settings').evaluate(e=>e.open=false);
  const measure=()=>frame.locator('.tab_menu_bg').evaluate(tab=>{
   const rect=e=>{const r=e.getBoundingClientRect();return {x:r.x,y:r.y,right:r.right,bottom:r.bottom,width:r.width,height:r.height};};
   return {fitted:tab.hasAttribute('data-reader-tabs-fitted'),rect:rect(tab),html:tab.innerHTML,background:tab.ownerDocument.defaultView.getComputedStyle(tab).background,
    article:rect(tab.nextElementSibling),items:[...tab.querySelectorAll(':scope>.tab_on,:scope>.tab_off')].map(e=>({label:e.textContent,rect:rect(e),table:rect(e.querySelector('table')),authoredWidth:e.querySelector('td').getAttribute('width'),inlineStyle:e.querySelector('td').getAttribute('style')}))};
  });
  const fits=m=>{assert(m.fitted);for(const item of m.items){assert(item.rect.x>=m.rect.x-1&&item.rect.right<=m.rect.right+1);assert(Math.abs(item.rect.y-m.rect.y)<1);assert(item.table.bottom<=m.rect.bottom+1);assert(item.table.bottom<=m.article.y+1);assert.equal(item.authoredWidth,'70px');assert.equal(item.inlineStyle,null);}};
  const repaired=await measure();fits(repaired);assert.equal(repaired.rect.height,51);
  await page.locator('#reader-display-menu').evaluate(e=>e.open=true);await page.locator('#reader-adaptive-style').uncheck();
  const original=await measure();assert(!original.fitted);assert(original.items.some(x=>x.table.height>x.rect.height+1));assert.equal(original.rect.height,repaired.rect.height);assert.equal(original.background,repaired.background);
  assert.deepEqual(original.items.map(x=>x.label),repaired.items.map(x=>x.label));
  await page.locator('#reader-adaptive-style').check();fits(await measure());await page.locator('#reader-adaptive-style').uncheck();assert.equal((await measure()).html,original.html,'disabling assistance restores the complete retained tab subtree');
  await page.locator('#reader-adaptive-style').check();await page.locator('#reader-reading-style').check();assert.equal((await measure()).fitted,false);
  await page.locator('#reader-reading-style').uncheck();fits(await measure());
  for(const zoom of ['75','125','100']){await page.locator('#reader-zoom').selectOption(zoom);fits(await measure());}
  await page.locator('#reader-display-menu').evaluate(e=>e.open=false);await frame.locator('#tab-next').click();await frame.locator('#case-1').waitFor({state:'attached'});fits(await measure());
  await page.locator('#private-review-back').click();await frame.locator('#case-0').waitFor({state:'attached'});fits(await measure());
  await page.setViewportSize({width:390,height:844});await page.locator('#reader-display-menu').evaluate(e=>e.open=true);await page.locator('#reader-zoom').selectOption('fit');await page.locator('#reader-display-menu').evaluate(e=>e.open=false);fits(await measure());
  assert(await frame.locator('html').evaluate(e=>e.ownerDocument.scrollingElement.scrollWidth<=e.ownerDocument.defaultView.innerWidth+2));
  await page.setViewportSize({width:1366,height:768});
  for(let i=2;i<html.length;i++){
   await page.evaluate(id=>location.hash='#page='+id,(i+1).toString(16).repeat(24));await frame.locator('#case-'+i).waitFor({state:'attached'});
   assert.equal((await measure()).fitted,false,'foreign, unsupported, already-fitting or insufficient-space cases must remain unchanged: '+i);
   assert.equal(await frame.locator('[data-reader-tab-width]').count(),0,'a rejected proposal must leave no cell markers');
   assert.equal(await frame.locator('style[data-reader-tab-width-style]').count(),0,'a rejected proposal must leave no width overrides');
  }
  assert.equal(external,0);assert.deepEqual(errors,[]);
 }finally{await context.close();}
};
