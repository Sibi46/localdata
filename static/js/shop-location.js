(() => {
  const root = document.querySelector('[data-shop-location]');
  if (!root) return;
  const lat = root.querySelector('[name=latitude]'), lng = root.querySelector('[name=longitude]');
  const status = root.querySelector('[data-location-status]');
  const locate = root.querySelector('[data-locate-shop]');
  const text = key => window.LocalfromProductLanguage?.t(key) || key;
  let currentMessage = '', map, marker;
  function say(key) { currentMessage = key; status.textContent = text(key); }
  function point() {
    const latitude = Number(lat.value), longitude = Number(lng.value);
    return lat.value.trim() && lng.value.trim() && Number.isFinite(latitude) && Number.isFinite(longitude)
      && Math.abs(latitude) <= 90 && Math.abs(longitude) <= 180 ? [latitude, longitude] : null;
  }
  function sync(center = true) {
    const value = point();
    if (!map) return;
    if (!value) { if (marker) { marker.remove(); marker = null; } return; }
    if (!marker) {
      marker = L.marker(value, {draggable:true, keyboard:true, title:text('Shop location pin')}).addTo(map);
      marker.on('dragend', () => choose(marker.getLatLng()));
    } else marker.setLatLng(value);
    if (center) map.setView(value, 17);
  }
  function choose(value) {
    lat.value = value.lat.toFixed(6); lng.value = value.lng.toFixed(6);
    sync(false); say('Pin selected. Check the shop entrance, then save.');
  }
  if (window.L) {
    // This overview is not a saved shop pin. No route appears until the owner saves a point.
    map = L.map('shop-location-map', {scrollWheelZoom:false}).setView([20.5937,78.9629], 5);
    L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {maxZoom:19,referrerPolicy:'strict-origin-when-cross-origin',
      attribution:'&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'}).addTo(map);
    map.on('click', event => choose(event.latlng)); sync();
  } else say('Map unavailable. You can enter coordinates manually.');
  [lat,lng].forEach(input => input.addEventListener('change', () => sync()));
  root.querySelector('[data-clear-shop-location]').addEventListener('click', () => {
    lat.value = ''; lng.value = ''; sync(); say('Location cleared. Save to remove directions.');
  });
  locate.addEventListener('click', () => {
    if (!navigator.geolocation) return say('Location unavailable. Tap the map or enter coordinates manually.');
    locate.disabled = true; say('Finding your location...');
    navigator.geolocation.getCurrentPosition(position => {
      locate.disabled = false;
      choose({lat:position.coords.latitude,lng:position.coords.longitude});
      sync();
    }, () => {
      locate.disabled = false; say('Location unavailable. Tap the map or enter coordinates manually.');
    }, {enableHighAccuracy:true,timeout:15000,maximumAge:0});
  });
  document.addEventListener('product-language-change', () => { if (currentMessage) say(currentMessage); });
})();
