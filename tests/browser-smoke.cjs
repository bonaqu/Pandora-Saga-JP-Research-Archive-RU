const {chromium}=require('playwright-core');
const assert=require('node:assert/strict'),http=require('node:http'),fs=require('node:fs/promises'),path=require('node:path');
(async()=>{
 const root=path.resolve('dist');
 let cloudHttp=null;
 const server=http.createServer(async(req,res)=>{try{
 if(cloudHttp&&new URL(req.url,'http://localhost').pathname.startsWith('/reader-release/')){cloudHttp(req,res);return;}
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
 const catalog=JSON.parse(await fs.readFile(path.join(root,'archive-catalog.json'),'utf8'));
 const directory=page.locator('#reader-directory');assert.equal(await directory.locator('.reader-directory-item').count(),new Set(catalog.pages.map(p=>p.scope)).size);
 await page.locator('#reader-directory-search').fill('market2');assert.equal(await directory.locator('.reader-directory-item:visible').count(),1);
 await page.locator('#reader-directory-search').fill('');assert.equal(await directory.locator('.reader-directory-item:visible').count(),new Set(catalog.pages.map(p=>p.scope)).size);
 await page.locator('#reader-directory-pages').click();assert.equal(await directory.locator('.reader-directory-page:visible').count(),catalog.pages.length);await page.locator('#reader-directory-search').fill('market2');assert.equal(await directory.locator('.reader-directory-page:visible').count(),catalog.pages.filter(p=>p.scope==='market2.info/').length);await page.locator('#reader-directory-search').fill('');await page.locator('#reader-directory-sites').click();
 const archiveMenu=page.locator('#site-chooser');await archiveMenu.locator('summary').click();
 const menuSearch=page.locator('#site-chooser-search');await menuSearch.fill('market2');assert.equal(await archiveMenu.locator('.site-menu-entry:visible').count(),1);await menuSearch.fill('нет-такого-архива-xyz');assert.equal(await archiveMenu.locator('.site-menu-entry:visible').count(),0);await menuSearch.fill('');
 const officialEntry=archiveMenu.locator('a').filter({hasText:'Официальный сайт Pandora Saga'});assert.equal(await officialEntry.count(),1);
 const menuCatalog=JSON.parse(await fs.readFile(path.join(root,'archive-catalog.json'),'utf8'));const portalHomes=menuCatalog.pages.filter(x=>x.scope==='pandorasaga.com/'&&x.status==='translated'&&!x.limited&&/^https?:\/\/pandorasaga\.com\/index\.action$/.test(x.officialRoute));const officialHomes=portalHomes.length?portalHomes:menuCatalog.pages.filter(x=>x.scope==='pandorasaga.com/'&&x.status==='translated'&&!x.limited&&/^https?:\/\/pandorasaga\.com\/support\/support6_1\.html$/.test(x.officialRoute));
 const officialHref=await officialEntry.getAttribute('href');assert(officialHomes.some(x=>'private-review.html#site='+x.id===officialHref));assert((await officialEntry.textContent()).includes('вход: '+(portalHomes.length?'главная страница':'карта сайта')));
 await officialEntry.click();await page.waitForURL('**/private-review.html#site=*');await page.waitForFunction(label=>document.getElementById('private-review-bookmark-status')?.textContent.includes(label),"Подключите личный ключ один раз");
 await page.goto(base+'/index.html');
 await page.locator('main a[href="archive-catalog.html"]').click();
 const catalogTotal=await page.locator('.archive-catalog-entry').count();assert(catalogTotal>0);
 await page.locator('#archive-catalog-section').selectOption('gamedata');
 const officialGameData=await page.locator('.archive-catalog-entry:visible').count();assert(officialGameData>0&&officialGameData<catalogTotal);
 assert.equal(await page.locator('.archive-catalog-entry:visible:not([data-section="gamedata"])').count(),0);
 await page.locator('#archive-catalog-section').selectOption('');
 await page.locator('#archive-catalog-language').selectOption('ru');
 assert(await page.locator('.archive-catalog-entry:visible').count()>0);
 await page.locator('#archive-catalog-search').fill('нет-такой-страницы-123');
 assert.equal(await page.locator('.archive-catalog-entry:visible').count(),0);
 await page.locator('#archive-catalog-search').fill('');
 const catalogLink=await page.locator('.archive-catalog-entry:visible a').first().getAttribute('href');
 assert(/^private-review\.html#page=[a-f0-9]{24}$/.test(catalogLink));
 await page.locator('.archive-catalog-entry:visible a').first().click();
 assert(new URL(page.url()).hash.startsWith('#page='));
 await page.waitForFunction(label=>document.getElementById('private-review-bookmark-status')?.textContent.includes(label),"Подключите личный ключ");
 await page.goto(base+'/private-review.html');
 await page.locator('.reader-manual summary').click();
 let unexpected=0;await page.route('https://untrusted.invalid/**',async route=>{unexpected++;await route.abort()});
 await page.locator('#private-review-file').setInputFiles({name:'synthetic-review.zip',mimeType:'application/zip',buffer:zip(fixture())});
 await page.locator('#reader-workspace').waitFor({state:'visible'});assert.equal(await page.locator('#reader-page-list').isVisible(),false);assert.equal(await page.locator('#reader-sidebar-toggle').getAttribute('aria-expanded'),'false');await page.locator('#reader-sidebar-toggle').click();await page.locator('#private-review-controls').waitFor({state:'visible'});
 const privateFrame=page.frameLocator('#private-review-frame');
 await privateFrame.locator('#one').waitFor();
 assert((await page.locator('#private-review-version').textContent()).includes('Другая версия ZIP'));
 await page.locator('#private-review-search').fill('Русский текст');
 assert.equal(await page.locator('#private-review-page option').count(),0);
 await page.locator('#reader-filters summary').click();
 await page.locator('#private-review-body-search').check();
 await privateFrame.locator('#one').waitFor();
 assert.equal(await page.locator('#private-review-page option').count(),1);
 assert((await page.locator('.reader-search-snippet').first().textContent()).includes('Русский текст'));
 await page.locator('#private-review-search').fill('текст русский');assert.equal(await page.locator('#private-review-page option').count(),1);
 await page.locator('#private-review-search').fill('parent.document.body');
 assert.equal(await page.locator('#private-review-page option').count(),0);
 await page.locator('#private-review-search').fill('');
 await page.locator('#private-review-body-search').uncheck();
 await privateFrame.locator('#one').waitFor();
 assert.equal(await privateFrame.locator('#one').evaluate(e=>getComputedStyle(e).color),'rgb(17, 34, 51)');
 await page.locator('#reader-find-toggle').click();await page.locator('#reader-find-input').fill('фон');assert.equal(await page.locator('#reader-find-count').textContent(),'1 / 2');await page.locator('#reader-find-next').click();assert.equal(await page.locator('#reader-find-count').textContent(),'2 / 2');await page.locator('#reader-find-input').fill('missing-xyz');assert.equal(await page.locator('#reader-find-count').textContent(),'Нет совпадений');await page.locator('#reader-find-close').click();
 assert.equal(await privateFrame.locator('html').evaluate(e=>e.ownerDocument.compatMode),'CSS1Compat');
 assert.equal(await privateFrame.locator('#legacy-h7').textContent(),'Сохранённый нестандартный заголовок');
 assert(await privateFrame.locator('#legacy-details p').isVisible());
 assert.equal(await privateFrame.locator('#hidden-legacy').isVisible(),false);
 assert.notEqual(await privateFrame.locator('#old-hr').getAttribute('noshade'),null);
 assert.notEqual(await privateFrame.locator('#clip-text').getAttribute('data-reader-clipped'),null);
 assert(await privateFrame.locator('#clip-text').evaluate(e=>e.clientHeight>=e.scrollHeight-3));
 for(const id of ['clip-nested','clip-nowrap','clip-inner','clip-outer']){assert.notEqual(await privateFrame.locator('#'+id).getAttribute('data-reader-clipped'),null);assert(await privateFrame.locator('#'+id).evaluate(e=>e.clientHeight>=e.scrollHeight-3));}
 for(const id of ['clip-decoration','clip-sprite'])assert.equal(await privateFrame.locator('#'+id).getAttribute('data-reader-clipped'),null);
 assert.equal(await privateFrame.locator('#missing-img').evaluate(e=>e.getBoundingClientRect().width),48);
 assert((await privateFrame.locator('#missing-img').getAttribute('title')).includes('Утраченная иллюстрация'));
 assert(await privateFrame.locator('#image-navigation .archive-fallback-link').isVisible());
 assert((await privateFrame.locator('#image-navigation .archive-fallback-link').textContent()).includes('第二ページ'));
 assert.equal(await privateFrame.locator('#lost-image-navigation .archive-fallback-link').textContent(),'Архивная кнопка');
 assert.equal(await privateFrame.locator('#lost-image-navigation').getAttribute('href'),null);
 assert(await page.locator('#reader-layout-repair').isVisible());
 await page.locator('#reader-layout-repair').click();
 assert.equal(await privateFrame.locator('html').getAttribute('data-reader-readable'),'true');
 assert.equal(await privateFrame.locator('#wide-legacy').evaluate(e=>getComputedStyle(e).overflow),'visible');
 assert(await privateFrame.locator('#wide-legacy').evaluate(e=>e.getBoundingClientRect().width<=e.ownerDocument.documentElement.clientWidth));
 await page.locator('#reader-display-menu summary').click();await page.locator('#reader-reading-style').uncheck();await page.locator('#reader-adaptive-style').uncheck();assert.equal(await privateFrame.locator('html').getAttribute('data-reader-adaptive'),null);assert.equal(await privateFrame.locator('#image-navigation .archive-fallback-link').isVisible(),false);assert.equal(await privateFrame.locator('#clip-text').getAttribute('data-reader-clipped'),null);for(const id of ['clip-nested','clip-nowrap']){assert.equal(await privateFrame.locator('#'+id).getAttribute('data-reader-clipped'),null);assert.equal(await privateFrame.locator('#'+id).evaluate(e=>e.clientHeight),20);}await page.locator('#reader-adaptive-style').check();await page.locator('#reader-display-menu summary').click();
 await privateFrame.locator('#image').evaluate(e=>e.decode());
 assert.equal(await privateFrame.locator('#image').evaluate(e=>e.naturalWidth),1);
 assert.equal(await privateFrame.locator('#external').getAttribute('href'),null);
 assert.equal(await privateFrame.locator('#external-image').getAttribute('src'),null);
 assert.equal(await privateFrame.locator('#external').getAttribute('data-reader-unavailable'),'true');
 await privateFrame.locator('#external').click();assert((await page.locator('#reader-page-notice').textContent()).includes('не ведёт'));
 await page.locator('#reader-outline summary').click();assert.equal(await page.locator('#reader-outline-list button').first().textContent(),'Русский текст');
 await page.locator('#reader-outline-list button').first().click();await page.locator('#reader-outline summary').click();
 await page.locator('#reader-gallery-open').click();assert.equal(await page.locator('#reader-gallery-list button').count(),1);
 await page.locator('#reader-gallery-list button').first().click();assert(await page.locator('#reader-image-dialog').isVisible());assert.equal(await page.locator('#reader-image-counter').textContent(),'1 / 1');assert(await page.locator('#reader-image-prev').isDisabled());assert(await page.locator('#reader-image-next').isDisabled());
 assert((await page.locator('#reader-image-full').getAttribute('src')).startsWith('blob:'));
 await page.locator('#reader-image-close').click();await page.locator('#reader-gallery-close').click();
 assert((await privateFrame.locator('body').getAttribute('background')).startsWith('blob:'));
 assert((await privateFrame.locator('#legacy-bg').getAttribute('background')).startsWith('blob:'));
 assert.equal(await privateFrame.locator('#external-bg').getAttribute('background'),null);
 assert((await privateFrame.locator('#legacy-bg').evaluate(e=>getComputedStyle(e).backgroundImage)).includes('blob:'));
 const srcset=await privateFrame.locator('#responsive').getAttribute('srcset');assert(srcset.startsWith('blob:')&&srcset.endsWith(' 1x')&&!srcset.includes('untrusted'));
 await privateFrame.locator('#responsive').evaluate(e=>e.decode());
 await privateFrame.locator('#top-link').click();assert(!(await page.locator('#private-review-details').textContent()).includes('Якорь отсутствует'));
 assert.equal(await privateFrame.locator('script,iframe,meta[http-equiv="refresh"]').count(),0);
 await privateFrame.locator('#next').evaluate(e=>{e.ownerDocument.body.style.minHeight='2500px';e.ownerDocument.scrollingElement.scrollTop=400;});
 await page.evaluate(()=>document.getElementById('private-review-frame').contentDocument.getElementById('next').click());await privateFrame.locator('#target').waitFor();
 assert.equal(await page.locator('#private-review-page').inputValue(),p2);
 await page.locator('#private-review-back').click();await privateFrame.locator('#one').waitFor();
 assert.equal(await page.locator('#private-review-page').inputValue(),p1);
 await page.waitForFunction(()=>document.getElementById('private-review-frame').contentDocument.scrollingElement.scrollTop===400);
 await page.locator('#private-review-forward').click();await privateFrame.locator('#target').waitFor();
 assert.equal(await page.locator('#private-review-page').inputValue(),p2);
 await privateFrame.locator('#back').click();await privateFrame.locator('#one').waitFor();
 assert.equal(await page.locator('#private-review-page').inputValue(),p1);
 assert(await page.locator('#private-review-forward').isDisabled());
 await page.locator('#private-review-visual').selectOption('missing');assert.equal(await page.locator('#private-review-page option').count(),1);assert.equal(await page.locator('#private-review-page').inputValue(),p1);
 await page.locator('#private-review-visual').selectOption('no-reported-missing');await privateFrame.locator('#target').waitFor();
 assert.equal(await page.locator('#private-review-page option').count(),1);
 await privateFrame.locator('#back').click();await privateFrame.locator('#one').waitFor();
 assert.equal(await page.locator('#private-review-visual').inputValue(),'');
 await page.locator('#private-review-search').fill('нет-такой-страницы');
 assert.equal(await page.locator('#private-review-frame').isVisible(),false);
 await page.locator('#private-review-search').fill('');
 await privateFrame.locator('#one').waitFor();
 await privateFrame.locator('#legacy-hash-link').click();assert(!(await page.locator('#private-review-details').textContent()).includes('Якорь отсутствует'));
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
 // A corrupt replacement cannot close an already verified view.
 await page.locator('#private-review-focus').click();assert.equal(await page.locator('#private-review-drop').isVisible(),false);await page.locator('#private-review-focus').click();assert.equal(await page.locator('#private-review-drop').isVisible(),true);
 await page.locator('#private-review-file').setInputFiles({name:'invalid.zip',mimeType:'application/zip',buffer:Buffer.from('bad ZIP')});
 await page.waitForFunction(()=>document.getElementById('private-review-update-status').textContent.includes('Текущая копия не изменена'));
 await privateFrame.locator('#one').waitFor();
 assert.equal(await page.locator('#private-review-page').inputValue(),p1);
 await page.locator('#private-review-auto-save').check();
 await page.locator('#private-review-save').click();
 await page.waitForFunction(()=>!document.getElementById('private-review-forget').disabled);
 // Valid replacement keeps the current page and refreshes the explicitly saved copy.
 await page.locator('#private-review-next').click();await privateFrame.locator('#target').waitFor();
 const replacement=zip(fixture(),{deflate:false});
 await page.locator('#private-review-file').setInputFiles({name:'updated-review.zip',mimeType:'application/zip',buffer:replacement});
 await page.waitForFunction(()=>document.getElementById('private-review-update-status').textContent.includes('Сохранённая копия обновлена'));
 await privateFrame.locator('#target').waitFor();
 assert.equal(await page.locator('#private-review-page').inputValue(),p2);
 assert((await page.locator('#private-review-version').textContent()).includes('updated-review.zip'));
 await page.locator('#private-review-prev').click();await privateFrame.locator('#one').waitFor();
 await page.reload();await privateFrame.locator('#one').waitFor();assert.equal(await page.locator('#reader-page-list').isVisible(),false);await page.locator('#reader-sidebar-toggle').click();await page.locator('#private-review-controls').waitFor({state:'visible'});
 assert.equal(await page.locator('#private-review-page option').count(),2);
 assert((await page.locator('#private-review-version').textContent()).includes('updated-review.zip'));assert(await page.locator('#private-review-auto-save').isChecked());
 await page.goto(base+'/private-review.html#site='+ '1'.repeat(24));await privateFrame.locator('#one').waitFor();
 await page.waitForFunction(()=>document.getElementById('private-review-language').value==='');
 assert.equal(await page.locator('#private-review-scope').inputValue(),'example.jp/');
 assert.equal(await page.locator('#reader-site-switch').inputValue(),'example.jp/');assert((await page.locator('#reader-site-home').getAttribute('title')).includes('example.jp'));await page.locator('#reader-site-home').click();await privateFrame.locator('#one').waitFor();await page.locator('#reader-all-sites').click();assert.equal(await page.locator('#private-review-scope').inputValue(),'');assert(await page.locator('#reader-page-list').isVisible());await page.locator('#private-review-focus').click();assert.equal(await page.locator('#reader-page-list').isVisible(),false);assert.equal(await page.locator('#reader-all-sites').isDisabled(),false);await page.locator('#reader-all-sites').click();assert.equal(await page.locator('#private-review-focus').getAttribute('aria-pressed'),'false');assert(await page.locator('#reader-page-list').isVisible());await page.locator('#reader-site-switch').selectOption('example.jp/');await privateFrame.locator('#one').waitFor();
 assert.equal(await page.locator('#private-review-page option').count(),2);
 await page.goto(base+'/private-review.html#site='+ '2'.repeat(24));await privateFrame.locator('#one').waitFor();
 await page.goto(base+'/private-review.html?all=1');await privateFrame.locator('#one').waitFor();await page.locator('#reader-sidebar-toggle').click();
 await page.locator('#reader-filters').evaluate(e=>e.open=true);
 await page.locator('#private-review-language').selectOption('');
 await page.locator('#private-review-next').click();await privateFrame.locator('#target').waitFor();
 const pageHash='#page='+ '2'.repeat(24);
 assert.equal(await page.locator('#private-review-bookmark').getAttribute('href'),pageHash);
 await page.locator('#reader-display-menu summary').click();await page.locator('#private-review-bookmark').click();assert.equal(new URL(page.url()).hash,pageHash);
 await page.reload();await privateFrame.locator('#target').waitFor();
 assert.equal(await page.locator('#private-review-page').inputValue(),p2);
 await page.goto(base+'/private-review.html#page='+ '3'.repeat(24));
 await page.waitForFunction(()=>document.getElementById('private-review-bookmark-status').textContent.includes('отсутствует'));
 await page.goto(base+'/private-review.html');await privateFrame.locator('#one').waitFor();
 await page.locator('#private-review-close').click();assert.equal(await page.locator('#reader-workspace').isVisible(),false);
 await page.locator('#private-review-restore').click();await privateFrame.locator('#one').waitFor();
 await page.locator('#private-review-forget').click();await page.waitForFunction(()=>document.getElementById('private-review-storage-status').textContent.includes('удалена'));
 await page.reload();await page.waitForFunction(()=>document.getElementById('private-review-storage-status').textContent.includes('нет'));
 assert.equal(await page.locator('#reader-workspace').isVisible(),false);
 assert.equal(unexpected,0);
 // Switching stays available above the original page, restores per-site context,
 // and resolves old site-entry links to the site's captured root.
 const otherPrefix='raw_import/other--cafe1234/clean/',otherRoot=otherPrefix+'pages/'+'6'.repeat(24)+'.html',otherDeep=otherPrefix+'pages/'+'7'.repeat(24)+'.html',fullImage=p1.replace(/pages\/[^/]+$/,'assets/'+'8'.repeat(24)+'.gif');
 const navHtml=[
  [p1,'<html><body bgcolor="#eee0bf"><h1 id="nav-a">Альфа — начало</h1><a id="nav-a-article" href="'+'2'.repeat(24)+'.html">Статья</a></body></html>','https://example.jp/','example.jp/',25],
  [p2,'<html><body><h1 id="nav-a-deep">Статья Альфы</h1><a id="nav-b-link" href="../../../other--cafe1234/clean/pages/'+'6'.repeat(24)+'.html">Другой архивный сайт</a><a id="nav-full-image" href="../assets/'+'8'.repeat(24)+'.gif#preview">Открыть иллюстрацию</a><a id="nav-external-image" href="https://untrusted.invalid/image.gif">Недоступное изображение</a><div style="height:1800px">Длинная сохранённая статья</div></body></html>','https://example.jp/entry.html','example.jp/',0],
  [otherRoot,'<html><body><h1 id="nav-b">Бета — начало</h1><a href="'+'7'.repeat(24)+'.html">Дневник</a></body></html>','http://other.jp/blog/','other.jp/blog/',20],
  [otherDeep,'<html><body><h1 id="nav-b-deep">Дневник Беты</h1></body></html>','https://other.jp/blog/month-201001.html','other.jp/blog/',0]
 ];
 const navManifest={version:1,status:'private-review-only',pages:navHtml.map(([path,html,url,scope,placeholderImages],i)=>({path,url,scope,title:['Альфа — начало','Статья Альфы','Бета — начало','Дневник Беты'][i],status:'translated',visual:{placeholderImages,emptyCssReferences:0},outputSha256:require('node:crypto').createHash('sha256').update(html).digest('hex')}))};
 const navZip=zip([['review-manifest.json',JSON.stringify(navManifest)],...navHtml.map(([path,html])=>[path,html]),[fullImage,Buffer.from('R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7','base64')]]);
 await page.goto(base+'/private-review.html#site='+'7'.repeat(24));await page.locator('.reader-manual summary').click();
 await page.locator('#private-review-file').setInputFiles({name:'navigation-fixture.zip',mimeType:'application/zip',buffer:navZip});await privateFrame.locator('#nav-b').waitFor();
 assert.equal(await page.locator('#reader-site-switch option').count(),3);assert.equal(await page.locator('#reader-site-switch').inputValue(),'other.jp/blog/');
 assert.equal(new URL(page.url()).hash,'#page='+'6'.repeat(24));
 await page.locator('#reader-site-switch').selectOption('example.jp/');await privateFrame.locator('#nav-a').waitFor();
 assert.equal(await privateFrame.locator('body').evaluate(e=>getComputedStyle(e).backgroundColor),'rgb(238, 224, 191)');
 await privateFrame.locator('#nav-a-article').click();await privateFrame.locator('#nav-a-deep').waitFor();assert.equal(new URL(page.url()).hash,'#page='+'2'.repeat(24));
 await privateFrame.locator('#nav-full-image').click();await page.locator('#reader-image-dialog').waitFor({state:'visible'});assert((await page.locator('#reader-image-full').getAttribute('src')).startsWith('blob:'));assert((await page.locator('#reader-image-caption').textContent()).includes('Открыть иллюстрацию'));await page.locator('#reader-image-close').click();
 assert.equal(await privateFrame.locator('#nav-external-image').getAttribute('data-reader-unavailable'),'true');
 await privateFrame.locator('body').evaluate(e=>{e.ownerDocument.scrollingElement.scrollTop=420;});
 await page.locator('#reader-site-switch').selectOption('other.jp/blog/');await privateFrame.locator('#nav-b').waitFor();
 await page.locator('#reader-site-switch').selectOption('example.jp/');await privateFrame.locator('#nav-a-deep').waitFor();
 await page.waitForFunction(()=>document.getElementById('private-review-frame').contentDocument.scrollingElement.scrollTop===420);
 await privateFrame.locator('#nav-b-link').click();await privateFrame.locator('#nav-b').waitFor();assert.equal(await page.locator('#reader-site-switch').inputValue(),'other.jp/blog/');
 await page.locator('#private-review-back').click();await privateFrame.locator('#nav-a-deep').waitFor();assert.equal(await page.locator('#reader-site-switch').inputValue(),'example.jp/');
 await page.locator('#reader-site-home').click();await privateFrame.locator('#nav-a').waitFor();await privateFrame.locator('#nav-a-article').click();await privateFrame.locator('#nav-a-deep').waitFor();
 await page.locator('#private-review-save').click();await page.waitForFunction(()=>!document.getElementById('private-review-forget').disabled);await page.reload();await privateFrame.locator('#nav-a-deep').waitFor();assert.equal(await page.locator('#private-review-scope').inputValue(),'example.jp/');
 await page.locator('#private-review-focus').click();assert.equal(await page.locator('#reader-page-list').isVisible(),false);assert(await page.locator('#reader-site-switch').isVisible());
 assert.equal(await page.locator('.reader-heading').isVisible(),false,'focus mode hides empty page metadata');
 await privateFrame.locator('#nav-external-image').click();
 assert((await page.locator('#reader-page-notice').textContent()).includes('не ведёт к сохранённой странице'));
 assert(await page.locator('#reader-page-notice').isVisible(),'missing-link feedback stays visible in focus mode');
 assert.equal(await page.locator('#reader-current-title').isVisible(),false,'showing a notice does not reopen page metadata');
 await page.locator('#reader-site-switch').selectOption('other.jp/blog/');await privateFrame.locator('#nav-b').waitFor();assert.equal(await page.locator('#private-review-focus').getAttribute('aria-pressed'),'true');
 assert.equal(await page.locator('.reader-heading').isVisible(),false,'switching pages clears the focus-mode notice');
 await page.locator('#private-review-focus').click();await page.locator('#private-review-forget').click();await page.waitForFunction(()=>document.getElementById('private-review-storage-status').textContent.includes('удалена'));await page.locator('#private-review-close').click();
 assert.equal(unexpected,0);
 // Actual WebCrypto decryption + local key persistence in the real reader.
 const {encryptedFixture}=require('./reader-cloud-fixture.cjs');
 const cloudRows=fixture();
 // Historical CSS can be non-UTF-8; a single asset must not stop opening the archive.
 const cssRow=cloudRows.find(r=>r[0].endsWith('.css'));cssRow[1]=Buffer.concat([Buffer.from(cssRow[1]),Buffer.from([0x81,0x40])]);
 const cloudFixture=encryptedFixture(zip(cloudRows));
 let active=cloudFixture,corrupt=false,cloudRequests=0;
 const {gzipSync}=require('node:zlib');
 let oversize=false,offline=false;
 cloudHttp=(req,res)=>{
   cloudRequests++;const name=new URL(req.url,'http://localhost').pathname.split('/').pop();
   if(offline){res.statusCode=503;res.end();return;}
   if(name==='manifest.json'){res.setHeader('Content-Type','application/json');res.end(JSON.stringify(active.manifest));return;}
   const i=active.manifest.parts.findIndex(p=>p.file===name);
   if(i<0){res.statusCode=404;res.end();return;}
   let bytes=Buffer.from(active.parts[i]);if(corrupt&&i===0)bytes[0]^=1;
   if(oversize&&i===0)bytes=Buffer.concat([bytes,Buffer.from([1])]);
   const encoded=gzipSync(bytes);
   assert(encoded.length>bytes.length,'fixture must reproduce gzip overhead on ciphertext');
   res.setHeader('Content-Type','application/octet-stream');
   res.setHeader('Content-Encoding','gzip');
   res.setHeader('Content-Length',encoded.length);
   res.end(encoded);
 };
 await page.goto(base+'/private-review.html#site='+ '1'.repeat(24));
 await page.locator('#reader-cloud-key').setInputFiles({name:'invalid.pem',mimeType:'application/x-pem-file',buffer:Buffer.from('not a key')});
 await page.waitForFunction(()=>document.getElementById('reader-cloud-status').textContent.includes('Не удалось подключить ключ'));
 assert.equal(cloudRequests,0);
 assert.equal(await page.locator('#reader-cloud-key').isDisabled(),false);
 await page.locator('#reader-cloud-key').setInputFiles({name:'reader.pem',mimeType:'application/x-pem-file',buffer:Buffer.from(cloudFixture.pem)});
 await page.waitForFunction(()=>document.getElementById('reader-cloud-status').textContent.includes('Подключено к GitHub'));
 await privateFrame.locator('#one').waitFor();
 assert.equal(await page.locator('#private-review-language').inputValue(),'');
 assert(await page.locator('#private-review-save').isDisabled());
 assert.equal(cloudRequests,3);
 await require('./reader-cloud-storage.cjs')(page,cloudFixture.manifest);
 await page.reload();await page.waitForFunction(()=>document.getElementById('reader-cloud-status').textContent.includes('Подключено к GitHub'));await privateFrame.locator('#one').waitFor();
 assert.equal(cloudRequests,4);assert((await page.locator('#reader-cloud-status').textContent()).includes('зашифрованного кэша'));
 offline=true;await page.reload();await page.waitForFunction(()=>document.getElementById('reader-cloud-status').textContent.includes('последняя проверенная зашифрованная копия'));await privateFrame.locator('#one').waitFor();assert.equal(cloudRequests,5);
 offline=false;await page.locator('#reader-settings-summary').click();await page.locator('#reader-cloud-refresh').click();
 await page.waitForFunction(()=>document.getElementById('reader-cloud-status').textContent.includes('Уже открыта актуальная версия'));
 assert.equal(cloudRequests,6);
 await page.locator('#reader-settings-summary').click();
 active=encryptedFixture(zip(fixture(),{deflate:false}),cloudFixture.pair);corrupt=true;
 // Hold the valid part's WebCrypto digest until the corrupt part has produced
 // the terminal error. Aborting fetch cannot cancel an already started digest.
 const corruptPrefix=[...active.parts[0].subarray(0,16)];corruptPrefix[0]^=1;
 await page.evaluate(({bad,late})=>{
  const digest=crypto.subtle.digest;let started;const ready=new Promise(resolve=>{started=resolve;});
  crypto.subtle.digest=async function(algorithm,data){
   const bytes=data instanceof ArrayBuffer?new Uint8Array(data):new Uint8Array(data.buffer,data.byteOffset,data.byteLength);
   const matches=prefix=>prefix.every((byte,i)=>bytes[i]===byte),badPart=matches(bad),latePart=matches(late);
   const result=await digest.call(this,algorithm,data);
   if(latePart){await new Promise(resolve=>{window.__releaseLateArchiveDigest=resolve;started();});}
   else if(badPart)await ready;
   return result;
  };
  window.__restoreArchiveDigest=()=>{crypto.subtle.digest=digest;};
 },{bad:corruptPrefix,late:[...active.parts[1].subarray(0,16)]});
 await page.locator('#reader-cloud-refresh').click();
 await page.waitForFunction(()=>document.getElementById('reader-cloud-status').textContent.includes('Текущая копия сохранена'));
 const failedStatus=await page.locator('#reader-cloud-status').textContent();
 await page.evaluate(async()=>{window.__releaseLateArchiveDigest();await new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)));window.__restoreArchiveDigest();});
 assert.equal(await page.locator('#reader-cloud-status').textContent(),failedStatus,'late verified part must not overwrite the terminal download error');
 assert.equal(await page.locator('#reader-cloud-refresh').isDisabled(),false,'a terminal error must permit another attempt');
 await privateFrame.locator('#one').waitFor();
 corrupt=false;oversize=true;await page.locator('#reader-cloud-refresh').click();
 await page.waitForFunction(()=>document.getElementById('reader-cloud-status').textContent.includes('part-000.bin: распакованный ответ превышает допустимый размер'));
 await privateFrame.locator('#one').waitFor();
 oversize=false;await page.locator('#reader-cloud-refresh').click();
 await page.waitForFunction(()=>document.getElementById('reader-cloud-status').textContent.includes('Сборка открыта и проверена'));
 await privateFrame.locator('#one').waitFor();
 await page.locator('#reader-settings-summary').click();await page.locator('#reader-cloud-forget').click();
 await page.waitForFunction(()=>document.getElementById('reader-cloud-status').textContent.includes('Ключ удалён'));
 assert.equal(await page.evaluate(async()=>!!await PandoraReaderCloud.cacheStore('get')),false);
 assert.equal(await page.locator('#reader-workspace').isVisible(),false);
 await page.reload();await page.waitForFunction(()=>document.getElementById('reader-cloud-status').textContent.includes('Подключите личный ключ'));
 assert.equal(await page.locator('#reader-workspace').isVisible(),false);
 assert.equal(unexpected,0);
 // A production-sized synthetic archive exercises 22 HTTP parts and 138 HTML entries.
 // Do not put the owner's key or actual private HTML in CI.
 await page.locator('.reader-manual summary').click();
 await page.locator('#private-review-file').setInputFiles({name:'legacy.zip',mimeType:'application/zip',buffer:zip(fixture())});
 await privateFrame.locator('#one').waitFor();
 await page.locator('#private-review-save').click();
 await page.waitForFunction(()=>!document.getElementById('private-review-forget').disabled);
 const largeRows=fixture(),largeManifest=JSON.parse(largeRows[0][1]),{randomBytes,createHash,generateKeyPairSync}=require('node:crypto');
 for(let i=3;i<=138;i++){
   const path='raw_import/large--fixture/clean/pages/'+String(i).padStart(24,'0')+'.html';
   const translated=i!==138,html='<html lang="'+(translated?'ru':'ja')+'"><body><h1>Fixture '+i+'</h1></body></html>';
   largeRows.push([path,html]);
   largeManifest.pages.push({path,title:'Fixture '+i,scope:'large.example.jp/',status:translated?'translated':'no-compatible-edition',outputSha256:createHash('sha256').update(html).digest('hex')});
 }
 largeRows[0][1]=JSON.stringify(largeManifest);
 largeRows.push(['raw_import/large--fixture/clean/assets/'+'9'.repeat(24)+'.css','/*'+randomBytes(4120000).toString('base64')+'*/']);
 const largeZip=zip(largeRows);
 assert(largeZip.length>4000000&&largeZip.length<4500000);
 active=encryptedFixture(largeZip,cloudFixture.pair,{partCount:22,pages:138,translated:136});cloudRequests=0;
 // Delay a legacy restore that has already started, then explicitly select a key.
 await page.addInitScript(()=>{
   if(!location.pathname.endsWith('/private-review.html'))return;
   const original=IDBFactory.prototype.open,descriptor=Object.getOwnPropertyDescriptor(IDBRequest.prototype,'onsuccess');
   IDBFactory.prototype.open=function(name,...args){
     const req=original.call(this,name,...args);
     if(name==='pandora-private-review-v1'){
       Object.defineProperty(req,'onsuccess',{configurable:true,set(fn){descriptor.set.call(req,event=>{window.__releaseLegacyRestore=()=>fn.call(req,event);});},get(){return descriptor.get.call(req);}});
     }
     return req;
   };
 });
 const wrongKey=generateKeyPairSync('rsa',{modulusLength:3072}).privateKey.export({type:'pkcs8',format:'pem'});
 await page.goto(base+'/private-review.html?race=1#site='+ '1'.repeat(24));
 await page.waitForFunction(()=>typeof window.__releaseLegacyRestore==='function');
 await page.locator('#reader-cloud-key').setInputFiles({name:'wrong.pem',mimeType:'application/x-pem-file',buffer:Buffer.from(wrongKey)});
 await page.waitForFunction(()=>document.getElementById('reader-cloud-status').textContent.includes('Ключ не подходит'));
 assert.equal(cloudRequests,1,'wrong key must fetch only the manifest');
 await page.evaluate(()=>window.__releaseLegacyRestore());
 await page.waitForFunction(()=>!document.getElementById('private-review-restore').disabled);
 assert.equal(await page.locator('#reader-workspace').isVisible(),false,'stale restore must not replace explicit key selection');
 offline=true;
 await page.locator('#reader-cloud-key').setInputFiles({name:'reader.pem',mimeType:'application/x-pem-file',buffer:Buffer.from(active.pem)});
 await page.waitForFunction(()=>document.getElementById('reader-cloud-status').textContent.includes('HTTP 503'));
 assert.equal(await page.locator('#reader-cloud-refresh').isDisabled(),false,'pending key can retry after network failure');
 await page.locator('#reader-cloud-diagnostics summary').click();
 await page.waitForFunction(()=>document.getElementById('reader-cloud-diagnostic-text').value.includes('HTTP 503'));
 const diagnostic=await page.locator('#reader-cloud-diagnostic-text').inputValue();assert(diagnostic.includes('WebCrypto: да')&&diagnostic.includes('HTTP 503')&&!diagnostic.includes('BEGIN PRIVATE KEY'));
 offline=false;await page.locator('#reader-cloud-refresh').click();
 await page.waitForFunction(()=>document.getElementById('reader-cloud-status').textContent.includes('136 / 138 русских HTML'));
 await privateFrame.locator('#one').waitFor();
 assert.equal(cloudRequests,25,'wrong-key manifest, failed manifest, then retry with manifest plus 22 verified parts');
 await page.locator('#reader-all-sites').click();assert(await page.locator('#reader-page-list').isVisible());
 await page.locator('#reader-filters').evaluate(e=>e.open=true);
 await page.locator('#private-review-language').selectOption('');
 assert.equal(await page.locator('#private-review-page option').count(),138);
 assert.equal(await page.locator('#reader-page-list button').count(),138);
 assert.equal(await page.locator('#reader-settings').evaluate(e=>e.open),false);assert.equal(await page.locator('#reader-connection-state').textContent(),'Предыдущая сборка');
 await page.locator('#reader-settings-summary').click();await page.locator('#reader-save-position').check();await page.locator('#reader-settings-summary').click();
 await page.locator('#reader-page-list button').filter({hasText:'Fixture 138'}).click();await privateFrame.getByText('Fixture 138',{exact:true}).waitFor();
 assert((await page.locator('#reader-page-list button[aria-current=page]').textContent()).includes('JP'));
 await page.locator('#reader-favorite').click();assert.equal(await page.locator('#reader-favorite').getAttribute('aria-pressed'),'true');
 await page.locator('#reader-favorites-only').check();assert.equal(await page.locator('#reader-page-list button').count(),1);
 await page.locator('#reader-favorites-only').uncheck();assert.equal(await page.locator('#reader-page-list button').count(),138);
 await page.locator('#reader-display-menu summary').click();
 await page.locator('#reader-zoom').selectOption('125');assert.equal(await privateFrame.locator('html').evaluate(e=>e.style.zoom),'1.25');
 await page.locator('#reader-zoom').selectOption('100');
 await page.locator('#reader-reading-style').check();assert.equal(await privateFrame.locator('html').getAttribute('data-reader-readable'),'true');
 await page.locator('#reader-reading-style').uncheck();assert.equal(await privateFrame.locator('html').getAttribute('data-reader-readable'),null);
 await page.locator('#reader-sidebar-width').fill('360');assert.equal(await page.locator('#reader-workspace').evaluate(e=>e.style.getPropertyValue('--reader-sidebar-width')),'360px');
 await page.locator('#reader-display-menu summary').click();
 await page.locator('#private-review-search').fill('Fixture 137');assert.equal(await page.locator('#reader-page-list button').count(),1);
 await page.locator('#reader-clear-filters').click();assert.equal(await page.locator('#reader-page-list button').count(),138);
 await page.locator('#private-review-focus').click();assert.equal(await page.locator('#reader-page-list').isVisible(),false);await page.locator('#private-review-focus').click();assert.equal(await page.locator('#reader-page-list').isVisible(),true);
 await page.locator('#reader-filters').evaluate(e=>e.open=false);
 const selectedInView=await page.locator('#reader-page-list button[aria-current=page]').evaluate(e=>{const a=e.getBoundingClientRect(),b=e.closest('#reader-page-list').getBoundingClientRect();return a.top>=b.top-1&&a.bottom<=b.bottom+1});assert(selectedInView,'active page must stay visible');
 const screenshotDir=process.env.READER_VISUAL_DIR;
 const bounds=await page.locator('#private-review-frame').boundingBox();assert(bounds.y+bounds.height<=768+2,'reading frame must fit viewport');assert(bounds.height>350);
 if(screenshotDir){await fs.mkdir(screenshotDir,{recursive:true});await page.screenshot({path:path.join(screenshotDir,'reader-desktop-fixture.png')});}
 await page.locator('#reader-sidebar-toggle').click();assert.equal(await page.locator('#reader-page-list').isVisible(),false);
 await page.setViewportSize({width:390,height:844});await page.locator('#reader-page-list').waitFor({state:'hidden',timeout:5000});assert.equal(await page.locator('#reader-sidebar-toggle').getAttribute('aria-expanded'),'false');assert(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth+1));assert.equal(await page.locator('#reader-page-list').isVisible(),false);assert(await page.locator('#reader-site-switch').isVisible());
 // The persistent source address takes one extra row; retain a majority of the
 // viewport for reading instead of the earlier fixed 500px budget.
 const mobileBounds=await page.locator('#private-review-frame').boundingBox();assert(mobileBounds.y+mobileBounds.height<=846);assert(mobileBounds.height>=page.viewportSize().height*.55,'mobile reading area should occupy at least 55% of the viewport');assert(await page.locator('#reader-site-origin').isVisible(),'the source address must stay visible on mobile');
 if(screenshotDir)await page.screenshot({path:path.join(screenshotDir,'reader-mobile-fixture.png')});
 await page.locator('#reader-sidebar-toggle').click();assert(await page.locator('#reader-page-list').isVisible());await page.locator('#reader-page-list button').filter({hasText:'Fixture 138'}).click();await privateFrame.getByText('Fixture 138',{exact:true}).waitFor();assert.equal(await page.locator('#reader-page-list').isVisible(),false);
 await page.setViewportSize({width:1366,height:768});assert.equal(await page.locator('#reader-page-list').isVisible(),false,'resizing to desktop must preserve the closed sidebar');
 await page.locator('#reader-settings-summary').click();await page.locator('#reader-cloud-forget').click();
 await page.waitForFunction(()=>document.getElementById('reader-cloud-status').textContent.includes('Ключ удалён'));
 assert.equal(await page.evaluate(()=>localStorage.getItem('pandora-reader-preferences-v1')),null);
 cloudHttp=null;
 await page.goto(base+'/index.html');
 if(process.env.READER_VISUAL_DIR){await page.screenshot({path:path.join(process.env.READER_VISUAL_DIR,'library-desktop.png')});await page.setViewportSize({width:390,height:844});await page.screenshot({path:path.join(process.env.READER_VISUAL_DIR,'library-mobile.png')});await page.setViewportSize({width:1366,height:768});}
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
 await require('./reader-browser-history.cjs')(browser,base);
 await require('./reader-interactions.cjs')(browser,base);
 await require('./reader-pagination.cjs')(browser,base);
 await require('./reader-official-news-browser.cjs')(browser,base);
 await require('./reader-origin-address.cjs')(browser,base);
 await require('./reader-official-tab-fit.cjs')(browser,base);
 await require('./reader-official-typography.cjs')(browser,base);
 await require('./reader-official-widget.cjs')(browser,base);
 await require('./reader-official-body-typo.cjs')(browser,base);
 await require('./reader-official-front-typo.cjs')(browser,base);
 await require('./reader-official-wide-table.cjs')(browser,base);
 await require('./reader-official-beginner.cjs')(browser,base);
 await require('./reader-image-input.cjs')(browser,base);
 await require('./reader-linked-preview.cjs')(browser,base);
 assert.deepEqual(errors,[]);console.log('Browser smoke: filters, compact navigation, historical layout controls, opt-in media, mobile layout and major routes passed');
 }finally{if(browser)await browser.close();await new Promise(r=>server.close(r))}
})().catch(e=>{console.error(e);process.exitCode=1});
