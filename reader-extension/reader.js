/* Active-tab reader: only modifies visible text on explicit action. */
(function(){
'use strict';
const old=document.getElementById('ps-jp-reader-panel');
if(old){old.hidden=false;return}
const C=globalThis.PSReaderCore,D=globalThis.PSReaderTerms;
if(!C||!D||!document.body)return;
const re=C.compile(D),original=new Map(),written=new Map();
const host=document.createElement('div');host.id='ps-jp-reader-panel';
host.style.cssText='all:initial;position:fixed;right:16px;bottom:16px;z-index:2147483647;max-width:calc(100vw - 32px);';
const shadow=host.attachShadow({mode:'closed'});
const style=document.createElement('style');style.textContent=':host{font:14px/1.5 system-ui,sans-serif;color:#eef2f6}section{width:320px;max-width:calc(100vw - 56px);background:#17202b;border:1px solid #72859b;border-radius:12px;padding:14px;box-shadow:0 6px 24px #0008}h2{font-size:16px;margin:0 0 8px}p{margin:8px 0}button{font:inherit;background:#26384d;color:white;border:1px solid #7d91a6;border-radius:6px;padding:7px;cursor:pointer;margin:3px}button:disabled{opacity:.5;cursor:default}progress{width:100%}small{display:block;color:#bbc8d5}';
shadow.append(style);
const panel=document.createElement('section');shadow.append(panel);document.body.append(host);
const title=document.createElement('h2');title.textContent='Pandora Saga · JP → RU';panel.append(title);
const intro=document.createElement('small');intro.textContent='Словарь: '+Object.keys(D).length+' проверенных названий. Обработка выполняется только по нажатию. Разметка и медиа не заменяются.';panel.append(intro);
const status=document.createElement('p');status.setAttribute('role','status');status.textContent='Выберите действие.';panel.append(status);
const progress=document.createElement('progress');progress.hidden=true;panel.append(progress);
let busy=false,cancel=false,engine=null;
function button(label,fn){const b=document.createElement('button');b.type='button';b.textContent=label;b.addEventListener('click',fn);panel.append(b);return b}
function nodes(){
  const out=[],walker=document.createTreeWalker(document.body,NodeFilter.SHOW_TEXT,{acceptNode(n){
    const p=n.parentElement;if(!p||!C.japanese(n.nodeValue||'')||p.closest('script,style,noscript,textarea,input,select,option,button,form,pre,code,[contenteditable],[hidden],#wm-ipp-base,#ps-jp-reader-panel'))return NodeFilter.FILTER_REJECT;
    if(!p.getClientRects().length||getComputedStyle(p).visibility==='hidden')return NodeFilter.FILTER_REJECT;
    return NodeFilter.FILTER_ACCEPT;
  }});
  while(walker.nextNode()&&out.length<10000)out.push(walker.currentNode);
  return out;
}
function save(n,value){if(!original.has(n))original.set(n,n.nodeValue);n.nodeValue=value;written.set(n,value)}
const preview=button('Проверить страницу',()=>{const ns=nodes();let count=0;for(const n of ns)count+=C.parts(n.nodeValue,D,re).filter(p=>p.term).length;status.textContent='Японских текстовых блоков: '+ns.length+'. Совпадений словаря: '+count+'.'});
const glossary=button('Игровые названия',()=>{let n=0;for(const node of nodes()){const value=C.replace(node.nodeValue,D,re);if(value!==node.nodeValue){save(node,value);n++}}status.textContent='Заменено текстовых блоков: '+n+'. Остальной текст можно перевести встроенным переводчиком браузера.';});
const translate=button('Перевести локально',async()=>{
 if(busy)return;
 if(typeof globalThis.Translator?.create!=='function'){status.textContent='Локальный Translator API недоступен. Используйте «Игровые названия», затем встроенный перевод страницы браузера.';return}
 busy=true;cancel=false;toggle();progress.hidden=false;
 let done=0,failed=0;
 try{
   status.textContent='Проверка/загрузка языковой модели Chrome…';
   if(!engine)engine=await globalThis.Translator.create({sourceLanguage:'ja',targetLanguage:'ru',monitor(m){m.addEventListener('downloadprogress',e=>{status.textContent='Загрузка модели: '+Math.round(e.loaded*100)+'%';})}});
   const ns=[...new Set([...nodes(),...original.keys()].filter(n=>n.isConnected&&C.japanese(original.get(n)||n.nodeValue||'')))];progress.max=Math.max(1,ns.length);progress.value=0;
   for(const node of ns){
     if(cancel)break;
     if(!node.isConnected)continue;
     const before=original.get(node)??node.nodeValue;
     if(written.has(node)&&node.nodeValue!==written.get(node)){failed++;continue}
     try{const value=await C.translate(before,D,re,engine);if(node.isConnected&&(node.nodeValue===before||node.nodeValue===written.get(node)))save(node,value);else failed++}catch{failed++}
     done++;progress.value=done;status.textContent='Обработано '+done+' / '+ns.length+'; ошибок '+failed;
   }
   status.textContent=(cancel?'Остановлено. ':'Готово. ')+'Обработано '+done+' из '+ns.length+', ошибок '+failed+'. Машинный перевод требует проверки.';
 }catch(e){status.textContent='Локальный перевод недоступен: '+String(e?.message||e).slice(0,140)+'. Можно применить словарь и перевод браузера.'}
 finally{busy=false;progress.hidden=true;toggle()}
});
const stop=button('Стоп',()=>{cancel=true});
const undo=button('Вернуть оригинал',()=>{let n=0;for(const [node,value] of original){if(node.isConnected&&node.nodeValue===written.get(node)){node.nodeValue=value;n++}}original.clear();written.clear();status.textContent='Восстановлено блоков: '+n+'. Для полного сброса можно обновить страницу.'});
const close=button('Скрыть',()=>{host.hidden=true});
function toggle(){preview.disabled=glossary.disabled=translate.disabled=undo.disabled=busy;stop.disabled=!busy}
toggle();
if(location.hash==='#psru=1'){
 if(typeof globalThis.Translator?.create==='function')translate.click();
 else{
  glossary.click();
  status.textContent='Игровые названия подставлены. Локальная модель японский → русский недоступна: включите встроенный перевод страницы браузера.';
 }
}
})();
