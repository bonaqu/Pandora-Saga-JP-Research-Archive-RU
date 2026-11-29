'use strict';
(function(){
 function announce(){document.documentElement?.setAttribute('data-ps-reader','installed');window.dispatchEvent(new Event('ps-reader-ready'))}
 if(document.documentElement)announce();else document.addEventListener('DOMContentLoaded',announce,{once:true});
})();
