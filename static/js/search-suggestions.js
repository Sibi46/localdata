(() => {
  if (window.localfromSearchSuggestions) return;
  window.localfromSearchSuggestions = true;
  const script=document.querySelector('script[data-suggestions-url]');
  if (!script) return;
  const translate=text=>window.LocalfromProductLanguage?.t?.(text)||text;
  document.querySelectorAll('form input[type=search][name=q]').forEach((input,index)=>{
    const popup=document.createElement('ul');popup.id=`search-options-${index}`;
    popup.className='search-suggestions';popup.role='listbox';popup.hidden=true;
    popup.setAttribute('aria-label','Search suggestions');document.body.append(popup);
    const status=document.createElement('span');status.className='suggestion-status';status.setAttribute('aria-live','polite');document.body.append(status);
    input.autocomplete='off';input.setAttribute('role','combobox');input.setAttribute('aria-autocomplete','list');
    input.setAttribute('aria-controls',popup.id);input.setAttribute('aria-expanded','false');
    let items=[],active=-1,timer,controller,serial=0;
    function close(){serial++;clearTimeout(timer);controller?.abort();popup.hidden=true;active=-1;input.setAttribute('aria-expanded','false');input.removeAttribute('aria-activedescendant');}
    function position(){
      const rect=input.getBoundingClientRect();
      const viewport=window.visualViewport;
      const bottom=viewport?viewport.offsetTop+viewport.height:innerHeight;
      const width=Math.min(Math.max(rect.width,260),innerWidth-20);
      popup.style.width=`${width}px`;popup.style.left=`${Math.max(10,Math.min(rect.left,innerWidth-width-10))}px`;
      const height=Math.min(330,Math.max(100,bottom-rect.bottom-14));
      popup.style.maxHeight=`${height}px`;popup.style.top=`${rect.bottom+6}px`;
    }
    function highlight(value){
      active=value;[...popup.children].forEach((item,i)=>item.setAttribute('aria-selected',String(i===active)));
      if(active>=0){input.setAttribute('aria-activedescendant',popup.children[active].id);popup.children[active].scrollIntoView({block:'nearest'});}
      else input.removeAttribute('aria-activedescendant');
    }
    function choose(item){input.value=item.label;close();location.assign(item.url);}
    async function load(){
      const query=input.value.trim();if(query.length<2||document.activeElement!==input)return close();
      const version=++serial;controller?.abort();controller=new AbortController();
      try{
        const url=new URL(script.dataset.suggestionsUrl,location.origin);url.searchParams.set('q',query);
        const area=new URL(location.href).searchParams.get('pincode');if(area!==null)url.searchParams.set('pincode',area);
        const response=await fetch(url,{signal:controller.signal,headers:{Accept:'application/json'},credentials:'same-origin',cache:'no-store'});
        if(!response.ok||!response.headers.get('content-type')?.includes('application/json'))throw new Error();
        const data=await response.json();if(version!==serial||document.activeElement!==input)return;
        items=(data.items||[]).filter(item=>typeof item.label==='string'&&typeof item.url==='string'&&item.url.startsWith('/')&&!item.url.startsWith('//')).slice(0,8);
        popup.replaceChildren();active=-1;
        items.forEach((item,i)=>{
          const option=document.createElement('li');option.id=`${popup.id}-${i}`;option.role='option';option.setAttribute('aria-selected','false');
          const label=document.createElement('span');label.className='suggestion-label';label.textContent=item.label;
          const kind=document.createElement('small');kind.textContent=translate(item.kind);
          option.append(label,kind);option.addEventListener('click',()=>choose(item));popup.append(option);
        });
        if(!items.length)return close();position();popup.hidden=false;input.setAttribute('aria-expanded','true');
        status.textContent=`${items.length} search suggestions`;
      }catch(error){if(version===serial&&error.name!=='AbortError')close();}
    }
    input.addEventListener('input',event=>{close();if(!event.isComposing&&input.value.trim().length>=2)timer=setTimeout(load,180);});
    input.addEventListener('compositionend',()=>{close();timer=setTimeout(load,180);});
    input.addEventListener('focus',()=>{if(input.value.trim().length>=2)timer=setTimeout(load,180);});
    input.addEventListener('keydown',event=>{
      if(event.key==='Escape'){event.preventDefault();close();return;}
      if(popup.hidden)return;
      if(event.key==='ArrowDown'||event.key==='ArrowUp'){event.preventDefault();highlight(active<0?(event.key==='ArrowDown'?0:items.length-1):(active+(event.key==='ArrowDown'?1:items.length-1))%items.length);}
      else if(event.key==='Enter'&&active>=0){event.preventDefault();choose(items[active]);}
      else if(event.key==='Tab')close();
    });
    popup.addEventListener('pointerdown',event=>event.preventDefault());
    input.addEventListener('blur',()=>setTimeout(close,100));input.form.addEventListener('submit',close);
    document.addEventListener('pointerdown',event=>{if(event.target!==input&&!popup.contains(event.target))close();});
    window.addEventListener('resize',close);window.addEventListener('scroll',event=>{if(!popup.contains(event.target))close();},true);
  });
})();
