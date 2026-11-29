'use strict';
async function inject(tabId,frameId){
 const target={tabId};if(Number.isInteger(frameId))target.frameIds=[frameId];
 await chrome.scripting.executeScript({target,files:['terms.js','core.js','reader.js']});
}
chrome.action.onClicked.addListener(tab=>{
 if(!tab.id||!/^https?:\/\//i.test(tab.url||''))return;
 inject(tab.id).catch(e=>console.warn('Pandora reader:',e?.message||e));
});
chrome.runtime.onMessage.addListener((msg,sender)=>{
 if(msg?.type!=='psru-auto'||!sender.tab?.id)return;
 const url=sender.url||sender.tab.url||'';
 if(!/^https:\/\/web\.archive\.org\/web\/\d{8,14}[a-z_]*\/https?:\/\//i.test(url))return;
 inject(sender.tab.id,sender.frameId).catch(e=>console.warn('Pandora reader auto:',e?.message||e));
});
