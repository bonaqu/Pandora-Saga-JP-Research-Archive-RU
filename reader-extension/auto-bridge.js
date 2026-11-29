'use strict';
if(location.hash==='#psru=1'&&location.hostname==='web.archive.org'&&location.pathname.startsWith('/web/')){
 chrome.runtime.sendMessage({type:'psru-auto'}).catch(()=>{});
}
