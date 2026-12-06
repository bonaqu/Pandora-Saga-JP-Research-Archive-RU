'use strict';
const assert=require('node:assert/strict');
const {createHash}=require('node:crypto');
const {deflateSync}=require('node:zlib');
const {zip}=require('./private-review.test.cjs');
const {crc32,openReview}=require('../site/private-review.js');

function solidPng(width,height){
 const header=Buffer.alloc(13);header.writeUInt32BE(width);header.writeUInt32BE(height,4);header[8]=8;header[9]=2;
 const pixels=Buffer.alloc((width*3+1)*height);
 for(let y=0;y<height;y++)for(let x=0;x<width;x++){
  const offset=y*(width*3+1)+1+x*3;pixels[offset]=64;pixels[offset+1]=140;pixels[offset+2]=190;
 }
 const chunk=(type,data)=>{const name=Buffer.from(type),size=Buffer.alloc(4),crc=Buffer.alloc(4);size.writeUInt32BE(data.length);crc.writeUInt32BE(crc32(Buffer.concat([name,data])));return Buffer.concat([size,name,data,crc]);};
 return Buffer.concat([Buffer.from([137,80,78,71,13,10,26,10]),chunk('IHDR',header),chunk('IDAT',deflateSync(pixels)),chunk('IEND',Buffer.alloc(0))]);
}

