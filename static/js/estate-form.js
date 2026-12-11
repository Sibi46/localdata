(() => {
  const form=document.querySelector('[data-estate-form]');if(!form)return;
  const t=key=>window.LocalfromProductLanguage?.t(key)||key;
  const lat=form.querySelector('[name=latitude]'),lng=form.querySelector('[name=longitude]');
  const status=form.querySelector('[data-estate-map-status]');let map,marker,locating=0;
  form.addEventListener('invalid',event=>{const section=event.target.closest('details');if(section)section.open=true;},true);
  const say=key=>{status.textContent=t(key);};
  const coordinates=()=>lat.value.trim()&&lng.value.trim()&&Number.isFinite(Number(lat.value))&&Number.isFinite(Number(lng.value))&&Math.abs(Number(lat.value))<=90&&Math.abs(Number(lng.value))<=180?[Number(lat.value),Number(lng.value)]:null;
  function pin(center=true){const value=coordinates();if(!map||!value)return;if(marker)marker.setLatLng(value);else{marker=L.marker(value,{draggable:true}).addTo(map);marker.on('dragend',()=>choose(marker.getLatLng()));}if(center)map.setView(value,17);}
  function choose(value){lat.value=value.lat.toFixed(6);lng.value=value.lng.toFixed(6);pin(false);say('Property pin selected. Check the location before submitting.');}
  if(window.L){map=L.map('estate-map',{scrollWheelZoom:false}).setView([20.5937,78.9629],5);L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png',{maxZoom:19,referrerPolicy:'strict-origin-when-cross-origin',attribution:'&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'}).addTo(map);map.on('click',event=>{locating++;choose(event.latlng);});pin();lat.closest('details').open=false;}
  else say('Map unavailable. You can enter coordinates manually.');
  [lat,lng].forEach(input=>input.addEventListener('change',()=>pin()));
  form.querySelector('[data-estate-locate]').addEventListener('click',()=>{if(!navigator.geolocation)return say('Location unavailable. Tap the map or enter coordinates manually.');const id=++locating;say('Finding your location...');navigator.geolocation.getCurrentPosition(position=>{if(id!==locating)return;choose({lat:position.coords.latitude,lng:position.coords.longitude});pin();},error=>{if(id===locating)say(error.code===1?'Location permission is blocked. Allow location in browser settings or choose the pin manually.':error.code===3?'Location request timed out. Try again or choose the pin manually.':'Location could not be found. Turn on phone location services or choose the pin manually.');},{enableHighAccuracy:true,timeout:15000,maximumAge:0});});
  const picker=form.querySelector('[data-estate-photos]'),previews=form.querySelector('[data-estate-previews]');let urls=[];
  const uploadStatus=form.querySelector('[data-estate-upload-status]'),submit=form.querySelector('button[type=submit]');
  let preparing=0;const jobs=new WeakMap();
  function preview(){urls.forEach(URL.revokeObjectURL);urls=[];previews.replaceChildren();[...picker.files].slice(0,5).forEach(file=>{const image=document.createElement('img');const url=URL.createObjectURL(file);urls.push(url);image.src=url;image.alt=t('Property photo preview');previews.append(image);});}
  async function resize(file,limit){
    if(!['image/jpeg','image/png','image/webp'].includes(file.type)||file.size>25*1024*1024)throw new Error('Choose JPG, PNG or WebP photos under 25 MB.');
    const bitmap=await createImageBitmap(file);
    try{
      if(bitmap.width*bitmap.height>40000000)throw new Error('Use a smaller photo.');
      const scale=Math.min(1,limit/Math.max(bitmap.width,bitmap.height));
      const canvas=document.createElement('canvas');canvas.width=Math.round(bitmap.width*scale);canvas.height=Math.round(bitmap.height*scale);
      const context=canvas.getContext('2d');context.fillStyle='#fff';context.fillRect(0,0,canvas.width,canvas.height);context.drawImage(bitmap,0,0,canvas.width,canvas.height);
      let blob;
      for(const quality of [.9,.8,.7]){blob=await new Promise(resolve=>canvas.toBlob(resolve,'image/jpeg',quality));if(blob&&blob.size<=2*1024*1024)break;}
      if(!blob||blob.size>2*1024*1024)throw new Error('Use a smaller photo.');
      return new File([blob],'estate-photo.jpg',{type:'image/jpeg'});
    }finally{bitmap.close();}
  }
  form.querySelectorAll('input[type=file]').forEach(input=>input.addEventListener('change',async()=>{
    const id=(jobs.get(input)||0)+1;jobs.set(input,id);input.setCustomValidity('');
    if(input===picker&&input.files.length&&input.files.length!==5){input.setCustomValidity(t('Upload exactly 5 property photos.'));preview();return;}
    const files=[...input.files];if(!files.length){if(input===picker)preview();return;}
    if(typeof createImageBitmap!=='function'||typeof DataTransfer!=='function'){
      const valid=files.every(file=>file.size<=2*1024*1024&&['image/jpeg','image/png','image/webp'].includes(file.type));
      input.setCustomValidity(valid?'':t('Use JPG, PNG or WebP photos under 2 MB.'));
      if(input===picker)preview();return;
    }
    preparing++;submit.disabled=true;uploadStatus.textContent=t('Preparing photos on this device...');
    try{const transfer=new DataTransfer();for(const file of files)transfer.items.add(await resize(file,input===picker?1600:2000));if(jobs.get(input)!==id)return;input.files=transfer.files;if(input===picker)preview();}
    catch(error){if(jobs.get(input)===id){const message=['Choose JPG, PNG or WebP photos under 25 MB.','Use a smaller photo.'].includes(error.message)?error.message:'Could not prepare this photo. Use JPG, PNG or WebP under 2 MB.';input.setCustomValidity(t(message));uploadStatus.textContent=t(message);}}
    finally{preparing--;submit.disabled=preparing>0;if(!preparing){const invalid=[...form.querySelectorAll('input[type=file]')].find(input=>input.validity.customError);uploadStatus.textContent=invalid?invalid.validationMessage:'';}}
  }));
  form.addEventListener('submit',event=>{if(preparing){event.preventDefault();return;}let total=0;form.querySelectorAll('input[type=file]').forEach(input=>[...input.files].forEach(file=>total+=file.size));if(total>10*1024*1024){event.preventDefault();uploadStatus.textContent=t('Combined uploads must be under 10 MB. Reduce photo sizes.');}else if(!coordinates()){event.preventDefault();say('Choose the exact property location.');lat.closest('details').open=true;lat.focus();}});
})();
