'use strict';
const assert=require('node:assert/strict');
const {createHash}=require('node:crypto');
const {zip}=require('./private-review.test.cjs');
// Original synthetic glyphs: 1000-unit Cyrillic/JP advances, 550-unit Latin.
// This models the platform-dependent wide Cyrillic without a licensed font.
const wideFont=Buffer.from('d09GRgABAAAAAAQEAAoAAAAACTwAAQAAAAAAAAAAAAAAAAAAAAAAAAAAAABPUy8yAAABZAAAADAAAABgRxDXSGNtYXAAAAGoAAAAdwAAAKyLlfFiZ2x5ZgAAAmQAAAAqAAADWu6yMy9oZWFkAAAA9AAAADYAAAA2L+OwmGhoZWEAAAEsAAAAHgAAACQFegNQaG10eAAAAZQAAAAUAAAAZCjIB9Bsb2NhAAACIAAAAEQAAABEDdAOrW1heHAAAAFMAAAAGAAAACAAIwAGbmFtZQAAApAAAADfAAAB4Mmst2Bwb3N0AAADcAAAAJEAAAEksSy/CwABAAAAAQAAVQIQSV8PPPUAAwPoAAAAAOc6tn4AAAAA5zq2fgBQAAACCAK8AAAAAwACAAAAAAAAeJxjYGRgYFb4bwEkXzAEMMgxcTAARVCAIABKPwLRAAB4nGNgZGBgUGRgYQDRDAxMDGgAAARXACp4nGNgZuZjnMDAysDCQBAwMXIg8eyBAEgZdM1jVvhvwcDArMBwAk2DAgMDAMF5BXN4nGNSYwhgogAzv2AIIAQBdpYNvHicY2BgYGJgYGAGYhEgyQimWRhmAGklBgUgi4nBksGJwZXBjyGcRYRFnkWfxYjFlMWKxYXFI/Vpuk7XvP//gWoNGBwx1FiwOCDU/L/4/9T/E/8P/N/x+8/vT78f/374+/7vu79v/L46y3LG59ImsM0EAABfwCxTAAAAAA0AGgAnADQAQQBOAFsAaAB1AIIAjwCcAKkAtgDDANAA3QDqAPcBBAERAR4BKwE4AUUBUgFfAWwBeQGGAZMBoAGteJxjYGQIYGBg4mDaw8DMwGCsKKgYwLjjnweQyzAqMyozKkO2DAB//ZqQAAB4nJWPTWoCQRCFv9HBkCzcuslPLbMx4E5cCOINVBCX0jZOw+BiHIXZ5DQ5QY6VU+R10gY0GEg1Xf1evXpVNHDHKxkxMnpfOUaLG7Fv3Oaex4Rznhgl3OGBldQsv1XlhWPCLbq8JdxmyHvCOWM+Eu4wyp7nza4ufB2cLcPG27SpQlkGN/PbQ7muJpUrwtHbwu/r8wYbXHFasv7IUT2J/SQyp2FHTYFXDjiMpd6NuDGVWomVOlGbqbrlILZWfaLr5Az6bexeKO815a8JxuCfO+1i62/3yXvp7J87PwE9bl86AHicfcxHFoJQEERRnoo556zs4ANNGnI8uCP2L78WYA/uqPoFveD/RUFAjz4DQoaMGDNhyow5C5asWLNhy449B46cOHPhyo07D568eBOFrXOpk7FMZCpNZjKXhSxl5TV9mb5MS2u8mV9abPLrTaT6pqapY+pYWnvNyVhqaalUx7p9njXdb14kn7At66r5AV2AK4QAAAA=','base64');

