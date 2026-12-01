'use strict';const menus=[...document.querySelectorAll('.nav-menu')];for(const m of menus)m.addEventListener('toggle',()=>{if(m.open)for(const other of menus)if(other!==m)other.open=false});document.addEventListener('click',e=>{for(const m of menus)if(!m.contains(e.target)||e.target.closest?.('.site-menu-entry'))m.open=false});document.addEventListener('keydown',e=>{if(e.key==='Escape')for(const m of menus)if(m.open){m.open=false;m.querySelector('summary').focus()}});

// A local edition's shareable section link targets only a safe fragment, never a remote URL.
const frame=document.querySelector('iframe.local-edition');function section(){if(frame&&/^#[a-zA-Z0-9_-]+$/.test(location.hash)){try{const u=new URL(frame.getAttribute('src'),location.href);u.hash=location.hash;if(frame.src!==u.href)frame.src=u.href}catch{}}}section();window.addEventListener('hashchange',section);

const siteChooser=document.getElementById('site-chooser'),siteSearch=document.getElementById('site-chooser-search'),siteCount=document.getElementById('site-chooser-count');
if(siteChooser&&siteSearch&&siteCount){
  const groups=[...siteChooser.querySelectorAll('.site-menu-group')],norm=s=>String(s).normalize('NFC').trim().toLowerCase();
  function filterSites(){
    const terms=norm(siteSearch.value).split(/\s+/).filter(Boolean);let count=0;
    for(const group of groups){let found=0;for(const link of group.querySelectorAll('.site-menu-entry')){
      const hay=norm(group.querySelector('h2').textContent+' '+link.textContent);
      link.hidden=!terms.every(t=>hay.includes(t));if(!link.hidden){found++;count++;}
    }group.hidden=!found;}
    siteCount.textContent=count?'Найдено: '+count:'Ничего не найдено';
  }
  siteSearch.addEventListener('input',filterSites);
  siteChooser.addEventListener('toggle',()=>{if(!siteChooser.open){siteSearch.value='';filterSites();}});
  siteSearch.addEventListener('keydown',e=>{if(e.key==='ArrowDown'){const link=siteChooser.querySelector('.site-menu-group:not([hidden]) .site-menu-entry:not([hidden])');if(link){e.preventDefault();link.focus();}}});
  filterSites();
}

const directory=document.getElementById('reader-directory');
if(directory){
 const q=document.getElementById('reader-directory-search'),category=document.getElementById('reader-directory-group'),count=document.getElementById('reader-directory-count'),empty=document.getElementById('reader-directory-empty');
 const sites=document.getElementById('reader-directory-sites'),pages=document.getElementById('reader-directory-pages'),sitesView=document.getElementById('reader-directory-sites-view'),pagesView=document.getElementById('reader-directory-pages-view'),label=document.getElementById('reader-directory-search-label');
 const groups=[...directory.querySelectorAll('.reader-directory-group,.reader-directory-page-group')],norm=s=>String(s).normalize('NFC').toLowerCase().trim();
 let mode='sites';
 function filterDirectory(){
  const terms=norm(q.value).split(/\s+/).filter(Boolean);let total=0;
  for(const g of groups){let found=0;const isPage=g.classList.contains('reader-directory-page-group');if(isPage!==(mode==='pages'))continue;
   for(const link of g.querySelectorAll('.reader-directory-item,.reader-directory-page')){
    link.hidden=!!category.value&&category.value!==g.dataset.group||!terms.every(t=>norm(link.dataset.search+' '+g.querySelector('h3').textContent).includes(t));
    if(!link.hidden){found++;total++;}
   }g.hidden=!found;
  }
  count.textContent='Найдено: '+total;empty.hidden=total>0;
 }
 function switchMode(next){mode=next;sitesView.hidden=mode!=='sites';pagesView.hidden=mode!=='pages';sites.setAttribute('aria-pressed',String(mode==='sites'));pages.setAttribute('aria-pressed',String(mode==='pages'));label.textContent=mode==='pages'?'Поиск страницы':'Поиск сайта';q.placeholder=mode==='pages'?'Название, сайт или раздел':'Название или адрес';filterDirectory();}
 sites.addEventListener('click',()=>switchMode('sites'));pages.addEventListener('click',()=>switchMode('pages'));
 q.addEventListener('input',filterDirectory);category.addEventListener('change',filterDirectory);switchMode('sites');
}
