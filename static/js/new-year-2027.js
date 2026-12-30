/* Lazy, local-only WebGL campaign. The HTML/CSS artwork is the fallback. */
(() => {
  const moduleURL=new URL('./new-year-2027-scene.js?v=4',document.currentScript.src);
  const motion=matchMedia('(prefers-reduced-motion: reduce)');
  document.querySelectorAll('[data-new-year-hero]').forEach(root=>{
    let instance,loading=false;
    async function start(){
      if(motion.matches||loading||instance)return;
      loading=true;
      try{const {NewYear2027Hero}=await import(moduleURL.href);instance=await NewYear2027Hero.create(root);}
      catch(error){root.dataset.ny27Renderer='fallback';}
      finally{loading=false;}
    }
    const observer=new IntersectionObserver(entries=>{if(entries[0].isIntersecting)start();},{rootMargin:'120px'});
    observer.observe(root);
    motion.addEventListener('change',()=>{if(!motion.matches)start();});
  });
})();
