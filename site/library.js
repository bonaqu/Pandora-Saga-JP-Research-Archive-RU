'use strict';
const q=document.getElementById('siteq'),tiles=[...document.querySelectorAll('.site-tile')],groups=[...document.querySelectorAll('.site-group')],category=document.getElementById('sitegroup'),availability=document.getElementById('siteavailability');
const norm=s=>s.normalize('NFKC').toLowerCase();
function filter(){let n=0;for(const t of tiles){let read=Number(t.dataset.read||0),cap=Number(t.dataset.captures||0),a=availability?.value||'';t.hidden=!(norm(t.dataset.search||'').includes(norm(q.value.trim()))&&(!category?.value||t.dataset.group===category.value)&&(!a||(a==='read'&&read>0)||(a==='capture'&&cap>0)||(a==='pending'&&!read&&!cap)));if(!t.hidden)n++}for(const g of groups)g.hidden=![...g.querySelectorAll('.site-tile')].some(t=>!t.hidden);document.getElementById('sitecount').textContent='Показано '+n+' из '+tiles.length+' разделов'}
for(const el of [q,category,availability])el?.addEventListener('input',filter);filter();
