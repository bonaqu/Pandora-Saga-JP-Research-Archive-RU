'use strict';
for(const button of document.querySelectorAll('.load-media'))button.addEventListener('click',()=>{
 const slot=button.parentElement.querySelector('.media-slot');
 if(slot.querySelector('img')){slot.replaceChildren();button.textContent='Показать оригинал';return}
 let u;try{u=new URL(button.dataset.src)}catch{return}
 if(u.protocol!=='https:'||u.hostname!=='web.archive.org'||!/^\/web\/\d{14}id_\/https?:\/\/(?:www\.)?pandorasaga\.com(?::80)?\//i.test(u.pathname))return;
 const img=new Image();img.alt=button.dataset.label;img.referrerPolicy='no-referrer';img.decoding='async';img.hidden=true;
 const status=document.createElement('p');status.textContent='Загружается архивный файл…';slot.replaceChildren(status,img);button.textContent='Скрыть оригинал';
 img.addEventListener('load',()=>{if(!img.isConnected)return;img.hidden=false;status.textContent='Оригинал загружен из Wayback.'},{once:true});
 img.addEventListener('error',()=>{if(!img.isConnected)return;img.remove();status.textContent='Файл не загрузился. Откройте архивную ссылку отдельно.';button.textContent='Повторить'},{once:true});
 img.src=u.href;
});
