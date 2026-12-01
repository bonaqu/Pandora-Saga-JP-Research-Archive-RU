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
