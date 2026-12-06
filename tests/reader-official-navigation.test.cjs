'use strict';
const assert=require('node:assert/strict');
const {test}=require('node:test');
const {officialNavigationNote}=require('../site/private-review.js');
test('official scheme substitutions show both exact addresses and the retained capture',()=>{
 const from={scope:'pandorasaga.com/',url:'http://pandorasaga.com/index.action'};
 const to={scope:from.scope,url:'https://pandorasaga.com/gamedata/gamedata4_1.html',capture:'20101127123456'};
 const marker={kind:'opposite-scheme',requested:'http://pandorasaga.com/gamedata/gamedata4_1.html',destination:to.url,capture:to.capture};
 const note=officialNavigationNote(from,to,marker);
 assert(note.includes(marker.requested));assert(note.includes(to.url));assert(note.includes('27.11.2010'));
 for(const change of [{kind:'unverified'},{destination:from.url},{requested:to.url},{requested:'http://pandorasaga.com/gamedata/gamedata4_2.html'},
  {requested:marker.requested+'?x=1'},{requested:marker.requested+'#part'},{capture:'20130501000000'},{capture:'yesterday'},
  {requested:'http://user:pass@pandorasaga.com/gamedata/gamedata4_1.html'},{destination:'https://pandorasaga.com.evil.example/gamedata/gamedata4_1.html'}])
  assert.equal(officialNavigationNote(from,to,{...marker,...change}), '');
 for(const change of [{scope:'other.example/'},{url:'http://other.example/'},{url:'http://pandorasaga.com:8443/index.action'},{url:'http://user:pass@pandorasaga.com/index.action'}])
  assert.equal(officialNavigationNote({...from,...change},to,marker),'');
 assert.equal(officialNavigationNote(from,{...to,scope:'other.example/'},marker),'');
 assert.equal(officialNavigationNote(from,undefined,marker),'');
 assert.equal(officialNavigationNote(from,to,undefined),'');
});
