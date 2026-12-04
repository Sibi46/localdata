(() => {
  document.querySelectorAll('[data-home-image]').forEach(image => {
    const fallback=()=>{image.hidden=true;image.parentElement.classList.add('is-image-missing');};
    image.addEventListener('error',fallback,{once:true});
    if(image.complete&&!image.naturalWidth)fallback();
  });
})();
