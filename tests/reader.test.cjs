const test=require('node:test'),assert=require('node:assert/strict'),C=require('../reader-extension/core.js');
const dict={'マルチショット':'Пятикратный выстрел','ショット':'Выстрел','スナイパー':'Стрелок','a+b':'X'};
test('longest first and escaped regular expression',()=>{const r=C.compile(dict);assert.equal(C.replace('スナイパーのマルチショット a+b',dict,r),'СтрелокのПятикратный выстрел X');assert.equal(C.replace('aaab',dict,r),'aaab')});
test('translation protects exact names',async()=>{const r=C.compile(dict),calls=[];const v=await C.translate('スナイパーのマルチショットを使う',dict,r,{translate:async t=>{calls.push(t);return '['+t+']'}});assert.equal(v,'Стрелок[の]Пятикратный выстрел[を使う]');assert.deepEqual(calls,['の','を使う'])});
test('empty dictionary and non-Japanese',()=>{assert.equal(C.replace('abc',{},C.compile({})),'abc');assert.equal(C.japanese('русский'),false)});
