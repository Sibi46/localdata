(() => {
  const form = document.querySelector('[data-business-form]');
  if (!form) return;
  const inputs = [...form.querySelectorAll('input[type="file"]')];
  const status = document.createElement('p');
  status.className = 'shop-upload-status';
  status.setAttribute('role', 'status');
  form.querySelector('[type="submit"]').before(status);
  const jobs = new Map();
  const versions = new Map();
  const prepared = new WeakSet();
  function message() {
    status.textContent = jobs.size ? 'Preparing your photos. Please wait...' : 'Photos ready. You can create your shop.';
    form.setAttribute('aria-busy', String(jobs.size > 0));
  }
  async function optimize(file, logo) {
    if (!['image/jpeg', 'image/png', 'image/webp'].includes(file.type) || file.size > 25 * 1024 * 1024)
      throw new Error('Choose a JPG, PNG or WebP photo under 25 MB.');
    const url = URL.createObjectURL(file);
    try {
      const image = new Image();
      await new Promise((resolve, reject) => { image.onload = resolve; image.onerror = reject; image.src = url; });
      const canvas = document.createElement('canvas');
      const scale = Math.min(1, (logo ? 640 : 1600) / Math.max(image.naturalWidth, image.naturalHeight));
      canvas.width = Math.max(1, Math.round(image.naturalWidth * scale));
      canvas.height = Math.max(1, Math.round(image.naturalHeight * scale));
      const context = canvas.getContext('2d');
      context.drawImage(image, 0, 0, canvas.width, canvas.height);
      // Keep logo transparency; photographs use compact JPEG uploads.
      let type = logo && file.type !== 'image/jpeg' ? 'image/webp' : 'image/jpeg';
      let blob;
      for (let attempt = 0; attempt < 8; attempt++) {
        blob = await new Promise(resolve => canvas.toBlob(resolve, type, Math.max(.45, .86 - attempt * .06)));
        if (!blob) throw new Error('Could not prepare this photo. Please choose another image.');
        if (blob.size <= 400 * 1024) break;
        if (attempt >= 3) {
          const smaller = document.createElement('canvas');
          smaller.width = Math.max(1, Math.round(canvas.width * .8));
          smaller.height = Math.max(1, Math.round(canvas.height * .8));
          smaller.getContext('2d').drawImage(canvas, 0, 0, smaller.width, smaller.height);
          canvas.width = smaller.width; canvas.height = smaller.height;
          canvas.getContext('2d').drawImage(smaller, 0, 0);
        }
      }
      if (blob.size > 400 * 1024) throw new Error('This photo is too large. Please choose a smaller image.');
      const extension = blob.type === 'image/webp' ? 'webp' : blob.type === 'image/png' ? 'png' : 'jpg';
      return new File([blob], file.name.replace(/\.[^.]+$/, '').slice(0, 80) + '.' + extension, {type: blob.type});
    } finally { URL.revokeObjectURL(url); }
  }
  inputs.forEach(input => input.addEventListener('change', () => {
    const file = input.files[0];
    if (file && prepared.has(file)) return;
    const version = (versions.get(input) || 0) + 1;
    versions.set(input, version);
    input.setCustomValidity('');
    if (!file) { jobs.delete(input); message(); return; }
    const task = optimize(file, input.name === 'logo').then(result => {
      if (versions.get(input) !== version) return;
      const transfer = new DataTransfer(); transfer.items.add(result);
      prepared.add(result); input.files = transfer.files;
      input.dispatchEvent(new Event('change', {bubbles: true}));
    }).catch(error => {
      if (versions.get(input) !== version) return;
      const text = error.message || 'Could not prepare this photo. Please choose another image.';
      input.setCustomValidity(text); status.textContent = text;
    }).finally(() => {
      if (versions.get(input) !== version) return;
      jobs.delete(input);
      if (!inputs.some(field => !field.validity.valid)) message();
      else form.setAttribute('aria-busy', String(jobs.size > 0));
    });
    jobs.set(input, task); message();
  }));
  form.addEventListener('submit', event => {
    if (!jobs.size) return;
    event.preventDefault();
    status.textContent = 'Preparing your photos. Please wait, then tap Create my shop.';
  });
})();
