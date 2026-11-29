const test=require('node:test'),assert=require('node:assert/strict'),C=require('../reader-extension/core.js');
const dict={'マルチショット':'Пятикратный выстрел','ショット':'Выстрел','スナイパー':'Стрелок','a+b':'X'};
test('longest first and escaped regular expression',()=>{const r=C.compile(dict);assert.equal(C.replace('スナイパーのマルチショット a+b',dict,r),'СтрелокのПятикратный выстрел X');assert.equal(C.replace('aaab',dict,r),'aaab')});
test('translation protects exact names',async()=>{const r=C.compile(dict),calls=[];const v=await C.translate('スナイパーのマルチショットを使う',dict,r,{translate:async t=>{calls.push(t);return '['+t+']'}});assert.equal(v,'[СтрелокのПятикратный выстрелを使う]');assert.equal(calls.length,1)});
test('empty dictionary and non-Japanese',()=>{assert.equal(C.replace('abc',{},C.compile({})),'abc');assert.equal(C.japanese('русский'),false)});

test('fallback when model drops markers',async()=>{const r=C.compile(dict),calls=[];const v=await C.translate('スナイパーのマルチショットを使う',dict,r,{translate:async t=>{calls.push(t);return t.includes('PSGAMETERM')?'lost':'['+t+']'}});assert.equal(v,'Стрелок[の]Пятикратный выстрел[を使う]');assert.equal(calls.length,3)});
test('fallback on duplicate markers',async()=>{const r=C.compile(dict);const v=await C.translate('スナイパーを使う',dict,r,{translate:async t=>t.includes('PSGAMETERM')?t+t:'использовать'});assert.equal(v,'Стрелокиспользовать')});
test('whole sentence retains whitespace and terms',async()=>{const r=C.compile(dict);const v=await C.translate('  スナイパーのマルチショットを使う  ',dict,r,{translate:async t=>t.replace('の',' использует ').replace('を使う','')});assert.equal(v,'  Стрелок использует Пятикратный выстрел  ')});
test('term-only text does not invoke model',async()=>{const r=C.compile(dict);assert.equal(await C.translate('マルチショット',dict,r,{translate:async()=>{throw Error('must not call')}}),'Пятикратный выстрел')});
