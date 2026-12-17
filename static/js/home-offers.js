(() => {
 const root=document.querySelector('[data-home-offers]');if(!root)return;
 const slides=[...root.querySelectorAll('[data-home-offer-slide]')];const controls=[...root.querySelectorAll('[data-home-offer-control]')];if(slides.length<2)return;
 let index=0;const reduced=matchMedia('(prefers-reduced-motion: reduce)');
 function show(next){index=(next+slides.length)%slides.length;slides.forEach((slide,n)=>slide.hidden=n!==index);controls.forEach((button,n)=>button.setAttribute('aria-pressed',String(n===index)));}
 controls.forEach((button,n)=>button.addEventListener('click',()=>show(n)));
 const timer=setInterval(()=>{if(reduced.matches||document.hidden||document.querySelector('dialog[open]')||root.matches(':focus-within,:hover'))return;show(index+1);},5000);
 window.addEventListener('pagehide',()=>clearInterval(timer),{once:true});
})();
