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
 await page.goto(base+'/index.html');const total=await page.locator('.site-tile').count();assert(total>100);
 await page.locator('#siteq').fill('DeathKnight');let visible=await page.locator('.site-tile:visible').count();assert(visible>0&&visible<total);
 await page.locator('#siteq').fill('not-a-real-site-xyz');assert.equal(await page.locator('.site-tile:visible').count(),0);
 await page.locator('#siteq').fill('');await page.locator('#sitegroup').selectOption('0');assert.equal(await page.locator('.site-tile:visible').count(),1);
 await page.locator('#sitegroup').selectOption('');await page.locator('#siteavailability').selectOption('capture');assert(await page.locator('.site-tile:visible').count()>0);
 await page.locator('summary').filter({hasText:'База знаний'}).click();assert.equal(await page.locator('.nav-menu[open]').count(),1);await page.keyboard.press('Escape');assert.equal(await page.locator('.nav-menu[open]').count(),0);
 await page.goto(base+'/index.html');await page.locator('.site-tile h3 a').first().click();assert(await page.locator('.read-primary').count()>0);const tr=await page.locator('.read-primary').first().getAttribute('href');assert(tr.startsWith('https://translate.yandex.ru/translate?'));let params=new URL(tr).searchParams;assert.equal(params.get('lang'),'ja-ru');assert(params.get('url').startsWith('http'));
 await page.goto(base+'/translated/262.html');assert((await page.locator('.read-primary').first().getAttribute('href')).includes('translate.yandex.ru'));
 await page.goto(base+'/translated/262.html');const before=await page.locator('.read-primary').first().getAttribute('href');assert(before.startsWith('https://translate.yandex.ru/'));
 await page.evaluate(()=>{document.documentElement.dataset.psReader='installed';window.dispatchEvent(new Event('ps-reader-ready'))});
 const after=await page.locator('.read-primary').first().getAttribute('href');assert(after.startsWith('https://web.archive.org/web/'));assert(after.endsWith('#psru=1'));
 await page.goto(base+'/media.html');assert.equal(requests,0);assert(await page.locator('.load-media').count()>=19);await page.locator('.load-media').first().click();await page.locator('.media-slot img:visible').first().waitFor();assert.equal(requests,1);await page.locator('.load-media').first().click();assert.equal(await page.locator('.media-slot img').count(),0);
 await page.setViewportSize({width:390,height:844});await page.goto(base+'/index.html');assert(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth+1));
 await page.goto(base+'/sites/other-daijiten-dip-jp.html');assert(await page.locator('.child-links a').count()>5);const childLink=await page.locator('.child-links a').first().getAttribute('href');assert(childLink.startsWith('https://translate.yandex.ru/translate?'));
 await page.goto(base+'/catalog.html');await page.locator('#q').fill('DeathKnight');assert(await page.locator('#cards article:visible').count()>0);
 await page.goto(base+'/fansites.html');await page.locator('#siteq').fill('Highlander');assert(await page.locator('.site-tile:visible').count()>0);
 await page.goto(base+'/official.html');assert(await page.locator('.retro-layout a').count()>100);
 assert.deepEqual(errors,[]);console.log('Browser smoke: filters, compact navigation, opt-in media, mobile layout and major routes passed');
 }finally{if(browser)await browser.close();await new Promise(r=>server.close(r))}
})().catch(e=>{console.error(e);process.exitCode=1});