module.exports=async function readerLinkedPreview(browser,base){
 const context=await browser.newContext({viewport:{width:1366,height:768},serviceWorkers:'block'});
 const errors=[];let external=0;
 try{
  await context.route('**/*',route=>{if(new URL(route.request().url()).origin!==base){external++;return route.abort();}return route.continue();});
  const page=await context.newPage();page.on('pageerror',error=>errors.push(String(error)));
  const prefix='raw_import/linked-preview-fixture--12345678/clean/',foreign='raw_import/foreign-preview--12345678/clean/';
  const full=prefix+'assets/'+'a'.repeat(24)+'.png',thumb=prefix+'assets/'+'b'.repeat(24)+'.gif',derived=prefix+'assets/'+'c'.repeat(24)+'.png';
  const other=foreign+'assets/'+'a'.repeat(24)+'.png',css=prefix+'assets/'+'d'.repeat(24)+'.css';
  const rel=path=>'../assets/'+path.split('/').pop();
  const missing='<img data-archive-missing="true" src="../assets/missing.svg">';
  const link=(id,content=missing,href=rel(full),extra='')=>'<a id="'+id+'" href="'+href+'" '+extra+'>'+content+'</a>';
  const source='<h1 id="ready">Предпросмотр сохранённого оригинала</h1><div style="width:620px">'+
   link('unknown',' \n<img id="preview-unknown" data-archive-missing="true" src="../assets/missing.svg" title="Концепт" onload="parent.previewInjected=1"> \n')+
   link('sized','<img id="preview-sized" data-archive-missing="true" src="../assets/missing.svg" alt="Подпись сохранена" width="96" height="136">')+'</div>'+
   link('retained','<img id="retained-thumb" src="'+rel(thumb)+'" width="24" height="24" data-reader-derived-preview="linked-original">')+
   link('caption',missing+'Подпись ссылки')+link('multiple',missing+missing)+link('nested','<span>'+missing+'</span>')+
   link('empty-child',missing+'<span></span>')+link('source-script',missing+'<script>parent.previewInjected=1</script>')+
   link('source-unknown',missing+'<unknown-child>Содержимое</unknown-child>')+
   link('responsive','<img data-archive-missing="true" src="../assets/missing.svg" srcset="'+rel(thumb)+' 1x">')+
   link('lost-target',missing,'../assets/'+'e'.repeat(24)+'.png')+
   link('external',missing,'https://untrusted.invalid/full.png','data-review-image="blob:spoof"')+
   link('script-url',missing,'javascript:parent.previewInjected=1')+
   link('placeholder-target',missing,'../assets/missing.svg')+link('stylesheet-target',missing,rel(css))+
   link('fragment-target',missing,rel(full)+'#part')+link('foreign-asset',missing,'../../../foreign-preview--12345678/clean/assets/'+'a'.repeat(24)+'.png')+
   link('derived-target',missing,rel(derived));
  const identityCases=[{}, {scope:'fan.example/'}, {url:'https://foreign.invalid/community/community3_4a.html'},
   {status:'no-compatible-edition'}, {url:'https://pandorasaga.com:8443/community/community3_4a.html'},
   {url:'https://user:pass@pandorasaga.com/community/community3_4a.html'}];
  const paths=identityCases.map((_,i)=>prefix+'pages/'+(i+1).toString(16).repeat(24)+'.html');
  const html=identityCases.map((_,i)=>'<!doctype html><html><head><title>Проверка предпросмотра '+i+'</title><style>body{font:14px Arial}a{display:inline-block;margin:4px}</style></head><body><span id="case-'+i+'"></span>'+source+'</body></html>');
  const manifest={version:1,status:'private-review-only',pages:paths.map((path,i)=>({path,scope:identityCases[i].scope||'pandorasaga.com/',
   url:identityCases[i].url||'http://pandorasaga.com/community/community3_4a.html',capture:'20130523133149',
   title:'Проверка предпросмотра '+i,status:identityCases[i].status||'translated',
   derivedImageLocalization:{assetPaths:[derived]},visual:{placeholderImages:19,emptyCssReferences:0},
   outputSha256:createHash('sha256').update(html[i]).digest('hex')}))};
  const fullBytes=solidPng(640,905),fullSha=createHash('sha256').update(fullBytes).digest('hex');
  const bytes=zip([['review-manifest.json',JSON.stringify(manifest)],...paths.map((path,i)=>[path,html[i]]),
   [full,fullBytes],[other,fullBytes],[derived,fullBytes],
   [thumb,Buffer.from('R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7','base64')],
   [css,'body{color:inherit}'],[prefix+'assets/missing.svg','<svg xmlns="http://www.w3.org/2000/svg" width="1" height="1"/>']]);
  const before=await openReview(bytes);
  await page.goto(base+'/private-review.html#page='+'1'.repeat(24));await page.locator('.reader-manual summary').click();
  await page.locator('#private-review-file').setInputFiles({name:'synthetic-linked-preview.zip',mimeType:'application/zip',buffer:bytes});
  const frame=page.frameLocator('#private-review-frame');await frame.locator('#ready').waitFor({state:'attached'});
  await page.locator('#reader-settings').evaluate(e=>e.open=false);
  assert.equal(await frame.locator('img[data-reader-derived-preview]').count(),2);
  const note='Предпросмотр из сохранённого полного изображения; исходная миниатюра не сохранилась';
  for(const id of ['preview-unknown','preview-sized']){
   const state=await frame.locator('#'+id).evaluate(async img=>{
    await img.decode();const r=img.getBoundingClientRect();
    return {src:img.getAttribute('src'),linked:img.parentElement.getAttribute('data-review-image'),derived:img.dataset.readerDerivedPreview,
     missing:img.dataset.archiveMissing,width:r.width,height:r.height,naturalWidth:img.naturalWidth,naturalHeight:img.naturalHeight,
     authoredWidth:img.getAttribute('width'),authoredHeight:img.getAttribute('height'),alt:img.getAttribute('alt'),title:img.title};
   });
   const displayedSha=await page.evaluate(async src=>{const data=await(await fetch(src)).arrayBuffer();return [...new Uint8Array(await crypto.subtle.digest('SHA-256',data))].map(x=>x.toString(16).padStart(2,'0')).join('');},state.src);
   assert.equal(state.src,state.linked);assert.equal(displayedSha,fullSha);assert.equal(state.derived,'linked-original');
   assert.equal(state.missing,'true');assert.equal(state.naturalWidth,640);assert.equal(state.naturalHeight,905);assert(state.title.includes(note));
   if(id==='preview-unknown'){assert.equal(state.width,300);assert(Math.abs(state.height-905/640*300)<0.1);assert.equal(state.authoredWidth,null);assert.equal(state.authoredHeight,null);assert(state.title.startsWith('Концепт · '));}
   else{assert.equal(state.width,96);assert.equal(state.height,136);assert.equal(state.authoredWidth,'96');assert.equal(state.authoredHeight,'136');assert.equal(state.alt,'Подпись сохранена');}
  }
  assert.equal(await frame.locator('#unknown .archive-fallback-link,#sized .archive-fallback-link').count(),0);
  assert.equal(await frame.locator('#unknown').getAttribute('aria-label'),'Открыть сохранённое полное изображение');
  const rejected=['retained','caption','multiple','nested','empty-child','source-script','source-unknown','responsive','lost-target','external','script-url','placeholder-target','stylesheet-target','fragment-target','foreign-asset','derived-target'];
  for(const id of rejected)assert.equal(await frame.locator('#'+id+' [data-reader-derived-preview]').count(),0,'No ambiguous, authored, non-original or unavailable preview: '+id);
  assert.equal(await frame.locator('#retained-thumb').getAttribute('data-reader-derived-preview'),null,'source reader markers cannot spoof an approved preview');
  assert.equal(await frame.locator('#retained-thumb').getAttribute('data-archive-missing'),null);
  assert((await page.locator('#reader-gallery-count').textContent()).includes('предпросмотров из полных изображений: 2'));
  await frame.locator('#preview-unknown').click();await page.locator('#reader-image-dialog').waitFor({state:'visible'});
  assert.equal(await page.locator('#reader-image-full').evaluate(async img=>{await img.decode();return img.naturalWidth;}),640);
  await page.locator('#reader-image-close').click();
  for(let i=1;i<identityCases.length;i++){
   await page.evaluate(id=>location.hash='#page='+id,(i+1).toString(16).repeat(24));
   await page.waitForFunction(title=>document.getElementById('reader-current-title').textContent.includes(title),'Проверка предпросмотра '+i);
   await frame.locator('#case-'+i).waitFor({state:'attached'});
   assert.equal(await frame.locator('[data-reader-derived-preview]').count(),0,'Only translated official pages qualify: '+i);
  }
  assert.equal(await frame.locator('script,[onclick],[onload],[onerror]').count(),0);
  assert.equal(await page.evaluate(()=>window.previewInjected),undefined);
  const after=await openReview(bytes);assert.deepEqual(after.entries.get(paths[0]),before.entries.get(paths[0]));
  assert.equal(createHash('sha256').update(after.entries.get(paths[0])).digest('hex'),manifest.pages[0].outputSha256);
  assert.equal(external,0);assert.deepEqual(errors,[]);
 }finally{await context.close();}
};
