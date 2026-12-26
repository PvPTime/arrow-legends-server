/* HOTEM Royal dialogs — asynchronous, accessible, no browser-origin prompts. */
(()=>{
 'use strict';
 const css=document.createElement('style');
 css.textContent='#royalDialog293{position:fixed;inset:0;margin:auto;box-sizing:border-box;width:min(90vw,420px);max-height:85dvh;overflow:auto;padding:24px;background:#131d30;color:#f4e9d0;border:1px solid #b99a59;border-radius:18px;box-shadow:0 16px 65px #0009;text-align:left;font:inherit}#royalDialog293::backdrop{background:#050a14c9}#royalDialog293 h2{font-size:22px;color:#f1d38e;margin:0 0 16px}#royalDialog293 p{line-height:1.55;white-space:pre-wrap;overflow-wrap:anywhere;margin:0 0 20px}#royalDialog293 .royalActions293{display:flex;gap:12px;flex-wrap:wrap}#royalDialog293 button{flex:1 1 120px;min-height:48px;width:auto;margin:0;padding:12px;border-radius:10px;background:#27364f;color:#f8f2e8;border:1px solid #65718a;font:inherit;font-weight:700}#royalDialog293 button[data-accept]{background:#e8c575;color:#151b28;border-color:#e8c575}#royalDialog293 input{width:100%;box-sizing:border-box;background:#202e45;color:white;border:1px solid #b99a59;border-radius:8px;padding:12px;margin:0 0 18px;font:inherit}#royalDialog293 button:focus-visible,#royalDialog293 input:focus-visible{outline:2px solid #63e3eb;outline-offset:3px}';
 document.head.append(css);
 let chain=Promise.resolve();
 function open(kind,message,options={}){
  const run=()=>new Promise(resolve=>{
   const last=document.activeElement, d=document.createElement('dialog');d.id='royalDialog293';d.setAttribute('aria-labelledby','royalTitle293');d.setAttribute('aria-describedby','royalText293');
   const add=(tag,txt,parent=d)=>{const el=document.createElement(tag);el.textContent=txt;parent.append(el);return el};
   const h=add('h2',options.title||'HOTEM: Arrows');h.id='royalTitle293';
   const p=add('p',String(message));p.id='royalText293';
   let input;if(kind==='prompt'){input=add('input','');input.value=options.initial||'';input.setAttribute('aria-label','Response');}
   const actions=add('div','');actions.className='royalActions293';
   let result=kind==='prompt'?null:false,settled=false;
   const finish=()=>{if(settled)return;settled=true;d.remove();if(last?.isConnected)last.focus({preventScroll:true});resolve(result)};
   const close=value=>{result=value;d.close();finish()};
   let cancel;if(kind!=='alert'){cancel=add('button',options.cancel||'Cancel',actions);cancel.type='button';cancel.onclick=()=>close(result);}
   const accept=add('button',options.accept|| (kind==='confirm'?'Confirm':'OK'),actions);accept.type='button';accept.dataset.accept='';accept.onclick=()=>close(kind==='prompt'?input.value:true);
   d.addEventListener('cancel',e=>{e.preventDefault();close(result)});d.addEventListener('close',finish);
   if(input)input.addEventListener('keydown',e=>{if(e.key==='Enter'){e.preventDefault();accept.click()}});
   document.body.append(d);try{d.showModal();(input||cancel||accept).focus();if(input)input.select()}catch{finish()}
  });
  const pending=chain.then(run,run);chain=pending.catch(()=>{});return pending;
 }
 window.RoyalDialog293={confirm:(m,o)=>open('confirm',m,o),alert:(m,o)=>open('alert',m,o),prompt:(m,initial)=>open('prompt',m,{initial})};
})();
