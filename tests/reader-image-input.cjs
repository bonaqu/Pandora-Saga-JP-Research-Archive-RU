'use strict';
const assert=require('node:assert/strict');
const {createHash}=require('node:crypto');
const {zip}=require('./private-review.test.cjs');

module.exports=async function readerImageInput(browser,base){
 const context=await browser.newContext({viewport:{width:1366,height:768},serviceWorkers:'block'});
 const errors=[];let external=0;
 try{
  await context.route('**/*',route=>{if(new URL(route.request().url()).origin!==base){external++;return route.abort();}return route.continue();});
  const page=await context.newPage();page.on('pageerror',error=>errors.push(String(error)));
  const prefix='raw_import/image-input-fixture--12345678/clean/',file=prefix+'pages/'+'1'.repeat(24)+'.html',asset=prefix+'assets/'+'2'.repeat(24)+'.gif',css=prefix+'assets/'+'3'.repeat(24)+'.css';
  const rel='../assets/'+'2'.repeat(24)+'.gif',raster='R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7';
  const hostile=['https://untrusted.invalid/input.gif','//untrusted.invalid/input.gif','javascript:parent.imageInputInjected=true','blob:'+base+'/untrusted',
   'data:image/gif;base64,'+raster,'data:image/svg+xml,%3Csvg%20onload%3Dalert(1)%3E','../assets/'+'3'.repeat(24)+'.css','../assets/'+'4'.repeat(24)+'.gif','../assets/missing.svg','%2e%2e/assets/'+'2'.repeat(24)+'.gif'];
  const html='<!doctype html><html><head><title>Сохранённая графика отключённой кнопки</title></head><body><h1 id="ready">Графическая кнопка</h1>'+
   '<form action="https://untrusted.invalid/submit" onsubmit="parent.imageInputInjected=true"><input type="text" name="unsafe-form"></form>'+
   '<div><input id="local-image" type="image" src="'+rel+'" alt="Вход" width="64" height="24" form="foreign-form" formaction="https://untrusted.invalid/submit" onclick="parent.imageInputInjected=true" onerror="parent.imageInputInjected=true"></div>'+
   '<input id="uppercase-image" type="IMAGE" src="'+rel+'" alt="Другая кнопка">'+
   hostile.map((src,i)=>'<input id="hostile-'+i+'" type="image" src="'+src+'" onload="parent.imageInputInjected=true" onerror="parent.imageInputInjected=true" alt="Недопустимый источник '+i+'">').join('')+
   '<input id="ordinary" type="text" src="'+rel+'" value="Исходное значение"><input id="submit" type="submit" src="'+rel+'" value="Отправить">'+
   '<script>parent.imageInputInjected=true</script></body></html>';
  const manifest={version:1,status:'private-review-only',pages:[{path:file,scope:'example.test/',url:'https://example.test/entry',title:'Графическая кнопка',status:'translated',visual:{placeholderImages:0,emptyCssReferences:0},outputSha256:createHash('sha256').update(html).digest('hex')}]};
  const bytes=zip([['review-manifest.json',JSON.stringify(manifest)],[file,html],[asset,Buffer.from(raster,'base64')],[css,'body{color:inherit}'],[prefix+'assets/missing.svg','<svg xmlns="http://www.w3.org/2000/svg" width="1" height="1"/>']]);
  await page.goto(base+'/private-review.html#page='+'1'.repeat(24));await page.locator('.reader-manual summary').click();
  await page.locator('#private-review-file').setInputFiles({name:'synthetic-image-input.zip',mimeType:'application/zip',buffer:bytes});
  const frame=page.frameLocator('#private-review-frame');await frame.locator('#ready').waitFor({state:'attached'});await page.locator('#reader-settings').evaluate(e=>e.open=false);
  for(const id of ['local-image','uppercase-image']){
   const state=await frame.locator('#'+id).evaluate(async input=>{const image=new Image();image.src=input.src;await image.decode();const r=input.getBoundingClientRect();return {src:input.getAttribute('src'),type:input.type,disabled:input.disabled,naturalWidth:image.naturalWidth,naturalHeight:image.naturalHeight,width:r.width,height:r.height,alt:input.alt};});
   assert(state.src.startsWith('blob:'));assert.equal(state.type,'image');assert(state.disabled);assert.equal(state.naturalWidth,1);assert.equal(state.naturalHeight,1);
   if(id==='local-image'){assert.equal(state.width,64);assert.equal(state.height,24);assert.equal(state.alt,'Вход');}
  }
  for(let i=0;i<hostile.length;i++)assert.equal(await frame.locator('#hostile-'+i).getAttribute('src'),null,'Untrusted/non-raster/missing input source must stay absent: '+i);
  for(const id of ['ordinary','submit']){assert.equal(await frame.locator('#'+id).getAttribute('src'),null);assert(await frame.locator('#'+id).isDisabled());}
  assert.equal(await frame.locator('#ordinary').inputValue(),'Исходное значение');assert.equal(await frame.locator('#ordinary').getAttribute('type'),'text');
  assert.equal(await frame.locator('form,script,[action],[formaction],[form]').count(),0);
  assert.equal(await frame.locator('body').evaluate(body=>[...body.querySelectorAll('*')].some(e=>e.getAttributeNames().some(a=>a.toLowerCase().startsWith('on')))),false);
  const url=page.url();await frame.locator('#local-image').click({force:true});assert.equal(page.url(),url);assert.equal(context.pages().length,1);assert.equal(await page.evaluate(()=>window.imageInputInjected),undefined);
  assert.equal(external,0);assert.deepEqual(errors,[]);
 }finally{await context.close();}
};
