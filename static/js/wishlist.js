(() => {
  if (window.localfromWishlist) return; window.localfromWishlist = true;
  const text = key => window.LocalfromProductLanguage?.t(key) || key;
  let noticeTimer;
  const notify = message => {
    let status = document.querySelector('[data-wishlist-status]');
    if (!status) {
      status = document.createElement('p');status.dataset.wishlistStatus = '';
      status.className = 'wishlist-toast'; status.setAttribute('role','status');
      document.body.append(status);
    }
    status.textContent = text(message);
    clearTimeout(noticeTimer);
    if (status.classList.contains('wishlist-toast')) noticeTimer = setTimeout(() => { status.textContent = ''; }, 4500);
  };
  function display(id, saved) {
    document.querySelectorAll('[data-wishlist-form]').forEach(form => {
      if (form.dataset.product !== String(id)) return;
      const button = form.querySelector('button');
      button.setAttribute('aria-pressed', String(saved));
      button.setAttribute('aria-label', text(saved ? 'Remove from wishlist' : 'Save to wishlist'));
      form.querySelector('[name=saved]').value = saved ? '0' : '1';
      const icon = button.querySelector('i'); icon.classList.toggle('fas', saved); icon.classList.toggle('far', !saved);
      if (!saved && form.closest('[data-wishlist-page]')) form.closest('.product-card')?.remove();
    });
    const page = document.querySelector('[data-wishlist-page]');
    if (page) page.querySelector('.wishlist-empty').hidden = Boolean(page.querySelector('.product-card'));
  }
  document.addEventListener('submit', async event => {
    const form = event.target.closest('[data-wishlist-form]');
    if (!form) return;
    event.preventDefault();
    const button = form.querySelector('button');
    if (button.disabled) return;button.disabled = true;
    const data = new FormData(form);
    const cookie = document.cookie.split(';').map(s=>s.trim()).find(s=>s.startsWith('csrftoken='));
    const token = cookie ? decodeURIComponent(cookie.slice(10)) : data.get('csrfmiddlewaretoken');
    data.set('csrfmiddlewaretoken', token);
    try {
      const response = await fetch(form.action, {method:'POST',credentials:'same-origin',body:data,
        headers:{Accept:'application/json','X-CSRFToken':token}});
      if (response.redirected || response.status === 401) {
        notify('Please sign in again to save products.'); return;
      }
      if (!response.ok || !response.headers.get('content-type')?.includes('application/json')) throw new Error();
      const result = await response.json();display(result.product,result.saved);
      notify(result.saved ? 'Saved to wishlist.' : 'Removed from wishlist.');
    } catch (_) { notify('Could not update wishlist. Please try again.'); }
    finally { button.disabled = false; }
  });
  document.addEventListener('product-language-change', () => {
    document.querySelectorAll('[data-wishlist-form]').forEach(form => {
      const button = form.querySelector('button');
      button.setAttribute('aria-label', text(button.getAttribute('aria-pressed') === 'true' ? 'Remove from wishlist' : 'Save to wishlist'));
    });
  });
})();
