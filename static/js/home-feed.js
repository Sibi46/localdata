(() => {
  const root=document.querySelector('[data-home-feed]');if(!root)return;
  const items=root.querySelector('[data-home-feed-items]');
  const button=root.querySelector('[data-home-load-more]');
  const shopButton=document.querySelector('[data-home-more-shops]');
  const status=root.querySelector('[data-home-feed-status]');
  const sentinel=root.querySelector('[data-home-feed-sentinel]');
  const productIds=new Set([...document.querySelectorAll('[data-home-product-id]')].map(el=>el.dataset.homeProductId));
  const shopIds=new Set([...document.querySelectorAll('[data-home-shop-id]')].map(el=>el.dataset.homeShopId));
  const initialProducts=[...productIds].slice(0,32).join(',');
  const initialShops=[...shopIds].slice(0,32).join(',');
  const t=text=>window.LocalfromProductLanguage?.t(text)||text;
  let cursor='',busy=false,finished=false,refresh=false,observer;
  function watchImages(container){container.querySelectorAll('[data-home-image]').forEach(image=>{const fallback=()=>{image.hidden=true;image.parentElement.classList.add('is-image-missing');};image.addEventListener('error',fallback,{once:true});if(image.complete&&!image.naturalWidth)fallback();});}
  async function load(scrollToShops=false){
    if(refresh){location.reload();return;}
    if(busy||finished||document.querySelector('dialog[open]'))return;
    busy=true;button.disabled=true;if(shopButton)shopButton.disabled=true;root.setAttribute('aria-busy','true');status.textContent=t('Loading more local finds...');
    const controller=new AbortController();const timeout=setTimeout(()=>controller.abort(),20000);
    try{
      const url=new URL(root.dataset.url,location.origin);
      if(cursor)url.searchParams.set('cursor',cursor);
      else{url.searchParams.set('skip_products',initialProducts);url.searchParams.set('skip_shops',initialShops);}
      const response=await fetch(url,{credentials:'same-origin',signal:controller.signal,headers:{Accept:'application/json'}});
      if(response.status===400){refresh=true;throw new Error('Reload this page to continue.');}
      if(!response.ok)throw new Error('Could not load more. Please try again.');
      const data=await response.json();
      const template=document.createElement('template');template.innerHTML=data.html;
      template.content.querySelectorAll('[data-home-product-id]').forEach(el=>{const id=el.dataset.homeProductId;if(productIds.has(id))el.remove();else productIds.add(id);});
      template.content.querySelectorAll('[data-home-shop-id]').forEach(el=>{const id=el.dataset.homeShopId;if(shopIds.has(id))el.remove();else shopIds.add(id);});
      template.content.querySelectorAll('.home-feed-product-section').forEach(el=>{if(!el.querySelector('[data-home-product-id]'))el.remove();});
      template.content.querySelectorAll('.home-feed-shop-section').forEach(el=>{if(!el.querySelector('[data-home-shop-id]'))el.remove();});
      template.content.querySelectorAll('.home-feed-batch').forEach(el=>{if(!el.children.length)el.remove();});
      const firstShop=template.content.querySelector('.home-feed-shop-section');
      items.append(template.content);watchImages(items);window.LocalfromProductLanguage?.apply();
      cursor=data.cursor||'';finished=!data.has_more;button.hidden=finished;
      if(shopButton)shopButton.hidden=!data.has_more_shops;
      status.textContent=finished&&items.children.length?t('You have seen all available listings.'):'';
      if(finished)observer?.disconnect();else observer?.observe(sentinel);
      if(scrollToShops)(firstShop||items.lastElementChild)?.scrollIntoView({behavior:matchMedia('(prefers-reduced-motion: reduce)').matches?'auto':'smooth',block:'start'});
      if(finished&&!items.children.length)root.hidden=true;
    }catch(error){
      observer?.disconnect();status.textContent=t(refresh?'Reload this page to continue.':'Could not load more. Please try again.');button.textContent=t(refresh?'Refresh page':'Try again');button.hidden=false;
    }finally{clearTimeout(timeout);busy=false;button.disabled=false;if(shopButton)shopButton.disabled=false;root.removeAttribute('aria-busy');}
  }
  button.addEventListener('click',()=>load());shopButton?.addEventListener('click',()=>load(true));
  if('IntersectionObserver' in window){observer=new IntersectionObserver(entries=>{if(entries.some(entry=>entry.isIntersecting))load();},{rootMargin:'200px 0px'});observer.observe(sentinel);}
})();
