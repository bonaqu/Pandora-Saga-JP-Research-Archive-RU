const {chromium}=require('playwright-core');
const assert=require('node:assert/strict'),http=require('node:http'),fs=require('node:fs/promises'),path=require('node:path');
(async()=>{
 const root=path.resolve('dist');
 const server=http.createServer(async(req,res)=>{try{
 const p=path.resolve(root,'.'+decodeURIComponent(new URL(req.url,'http://localhost').pathname));if(p!==root&&!p.startsWith(root+path.sep))throw Error('outside');
 const file=p===root?path.join(root,'index.html'):p;
 const ext=path.extname(file);res.setHeader('Content-Type',ext==='.html'?'text/html; charset=utf-8':ext==='.js'?'text/javascript':ext==='.css'?'text/css':'application/octet-stream');res.end(await fs.readFile(file))
 }catch{res.statusCode=404;res.end()}});
 await new Promise(r=>server.listen(0,'127.0.0.1',r));const base='http://127.0.0.1:'+server.address().port;
 let browser;try{
 browser=await chromium.launch({executablePath:process.env.CHROME_BIN||'/usr/bin/google-chrome',headless:true,args:['--no-sandbox']});
 const page=await browser.newPage({viewport:{width:1366,height:768}});
 const errors=[];page.on('pageerror',e=>errors.push(String(e)));
 let requests=0;await page.route('https://web.archive.org/**',async route=>{requests++;await route.fulfill({contentType:'image/gif',body:Buffer.from('R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7','base64')})});
 await page.goto(base+'/index.html');
 const local=JSON.parse(await fs.readFile(path.join(root,'localization-index.json'),'utf8')).pages;
 assert.equal(await page.locator('#no-localizations').count(),local.length?0:1);
 assert.equal(await page.locator('a[href*="translate.yandex.ru"],a[href*="translate.google.com"],a[href="reader.html"]').count(),0);
 assert.equal(await page.locator('header a[href="queue.html"],header a[href="catalog.html"]').count(),0);
 if(local.length){await page.locator('header .nav-menu summary').first().click();assert.equal(await page.locator('.nav-menu[open]').count(),1);await page.keyboard.press('Escape');assert.equal(await page.locator('.nav-menu[open]').count(),0);}
 const {zip,fixture,p1,p2}=require('./private-review.test.cjs');
 await page.locator('main a[href="private-review.html"]').click();
 let unexpected=0;await page.route('https://untrusted.invalid/**',async route=>{unexpected++;await route.abort()});
 await page.locator('#private-review-file').setInputFiles({name:'synthetic-review.zip',mimeType:'application/zip',buffer:zip(fixture())});
 await page.locator('#private-review-controls').waitFor({state:'visible'});
 const privateFrame=page.frameLocator('#private-review-frame');
 await privateFrame.locator('#one').waitFor();
 assert.equal(await privateFrame.locator('#one').evaluate(e=>getComputedStyle(e).color),'rgb(17, 34, 51)');
 await privateFrame.locator('#image').evaluate(e=>e.decode());
 assert.equal(await privateFrame.locator('#image').evaluate(e=>e.naturalWidth),1);
 assert.equal(await privateFrame.locator('#external').getAttribute('href'),null);
 assert.equal(await privateFrame.locator('#external-image').getAttribute('src'),null);
 assert.equal(await privateFrame.locator('script,iframe,meta[http-equiv="refresh"]').count(),0);
 await privateFrame.locator('#next').click();await privateFrame.locator('#target').waitFor();
 assert.equal(await page.locator('#private-review-page').inputValue(),p2);
 await privateFrame.locator('#back').click();await privateFrame.locator('#one').waitFor();
 assert.equal(await page.locator('#private-review-page').inputValue(),p1);
 await page.locator('#private-review-search').fill('нет-такой-страницы');
 assert.equal(await page.locator('#private-review-frame').isVisible(),false);
 await page.locator('#private-review-search').fill('');
 await privateFrame.locator('#one').waitFor();
 await privateFrame.locator('#missing-anchor').click();
 assert((await page.locator('#private-review-details').textContent()).includes('Якорь отсутствует'));
 await page.locator('#private-review-language').selectOption('jp');
 await privateFrame.locator('#target').waitFor();
 assert.equal(await page.locator('#private-review-page option').count(),1);
 assert((await page.locator('#private-review-page option').textContent()).includes('第二ページ'));
 await privateFrame.locator('#back').click();await privateFrame.locator('#one').waitFor();
 assert.equal(await page.locator('#private-review-language').inputValue(),'');
 await page.locator('#private-review-next').click();await privateFrame.locator('#target').waitFor();
 await page.locator('#private-review-prev').click();await privateFrame.locator('#one').waitFor();
 await page.locator('#private-review-save').click();
 await page.waitForFunction(()=>!document.getElementById('private-review-forget').disabled);
 await page.reload();await page.locator('#private-review-controls').waitFor({state:'visible'});await privateFrame.locator('#one').waitFor();
 assert.equal(await page.locator('#private-review-page option').count(),2);
 await page.locator('#private-review-close').click();assert.equal(await page.locator('#private-review-controls').isVisible(),false);
 await page.locator('#private-review-restore').click();await privateFrame.locator('#one').waitFor();
 await page.locator('#private-review-forget').click();await page.waitForFunction(()=>document.getElementById('private-review-storage-status').textContent.includes('удалена'));
 await page.reload();await page.waitForFunction(()=>document.getElementById('private-review-storage-status').textContent.includes('нет'));
 assert.equal(await page.locator('#private-review-controls').isVisible(),false);
 assert.equal(unexpected,0);
 await page.goto(base+'/index.html');
 await page.locator('footer a[href="queue.html"]').click();
 await page.locator('#research-tools summary').click();assert.equal(await page.locator('#research-tools a[href="catalog.html"]:visible').count(),1);
 await page.goto(base+'/queue.html');const total=await page.locator('.site-tile').count();assert(total>100);
 await page.locator('#siteq').fill('DeathKnight');let visible=await page.locator('.site-tile:visible').count();assert(visible>0&&visible<total);
 await page.locator('#siteq').fill('not-a-real-site-xyz');assert.equal(await page.locator('.site-tile:visible').count(),0);
 await page.locator('#siteq').fill('');await page.locator('#sitegroup').selectOption('0');assert.equal(await page.locator('.site-tile:visible').count(),1);
 await page.locator('#sitegroup').selectOption('');await page.locator('#siteavailability').selectOption('capture');assert(await page.locator('.site-tile:visible').count()>0);
 await page.goto(base+'/translated/262.html');assert.equal(await page.locator('a[href*="translate.yandex.ru"],a[href*="translate.google.com"]').count(),0);
 if(!local.some(x=>x.sourceId==='262'))assert(await page.getByText('Полная русская страница ещё не опубликована.',{exact:false}).count()>0);
 for(const entry of local){await page.goto(base+'/localized/'+entry.sourceId+'.html');assert.equal(await page.locator('iframe.local-edition').count(),1);assert.equal(await page.frameLocator('iframe.local-edition').locator('html').getAttribute('lang'),'ru');}
 if(local.some(x=>x.sourceId==='428')){
   await page.goto(base+'/index.html');await page.locator('main a[href="localized/428.html"]').click();
   const wiki=page.frameLocator('iframe.local-edition');
   assert.equal(await wiki.locator('[data-job]').count(),60);
   assert.equal(await wiki.locator('[data-race]').count(),6);
   await wiki.locator('.contents a[href="#pvp"]').click();
   assert.equal(await wiki.locator('#pvp').evaluate(el=>el.ownerDocument.location.hash),'#pvp');
   assert.equal(await page.locator('a[href*="creativecommons.org/licenses/by-sa/4.0"]').count(),0);assert(await page.locator('.source-url').filter({hasText:'creativecommons.org/licenses/by-sa/4.0'}).count()>0);
   await page.setViewportSize({width:390,height:844});
   assert(await wiki.locator('html').evaluate(el=>el.scrollWidth<=el.clientWidth+1));
   await page.setViewportSize({width:1366,height:768});
   if(local.some(x=>x.sourceId==='429')){
     await wiki.locator('main a[href="../../localized/429.html"]').first().click();
     await page.waitForURL('**/localized/429.html');
     const willoo=page.frameLocator('iframe.local-edition');
     assert.equal(await willoo.locator('#history').count(),1);
     await willoo.locator('main a[href="../../localized/430.html"]').first().click();
     await page.waitForURL('**/localized/430.html');
     const rosso=page.frameLocator('iframe.local-edition');
     assert.equal(await rosso.locator('#services').count(),1);
     await rosso.locator('main a[href="../../localized/428.html"]').first().click();
     await page.waitForURL('**/localized/428.html');
   }
 }
 await page.goto(base+'/portal-preview/index.html');assert.equal(await page.locator('.portal-section').count(),6);
 await page.locator('.portal-section[href="races.html"]').click();assert.equal(await page.locator('.portal-entry').count(),6);
 await page.locator('.portal-related a').click();await page.waitForURL('**/localized/428.html#races');
 await page.frameLocator('iframe.local-edition').locator('#races').waitFor();
 assert.equal(await page.frameLocator('iframe.local-edition').locator('#races').evaluate(el=>el.ownerDocument.location.hash),'#races');
 await page.setViewportSize({width:390,height:844});await page.goto(base+'/portal-preview/classes.html');assert.equal(await page.locator('.portal-entry').count(),4);assert(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth+1));await page.setViewportSize({width:1366,height:768});
 await page.goto(base+'/portal-preview/wars.html');await page.locator('a[href="honor.html"]').click();assert.equal(await page.locator('#honor-2 tbody tr').count(),13);assert.equal(await page.locator('#honor-0 tbody tr').count(),12);await page.setViewportSize({width:390,height:844});assert(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth+1));await page.setViewportSize({width:1366,height:768});
 await page.goto(base+'/fourth-jobs.html');assert.equal(await page.locator('#termrows tr').count(),32);await page.locator('#termq').fill('Gunslinger');assert.equal(await page.locator('#termrows tr:visible').count(),1);await page.goto(base+'/rights.html');assert(await page.getByText('Запросы подготовлены, не отправлены.',{exact:false}).count()>0);await page.goto(base+'/media.html');assert.equal(requests,0);assert(await page.locator('.load-media').count()>=19);await page.locator('.load-media').first().click();await page.locator('.media-slot img:visible').first().waitFor();assert.equal(requests,1);await page.locator('.load-media').first().click();assert.equal(await page.locator('.media-slot img').count(),0);
 await page.setViewportSize({width:390,height:844});await page.goto(base+'/index.html');assert(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth+1));
 await page.goto(base+'/sites/other-daijiten-dip-jp.html');assert(await page.getByText('Дочерние адреса',{exact:false}).count()>0);assert.equal(await page.locator('a[href*="translate.yandex.ru"]').count(),0);
 await page.goto(base+'/catalog.html');await page.locator('#q').fill('DeathKnight');assert(await page.locator('#cards article:visible').count()>0);
 await page.goto(base+'/fansites.html');await page.locator('#siteq').fill('Highlander');assert(await page.locator('.site-tile:visible').count()>0);
 await page.goto(base+'/official.html');assert(await page.locator('.retro-layout a').count()>50);
 assert.deepEqual(errors,[]);console.log('Browser smoke: filters, compact navigation, opt-in media, mobile layout and major routes passed');
 }finally{if(browser)await browser.close();await new Promise(r=>server.close(r))}
})().catch(e=>{console.error(e);process.exitCode=1});
