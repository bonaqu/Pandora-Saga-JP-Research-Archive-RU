'use strict';
(() => {
 const search=document.getElementById('archive-catalog-search'),scope=document.getElementById('archive-catalog-scope'),language=document.getElementById('archive-catalog-language'),section=document.getElementById('archive-catalog-section'),count=document.getElementById('archive-catalog-count');
 const rows=[...document.querySelectorAll('#archive-catalog-list .archive-catalog-entry')];
 const norm=s=>s.normalize('NFC').replace(/\s+/g,' ').trim().toLowerCase();
 function filter(){const q=norm(search.value);let n=0;for(const row of rows){const match=(!scope.value||row.dataset.scope===scope.value)&&(!language.value||row.dataset.language===language.value)&&(!section.value||row.dataset.section===section.value)&&(!q||norm(row.textContent).includes(q));row.hidden=!match;if(match)n++;}count.textContent='Найдено: '+n+' из '+rows.length;}
 search.addEventListener('input',filter);scope.addEventListener('change',filter);language.addEventListener('change',filter);section.addEventListener('change',filter);filter();
})();
