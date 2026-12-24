(() => {
  const section=document.querySelector('.admin-qr-section');if(!section)return;
  const preview=section.querySelector('.admin-qr-preview'),status=section.querySelector('[data-card-status]');
  async function png(){
    await preview.decode();
    const canvas=document.createElement('canvas');canvas.width=1440;canvas.height=1960;
    canvas.getContext('2d').drawImage(preview,0,0,canvas.width,canvas.height);
    const blob=await new Promise(resolve=>canvas.toBlob(resolve,'image/png'));
    if(!blob)throw Error('Unable to prepare card. Use the print file download.');
    return new File([blob],'localfrom-shop-card.png',{type:'image/png'});
  }
  section.querySelector('[data-card-download]').addEventListener('click',async()=>{
    try{const file=await png(),url=URL.createObjectURL(file),link=document.createElement('a');link.href=url;link.download=file.name;link.click();setTimeout(()=>URL.revokeObjectURL(url),10000);status.textContent='Card downloaded. You can attach it in WhatsApp.';}catch(error){status.textContent=error.message;}
  });
  const share=section.querySelector('[data-card-share]');
  if(navigator.canShare&&navigator.canShare({files:[new File([''],'card.png',{type:'image/png'})]})){
    share.hidden=false;
    share.addEventListener('click',async()=>{try{const file=await png();await navigator.share({files:[file],title:'LocalFrom shop QR card'});}catch(error){if(error.name!=='AbortError')status.textContent='Download the card and attach it in WhatsApp.';}});
  }
})();
