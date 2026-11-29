/* Pure terminology/translation helpers; no network or DOM. */
(function(root){
  'use strict';
  function compile(dict){
    const keys=Object.keys(dict).filter(Boolean).sort((a,b)=>b.length-a.length||a.localeCompare(b));
    const escape=s=>s.replace(/[.*+?^${}()|[\]\\]/g,'\\$&');
    return keys.length?new RegExp(keys.map(escape).join('|'),'gu'):null;
  }
  function parts(text,dict,re){
    if(!re)return [{text,term:false}];
    const out=[];let end=0;
    for(const m of text.matchAll(re)){
      if(m.index>end)out.push({text:text.slice(end,m.index),term:false});
      out.push({text:dict[m[0]],term:true,original:m[0]});end=m.index+m[0].length;
    }
    if(end<text.length)out.push({text:text.slice(end),term:false});
    return out;
  }
  const japanese=s=>/[\u3040-\u30ff\u3400-\u9fff\uff66-\uff9f]/u.test(s);
  function replace(text,dict,re){return parts(text,dict,re).map(x=>x.text).join('')}
  async function translate(text,dict,re,engine){
    const out=[];
    for(const p of parts(text,dict,re)){
      if(p.term||!japanese(p.text)){out.push(p.text);continue}
      const lead=p.text.match(/^\s*/u)[0],tail=p.text.match(/\s*$/u)[0];
      const body=p.text.trim();out.push(lead+(body?await engine.translate(body):'')+tail);
    }
    return out.join('');
  }
  const api={compile,parts,replace,translate,japanese};
  if(typeof module!=='undefined'&&module.exports)module.exports=api;
  else root.PSReaderCore=api;
})(globalThis);
