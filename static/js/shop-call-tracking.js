(() => {
  if(window.localfromShopCalls)return;window.localfromShopCalls=true;
  const script=document.querySelector('script[data-shop-call-tracking]');
  if(!script||navigator.doNotTrack==='1'||navigator.globalPrivacyControl===true)return;
  document.addEventListener('click',event=>{
    const link=event.target.closest('a[data-shop-call-url]');
    if(!link||!link.href.startsWith('tel:'))return;
    const url=link.dataset.shopCallUrl;
    if(!url.startsWith('/')||url.startsWith('//'))return;
    const body=new FormData();body.append('csrfmiddlewaretoken',script.dataset.csrf);
    // Never delay or prevent the phone dialler from opening.
    try{
      if(navigator.sendBeacon&&navigator.sendBeacon(url,body))return;
      fetch(url,{method:'POST',body,credentials:'same-origin',keepalive:true}).catch(()=>{});
    }catch(_){}
  });
})();
