const test=require('node:test');
const assert=require('node:assert/strict');
const {officialAstiaPresentation,officialAstiaHome}=require('../site/private-review.js');
const page={scope:'pandorasaga.com/',status:'translated',url:'http://pandorasaga.com/sp/astia/',capture:'20130523143638',sourceNodes:84,path:'raw_import/pandorasaga.com--3a38b18f/clean/pages/07b98d1b441bfb49dfe68510.html'};
test('only the retained Astia document with both missing stylesheets gets an explicit reconstruction',()=>{
 const p=officialAstiaPresentation(page,2);assert.equal(p.kind,'editorial-layout-reconstruction');assert.match(p.note,/в проверенных архивных снимках/);
 for(const patch of [{scope:'other.example/'},{url:'http://pandorasaga.com/sp/astia/?x=1'},{capture:'20130523143639'},{sourceNodes:85},{status:'untranslated'},{path:'raw_import/other.html'}])assert.equal(officialAstiaPresentation({...page,...patch},2),null);
 for(const count of [0,1,3,'2',undefined])assert.equal(officialAstiaPresentation(page,count),null);
});
test('a later recovered stylesheet disables the fallback rather than competing with original CSS',()=>{
 assert.equal(officialAstiaPresentation(page,1),null);assert.equal(officialAstiaPresentation(page,0),null);
});
test('archive homepage action selects only the verified 2013 official homepage',()=>{
 const home={scope:'pandorasaga.com/',status:'translated',url:'http://pandorasaga.com/index.action',capture:'20130501093209',path:'raw_import/pandorasaga.com--3a38b18f/clean/pages/e6a4cbbdffa35cd4be622dbb.html'};
 const earlier={...home,capture:'20101127142237',url:'https://pandorasaga.com/index.action'};
 assert.equal(officialAstiaHome(new Map([['earlier',earlier],['home',home]])),home);
 for(const patch of [{scope:'other.example/'},{url:'http://pandorasaga.com/index.action?mid='},{capture:'20130501093210'},{status:'untranslated'},{path:'raw_import/unrelated.html'}])assert.equal(officialAstiaHome(new Map([['p',{...home,...patch}]])),null);
 assert.equal(officialAstiaHome(new Map()),null);
});
