'use strict';
const assert=require('node:assert/strict');
const {createHash}=require('node:crypto');
const {zip}=require('./private-review.test.cjs');

// Synthetic material only: no archived pages, keys or source requests.
module.exports=async function readerOfficialNews(browser,base){
 const context=await browser.newContext({viewport:{width:1366,height:768},serviceWorkers:'block'});
 const errors=[];let external=0;
 try{
  await context.route('**/*',route=>{if(new URL(route.request().url()).origin!==base){external++;return route.abort();}return route.continue();});
  const page=await context.newPage();page.on('pageerror',e=>errors.push(String(e)));
  const ids=['a','b','c','d','e','f'].map(s=>s.repeat(24));
  const paths=ids.map(id=>'raw_import/pandorasaga.com--fixture/clean/pages/'+id+'.html');
  const root='http://pandorasaga.com/top/';
  const urls=[root+'information_detail.action?id=90',root+'information_detail.action?id=10',root.replace('http:','https:')+'information_detail.action?id=10',root+'information_detail.action?id=5',root+'information_detail.action?id=99',root+'information_past.action?code=NEWS'];
  const captures=['20200223082515','20101127120000','20130501120000','20200223082515','20200223082515','20200223082515'];
  const headings=['Первая [08-05-01]','Средняя [10-01-01]','Средняя редакция [01.01.2010]','Последняя [18-01-01]','Неизвестная [20-02-31]','Список новостей'];
  const html=headings.map((h,i)=>'<!doctype html><html><body><h1 id="fixture-'+ids[i]+'">Синтетический материал</h1><table class="topics_title"><tr><td class="text">'+h+'</td></tr></table></body></html>');
  const manifest={version:1,status:'private-review-only',pages:paths.map((path,i)=>({path,scope:'pandorasaga.com/',url:urls[i],capture:captures[i],title:headings[i],status:'translated',visual:{placeholderImages:0,emptyCssReferences:0},outputSha256:createHash('sha256').update(html[i]).digest('hex')}))};
  const bytes=zip([['review-manifest.json',JSON.stringify(manifest)],...paths.map((path,i)=>[path,html[i]])]);
  await page.goto(base+'/private-review.html#page='+ids[1]);
  await page.locator('.reader-manual summary').click();
  await page.locator('#private-review-file').setInputFiles({name:'synthetic-news.zip',mimeType:'application/zip',buffer:bytes});
  const frame=page.frameLocator('#private-review-frame');
  const show=async i=>frame.locator('#fixture-'+ids[i]).waitFor({state:'attached'});
  await show(1);
  await page.locator('#reader-settings').evaluate(e=>e.open=false);
  const nav=page.locator('#reader-news-nav'),date=page.locator('#reader-news-date');
  const older=page.locator('#reader-news-older'),newer=page.locator('#reader-news-newer'),editions=page.locator('#reader-news-editions');
  assert(await nav.isVisible());
  assert((await date.textContent()).includes('01.01.2010'));
  assert((await date.textContent()).includes('2 из 3'));
  assert.equal(await editions.locator('option').count(),2);
  assert.equal(await editions.inputValue(),paths[1]);
  await editions.selectOption(paths[2]);await show(2);
  await older.click();await show(0);
  assert(await older.isDisabled());
  assert((await date.textContent()).includes('01.05.2008'));
  await newer.click();await show(2);
  await newer.click();await show(3);
  assert(await newer.isDisabled());
  assert((await date.textContent()).includes('01.01.2018'));
  await page.locator('#reader-news-all').click();
  assert.equal(await page.locator('#reader-page-list button[data-page]').count(),5);
  const rows=await page.locator('#reader-page-list button[data-page]').evaluateAll(nodes=>nodes.map(n=>n.dataset.page));
  assert.equal(rows[0],paths[3]);assert.equal(rows.at(-1),paths[4]);
  await page.locator('#reader-page-list button[data-page]').filter({hasText:'Неизвестная'}).click();await show(4);
  assert((await date.textContent()).includes('не подтверждена'));
  assert(await older.isDisabled());assert(await newer.isDisabled());
  await page.locator('#reader-filters').evaluate(e=>e.open=true);
  await page.locator('#reader-clear-filters').click();
  await page.locator('#reader-page-list button[data-page]').filter({hasText:'Список новостей'}).click();await show(5);
  assert((await date.textContent()).includes('Сохранено новостей: 4'));
  assert(!(await older.isVisible()));assert(!(await newer.isVisible()));
  assert.equal(external,0);
  assert.deepEqual(errors,[]);
 }finally{await context.close();}
};
