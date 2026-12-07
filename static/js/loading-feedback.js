(() => {
  if (window.localfromLoadingFeedback) return;
  window.localfromLoadingFeedback = true;
  const panel = document.createElement('div');
  panel.className = 'lf-loading'; panel.hidden = true;
  panel.innerHTML = '<div class="lf-loading-line" aria-hidden="true"></div><div class="lf-loading-note"><span class="lf-loading-spinner" aria-hidden="true"></span><span class="lf-loading-mark">LocalFrom</span><span class="lf-loading-message" role="status" aria-live="polite"></span><button type="button" data-loading-retry hidden></button><button type="button" data-loading-dismiss aria-label="Close">&times;</button></div>';
  document.body.append(panel);
  const message = panel.querySelector('.lf-loading-message');
  const retry = panel.querySelector('[data-loading-retry]');
  const dismiss = panel.querySelector('[data-loading-dismiss]');
  const forms = new Set();
  let showTimer, slowTimer, pending = null, slow = false;
  const words = {
    en: ['Loading...', 'Taking longer than usual. You can retry.', 'Still processing. Please wait before submitting again.', 'Retry', 'Close'],
    ta: ['ஏற்றப்படுகிறது...', 'வழக்கத்தைவிட நேரம் ஆகிறது. மீண்டும் முயற்சிக்கலாம்.', 'செயல்படுத்தப்படுகிறது. மீண்டும் சமர்ப்பிக்காமல் காத்திருக்கவும்.', 'மீண்டும் முயற்சி', 'மூடு']
  };
  function translate() {
    let language = 'en';
    try { if (localStorage.getItem('localfrom-product-language') === 'ta') language = 'ta'; } catch (_) {}
    const text = words[language];
    message.textContent = text[slow ? (pending?.method === 'POST' ? 2 : 1) : 0];
    retry.textContent = text[3]; dismiss.setAttribute('aria-label', text[4]);
  }
  function reset() {
    clearTimeout(showTimer); clearTimeout(slowTimer);
    panel.hidden = true; pending = null; slow = false;
    forms.forEach(form => {
      form.removeAttribute('aria-busy');
      form.querySelectorAll('.lf-submit-pending').forEach(button => {
        button.classList.remove('lf-submit-pending'); button.removeAttribute('aria-disabled');
      });
    });
    forms.clear();
  }
  function start(url, method = 'GET') {
    clearTimeout(showTimer); clearTimeout(slowTimer);
    pending = {url, method}; slow = false; retry.hidden = true; translate();
    showTimer = setTimeout(() => { panel.hidden = false; }, 250);
    slowTimer = setTimeout(() => {
      slow = true; retry.hidden = method !== 'GET'; translate(); panel.hidden = false;
    }, 12000);
  }
  retry.addEventListener('click', () => {
    // Never automatically repeat an account creation, payment or other POST.
    if (pending?.method === 'GET') window.location.assign(pending.url);
  });
  dismiss.addEventListener('click', () => { panel.hidden = true; clearTimeout(showTimer); clearTimeout(slowTimer); });
  document.addEventListener('product-language-change', translate);
  window.addEventListener('pageshow', reset);
  window.addEventListener('pagehide', () => { clearTimeout(showTimer); clearTimeout(slowTimer); });
  window.addEventListener('load', () => { if (!pending || pending.initial) reset(); }, {once:true});
  window.addEventListener('click', event => {
    if (event.button !== 0 || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
    const link = event.target.closest?.('a[href]');
    if (!link || link.hasAttribute('download') || (link.target && link.target !== '_self')) return;
    const url = new URL(link.href, location.href);
    if (url.origin !== location.origin || !/^https?:$/.test(url.protocol)) return;
    if (url.pathname === location.pathname && url.search === location.search && url.hash) return;
    queueMicrotask(() => { if (!event.defaultPrevented) start(url.href); });
  });
  // Keep the clicked button's name/value in native form data. Do not disable it.
  document.addEventListener('submit', event => {
    if (forms.has(event.target)) event.preventDefault();
  }, true);
  window.addEventListener('submit', event => {
    const form = event.target;
    if (!(form instanceof HTMLFormElement)) return;
    const button = event.submitter;
    const method = (button?.getAttribute('formmethod') || form.method || 'get').toUpperCase();
    const target = button?.getAttribute('formtarget') || form.target;
    if (method === 'DIALOG' || (target && target !== '_self')) return;
    queueMicrotask(() => {
      if (event.defaultPrevented) return;
      forms.add(form); form.setAttribute('aria-busy', 'true');
      if (button?.tagName === 'BUTTON') {
        button.classList.add('lf-submit-pending'); button.setAttribute('aria-disabled', 'true');
      }
      let destination = location.href;
      if (method === 'GET') {
        const url = new URL(button?.getAttribute('formaction') || form.action, location.href);
        const values = new URLSearchParams();
        new FormData(form, button || undefined).forEach((value, key) => values.append(key,
          typeof value === 'string' ? value : value.name));
        url.search = values.toString(); destination = url.href;
      }
      start(destination, method === 'GET' ? 'GET' : 'POST');
    });
  });
  function watchImage(image) {
    if (image.dataset.lfImageWatched) return;
    image.dataset.lfImageWatched = '1';
    const done = () => image.classList.remove('lf-image-pending');
    image.addEventListener('load', done); image.addEventListener('error', done);
    if (!image.complete) image.classList.add('lf-image-pending');
  }
  const selector = '.home-shop-card img,.home-product-image img,.product-card img,.product-gallery img,.business-card img,.market-categories img,[data-home-image]';
  document.querySelectorAll(selector).forEach(watchImage);
  new MutationObserver(records => records.forEach(record => {
    record.addedNodes.forEach(node => {
      if (node.nodeType !== 1) return;
      if (node.matches(selector)) watchImage(node);
      node.querySelectorAll(selector).forEach(watchImage);
    });
    if (record.type === 'attributes' && record.target.matches(selector) && !record.target.complete)
      record.target.classList.add('lf-image-pending');
  })).observe(document.body, {subtree:true, childList:true, attributes:true, attributeFilter:['src','srcset']});
  if (document.readyState !== 'complete') {
    start(location.href); pending.initial = true;
  }
})();