module.exports=async function readerOfficialTypography(browser,base){
 const context=await browser.newContext({viewport:{width:1366,height:768},serviceWorkers:'block'});
 const errors=[];let external=0;
 try{
  await context.route('**/*',route=>{if(new URL(route.request().url()).origin!==base){external++;return route.abort();}return route.continue();});
  const page=await context.newPage();page.on('pageerror',error=>errors.push(String(error)));
  const prefix='raw_import/official-type-fixture--12345678/clean/',font=prefix+'assets/'+ 'a'.repeat(24)+'.woff',art=prefix+'assets/'+ 'b'.repeat(24)+'.gif';
  const cases=[{}, {scope:'other.example/'}, {url:'https://other.example/test.html'}, {url:'https://user:pass@pandorasaga.com/test.html'}, {status:'no-compatible-edition'}, {family:'Arial, sans-serif'}];
  const paths=cases.map((_,i)=>prefix+'pages/'+(i+1).toString(16).repeat(24)+'.html');
  const html=cases.map((c,i)=>'<!doctype html><html lang="ja"><head><title>Синтетическая проверка кириллицы</title><style>'+
   '@font-face{font-family:"ＭＳ Ｐゴシック";src:url("../assets/'+ 'a'.repeat(24)+'.woff") format("woff");}'+
   'body{font-family:'+(c.family||'"ＭＳ Ｐゴシック",Osaka,"ヒラギノ角ゴ Pro W3"')+';font-size:14px;line-height:20px;color:#543210}'+
   'p{margin:8px 0}.sample{display:inline-block}#bold{font-weight:bold}#italic{font-style:italic}#tracked{letter-spacing:1px}#explicit{font-family:"ＭＳ Ｐゴシック"}#normal{font-family:Arial,sans-serif}</style></head>'+
   '<body><h1 id="case-'+i+'">Проверка</h1><p><span id="ru" class="sample">Привет</span> <span id="latin" class="sample">ABNEW</span> <span id="jp" class="sample">日本語</span></p>'+
   '<p id="mixed">Привет <span id="mixed-latin" class="sample">ABNEW</span></p>'+
   '<p><span id="bold" class="sample">Привет</span> <span id="italic" class="sample">Привет</span> <span id="tracked" class="sample">Привет</span></p>'+
   '<p><span id="explicit" class="sample">Привет</span> <span id="normal" class="sample">Привет</span></p>'+
   '<img id="art" width="80" height="24" src="../assets/'+ 'b'.repeat(24)+'.gif"><a id="next" href="'+paths[(i+1)%paths.length].split('/').pop()+'">Далее</a></body></html>');
  const manifest={version:1,status:'private-review-only',pages:paths.map((path,i)=>({path,scope:cases[i].scope||'pandorasaga.com/',url:cases[i].url||'https://pandorasaga.com/gamedata/test-'+i+'.html',title:'Кириллица '+i,status:cases[i].status||'translated',visual:{placeholderImages:0,emptyCssReferences:0},outputSha256:createHash('sha256').update(html[i]).digest('hex')}))};
  const bytes=zip([['review-manifest.json',JSON.stringify(manifest)],...paths.map((path,i)=>[path,html[i]]),[font,wideFont],[art,Buffer.from('R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7','base64')]]);
  await page.goto(base+'/private-review.html#page='+ '1'.repeat(24));await page.locator('.reader-manual summary').click();
  await page.locator('#private-review-file').setInputFiles({name:'synthetic-official-type.zip',mimeType:'application/zip',buffer:bytes});
  const frame=page.frameLocator('#private-review-frame');await frame.locator('#case-0').waitFor({state:'attached'});await page.locator('#reader-settings').evaluate(e=>e.open=false);
  const measure=()=>frame.locator('body').evaluate(async body=>{
   const doc=body.ownerDocument,w=doc.defaultView;await doc.fonts.ready;
   const values={};for(const id of ['ru','latin','jp','mixed-latin','bold','italic','tracked','explicit','normal']){
    const e=doc.getElementById(id),s=w.getComputedStyle(e),r=e.getBoundingClientRect();values[id]={width:r.width,family:s.fontFamily,size:s.fontSize,weight:s.fontWeight,style:s.fontStyle,spacing:s.letterSpacing,color:s.color,text:e.textContent,inline:e.getAttribute('style')};
   }
   const art=doc.getElementById('art'),r=art.getBoundingClientRect();
   return {values,text:body.textContent,markers:doc.querySelectorAll('[data-reader-cyrillic]').length,art:{src:art.src,width:r.width,height:r.height,naturalWidth:art.naturalWidth},overflow:doc.scrollingElement.scrollWidth>w.innerWidth+2};
  });
  const repaired=await measure();
  await page.locator('#reader-display-menu').evaluate(e=>e.open=true);await page.locator('#reader-adaptive-style').uncheck();
  const original=await measure();assert.equal(original.markers,0);assert.equal(original.values.ru.width,84,'fixture reproduces 14px-wide Cyrillic glyphs');
  assert(repaired.values.ru.width<original.values.ru.width*.8,'Cyrillic is narrower without fake letter-spacing');
  assert(repaired.markers>0,'the proportional fallback is scoped to the current official page');
  assert.equal(repaired.text,original.text);assert.deepEqual(repaired.art,original.art);
  for(const id of ['latin','jp','mixed-latin','normal'])assert.equal(repaired.values[id].width,original.values[id].width,'non-target glyph metrics stay unchanged: '+id);
  for(const id of Object.keys(original.values))for(const key of ['size','weight','style','spacing','color','text','inline'])assert.equal(repaired.values[id][key],original.values[id][key],id+' '+key);
  assert(repaired.values.explicit.width<original.values.explicit.width*.8);assert(repaired.values.bold.width<original.values.bold.width*.8);assert(repaired.values.italic.width<original.values.italic.width*.8);
  await page.locator('#reader-adaptive-style').check();assert.equal((await measure()).values.ru.width,repaired.values.ru.width);
  await page.locator('#reader-adaptive-style').uncheck();await page.locator('#reader-reading-style').check();const readable=await measure();assert(readable.values.explicit.family.includes('Archive Reader Cyrillic'),'readable mode fixes an explicit Japanese face too');
  await page.locator('#reader-reading-style').uncheck();assert.equal((await measure()).values.ru.width,original.values.ru.width);await page.locator('#reader-adaptive-style').check();
  await page.setViewportSize({width:390,height:844});await page.locator('#reader-zoom').selectOption('fit');await page.locator('#reader-display-menu').evaluate(e=>e.open=false);assert.equal((await measure()).overflow,false);
  await page.setViewportSize({width:1366,height:768});await page.locator('#reader-display-menu').evaluate(e=>e.open=true);await page.locator('#reader-zoom').selectOption('100');await page.locator('#reader-display-menu').evaluate(e=>e.open=false);
  for(let i=1;i<cases.length;i++){
   await page.evaluate(id=>location.hash='#page='+id,(i+1).toString(16).repeat(24));await frame.locator('#case-'+i).waitFor({state:'attached'});const state=await measure();
   if(i<5){assert.equal(state.markers,0,'foreign, credentialed or untranslated pages stay unchanged');assert.equal(state.values.ru.width,84);}
   else{assert(!state.values.ru.family.includes('Archive Reader Cyrillic'),'an already proportional font stays unchanged');assert(state.values.explicit.family.includes('Archive Reader Cyrillic'));}
  }
  await page.locator('#private-review-back').click();await frame.locator('#case-4').waitFor({state:'attached'});assert.equal((await measure()).markers,0);
  assert.equal(external,0);assert.deepEqual(errors,[]);
 }finally{await context.close();}
};
