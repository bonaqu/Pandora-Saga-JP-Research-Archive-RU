/* Prefer full-page local reader when the opted-in browser extension is present. */
'use strict';
(function(){
 function ready(){
  if(document.documentElement.dataset.psReader!=='installed')return;
  for(const a of document.querySelectorAll('a[href^="https://translate.yandex.ru/translate?"]')){
   if(a.dataset.psSwitched==='1')continue;
   let src;try{src=new URL(a.href).searchParams.get('url')}catch{continue}
   if(!src)continue;
   let u;try{u=new URL(src)}catch{continue}
   if(u.protocol!=='https:'||u.hostname!=='web.archive.org'||!/^\/web\/\d{8,14}[a-z_]*\/https?:\/\//i.test(u.pathname))continue;
   u.hash='psru=1';a.href=u.href;a.dataset.psSwitched='1';
   a.textContent='Открыть исходную страницу в русском читателе';
   a.title='Требуется установленное расширение; при отсутствии локальной модели включите перевод браузера';
  }
 }
 document.addEventListener('DOMContentLoaded',ready);
 window.addEventListener('ps-reader-ready',ready);
 ready();
})();
