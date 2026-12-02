(() => {
  const root=document.querySelector('[data-admin-photo]');
  const data=document.getElementById('admin-photo-slots');
  if(!root||!data)return;
  const slots=JSON.parse(data.textContent), select=root.querySelector('[name=slot]');
  const input=root.querySelector('[name=image]'), expected=root.querySelector('[name=expected_file]');
  const error=root.querySelector('[data-photo-error]'), button=root.querySelector('[data-crop-existing]');
  select.addEventListener('change',()=>{root.querySelector('[data-current-photo]').src=slots.find(x=>x.value===select.value).url;input.value='';input.dispatchEvent(new Event('change',{bubbles:true}));expected.value=slots.find(x=>x.value===select.value).name;});
  button.addEventListener('click',async()=>{
    button.disabled=true;select.disabled=true;error.textContent='';
    try{
      const slot=slots.find(x=>x.value===select.value);
      const response=await fetch(slot.url,{credentials:'same-origin'});
      if(!response.ok)throw new Error();
      const blob=await response.blob();
      if(!['image/jpeg','image/png','image/webp'].includes(blob.type))throw new Error();
      const transfer=new DataTransfer();transfer.items.add(new File([blob],'product-photo.'+(blob.type==='image/png'?'png':blob.type==='image/webp'?'webp':'jpg'),{type:blob.type}));
      input.files=transfer.files;expected.value=slot.name;input.dispatchEvent(new Event('change',{bubbles:true}));
      input.dispatchEvent(new CustomEvent('localfrom:cropimage',{bubbles:true,detail:{input,index:0}}));
    }catch(_){error.textContent='Could not open this photo. Choose a new JPG, PNG or WebP photo instead.';}
    finally{button.disabled=false;select.disabled=false;}
  });
})();
