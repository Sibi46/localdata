(() => {
  if (window.localfromCityPicker) return;
  const dialog=document.getElementById('city-picker'); if(!dialog)return;
  window.localfromCityPicker=true;
  const bar=document.querySelector('.city-current');
  if(bar)document.querySelector('main')?.prepend(bar);
  const required=dialog.dataset.cityRequired==='true';
  const open=()=>{if(dialog.open)dialog.close();dialog.showModal();dialog.querySelector('#city-picker-title').focus({preventScroll:true});};
  document.querySelectorAll('[data-city-open]').forEach(button=>button.addEventListener('click',open));
  dialog.querySelector('[data-city-close]')?.addEventListener('click',()=>dialog.close());
  dialog.addEventListener('cancel',event=>{if(required)event.preventDefault();});
  const form=dialog.querySelector('form');
  const other=dialog.querySelector('[data-city-other]');
  const input=other.querySelector('input');
  function update(){const enabled=form.querySelector('[name=city]:checked')?.value==='other';other.hidden=!enabled;input.required=enabled;}
  form.querySelectorAll('[name=city]').forEach(radio=>radio.addEventListener('change',update));update();
  if(required)open();
})();
