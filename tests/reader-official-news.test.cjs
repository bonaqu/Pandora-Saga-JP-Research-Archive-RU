'use strict';
const assert=require('node:assert/strict');
const {test}=require('node:test');
const {officialNewsRoute,officialNewsDate,officialNewsTimeline,officialNewsNeighbors,compareArchiveDates,officialPaginationNumber,officialSectionName}=require('../site/private-review.js');
const article=(id,date,capture='20200223082515',suffix='http',extra={})=>({scope:'pandorasaga.com/',url:suffix+'://pandorasaga.com/top/information_detail.action?id='+id,path:id+'-'+suffix,newsPublicationDate:date,capture,status:'translated',displayTitle:'News '+id,...extra});
const list=query=>({scope:'pandorasaga.com/',url:'http://pandorasaga.com/top/information_past.action'+query});
test('only explicit trailing article dates are accepted, not update or snapshot dates',()=>{
 const cap='20200223082515';
 for(const [heading,date] of [['Изменения 【09.08.2018】 [18-03-21]','2018-03-21'],['Новые вещи [25.04.2013]','2013-04-25'],['Событие [08-02-29]','2008-02-29'],['[2018-07-05]','2018-07-05']])assert.equal(officialNewsDate(heading,cap),date);
 for(const heading of ['[18-02-30]','[20-02-24]','[21-01-01]','Обновлено [18-07-05] продолжение','[99-12-01]','[08-13-01]','Без даты','【2018-07-05】'])assert.equal(officialNewsDate(heading,cap),'');
 assert.equal(officialNewsDate('[18-07-05]','bad'),'');
});
test('public news routes and retained category pagination',()=>{
 for(const q of ['','?code=NEWS,EVENT,UPDATE','?page=2','?code=BACKYARD&page=2','?page=1&code=NEWS'])assert.equal(officialNewsRoute(list(q)).kind,'list');
 for(const q of ['?code=SECRET','?code=NEWS&token=x','?code=NEWS,NEWS','?page=0','?page=1&page=2','?code=NEWS%2CEVENT','?code=NEWS#x','?code=NEWS&','?&&','?code=NEWS&&page=2','?code=NEWS=EVENT'])assert.equal(officialNewsRoute(list(q)),null);
 assert.equal(officialPaginationNumber(list('?code=NEWS'),list('?page=2&code=NEWS')),'2');
 assert.equal(officialPaginationNumber(list('?code=NEWS'),list('?page=2&code=EVENT')),'');
 assert.equal(officialPaginationNumber(list('?code=NEWS'),list('?page=2&code=NEWS&token=secret')),'');
 assert.equal(officialNewsRoute({...article('1','2010-01-01'),url:'https://pandorasaga.com.evil.example/top/information_detail.action?id=1'}),null);
 assert.equal(officialNewsRoute({...article('1','2010-01-01'),scope:'fan.example/'}),null);
});
test('timeline uses dates, groups schemes, keeps editions, rejects ambiguous dates',()=>{
 const a=article('90','2008-05-01','20130501120000'),b=article('10','2010-01-01','20101127120000'),b2=article('10','2010-01-01','20130501120000','https'),c=article('5','2018-01-01');
 const unknown=article('99',''),x=article('8','2009-01-01'),x2=article('8','2010-01-01','20200223082515','https');
 const timeline=officialNewsTimeline([c,x,a,b,unknown,b2,x2,list('?page=2')]);
 assert.deepEqual(timeline.ordered.map(r=>r.id),['90','10','5']);
 assert.equal(timeline.byId.size,5);assert.equal(timeline.byId.get('10').length,2);
 assert.equal(timeline.ordered[1].page,b2);
 assert.equal(officialNewsNeighbors(timeline,b).older.page,a);
 assert.equal(officialNewsNeighbors(timeline,b).newer.page,c);
 assert.equal(officialNewsNeighbors(timeline,x),null);
 assert.equal(officialNewsNeighbors(timeline,a).older,null);
 assert.equal(officialNewsNeighbors(timeline,c).newer,null);
 assert.deepEqual([a,b,c,unknown].sort((a,b)=>compareArchiveDates(a,b)).map(p=>p.path),[c.path,b.path,a.path,unknown.path]);
 assert.deepEqual([a,b,c,unknown].sort((a,b)=>compareArchiveDates(a,b,false)).map(p=>p.path),[a.path,b.path,c.path,unknown.path]);
});
test('late official sections are classified by actual route',()=>{
 for(const [path,name] of [['/game_data/game_data_2_04.html','Игровые данные'],['/sp/equipment/index.html','Игровые данные'],['/sp/event/index.html','События'],['/start_guide/start_guide_2_01.html','Руководство новичка'],['/top/information_past.action?page=2','Новости']])assert.equal(officialSectionName({scope:'pandorasaga.com/',url:'http://pandorasaga.com'+path}),name);
});
