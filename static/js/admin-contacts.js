(() => {
  const status = document.querySelector('[data-contact-feedback]');
  if (!status) return;
  const fallback = document.querySelector('[data-contact-copy-fallback]');
  async function copy(value) {
    if (!value.trim()) {status.textContent = 'No valid numbers in this list.';return;}
    try {
      await navigator.clipboard.writeText(value);
      fallback.hidden = true;fallback.value = '';status.textContent = 'Numbers copied.';
    } catch (_) {
      fallback.value = value;fallback.hidden = false;fallback.focus();fallback.select();
      status.textContent = 'Select and copy the numbers below.';
    }
  }
  document.querySelectorAll('[data-copy-contact]').forEach(button => button.addEventListener('click', () => copy(button.dataset.copyContact)));
  const all = document.querySelector('[data-copy-contact-list]');
  all.addEventListener('click', async () => {
    all.disabled = true;
    try {
      const response = await fetch(all.dataset.url, {credentials:'same-origin'});
      if (!response.ok || response.redirected || !response.headers.get('content-type')?.startsWith('text/plain')) throw new Error();
      await copy(await response.text());
    } catch (_) {status.textContent = 'Could not load contacts. Sign in again or try once more.';}
    finally {all.disabled = false;}
  });
})();
