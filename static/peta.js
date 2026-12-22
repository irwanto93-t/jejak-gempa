(() => {
  const WARNA = {antarmuka:'#b3261e', intraslab:'#e67e22', lempeng_atas:'#16a085', kerak:'#2e86c1', dalam:'#6c3483', tak_tentu:'#95a5a6'};
  const NAMA_KELAS = {antarmuka:'Antarmuka (megathrust)', intraslab:'Intraslab', lempeng_atas:'Lempeng atas', kerak:'Kerak dangkal', dalam:'Dalam', tak_tentu:'Tak tentu'};
  const GARIS = {zaliapin:{color:'#1d4e89',weight:1.5}, gardner_knopoff:{color:'#7a7f8c',weight:1,dashArray:'4 4'},
    struktur_sama:{color:'#7b3fa0',weight:2,opacity:.8}, etas:{color:'#d68910',weight:1.2,dashArray:'1 4'}};
  const NAMA_METODE = {zaliapin:'Zaliapin', gardner_knopoff:'Gardner–Knopoff', struktur_sama:'Struktur sama', coulomb:'Coulomb', etas:'ETAS'};
  const fmt = (x, n = 1) => x == null ? '–' : Number(x).toFixed(n).replace('.', ',');
  const esc = s => String(s ?? '').replace(/[&<>"]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));

  const peta = L.map('peta', {worldCopyJump: true}).setView([-2, 118], 5);
  L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {maxZoom: 12, attribution: '&copy; OpenStreetMap contributors'}).addTo(peta);
  const lSesar = L.layerGroup().addTo(peta), lSlab = L.layerGroup().addTo(peta);
  const lGaris = L.layerGroup().addTo(peta), lTitik = L.layerGroup().addTo(peta);
  let data = {gempa: [], relasi: []};

  document.getElementById('legenda').innerHTML = Object.entries(NAMA_KELAS)
    .map(([k, n]) => `<span><b style="background:${WARNA[k]}"></b>${n}</span>`).join('');

  fetch('data/sesar.json').then(r => r.json()).then(s => s.forEach(f =>
    L.polyline(f.c, {color: '#8e5b3e', weight: 1, opacity: .6}).bindTooltip(`Sesar ${esc(f.n || '')} (${esc(f.j || '')})`).addTo(lSesar)));
  fetch('data/slab.json').then(r => r.json()).then(s => s.forEach(z =>
    L.polygon(z.c, {color: '#b3261e', weight: 1, fill: false, dashArray: '6 4', opacity: .5}).bindTooltip(`Zona subduksi ${esc(z.n)}`).addTo(lSlab)));

  const pilihTahun = document.getElementById('tahun');
  const mmin = document.getElementById('mmin');
  fetch('data/indeks.json').then(r => r.json()).then(({tahun}) => {
    pilihTahun.innerHTML = tahun.slice().reverse().map(t => `<option>${t}</option>`).join('');
    muat();
  });

  function muat() {
    fetch(`data/peta-${pilihTahun.value}.json`).then(r => r.json()).then(d => { data = d; gambar(); });
  }

  function popup(e) {
    const rel = data.relasi.filter(r => r.b === e.id || r.a === e.id);
    const baris = rel.slice(0, 12).map(r => {
      const arah = r.b === e.id ? 'dari' : 'ke';
      const nilai = r.mt === 'coulomb' ? `${fmt(r.dc, 2)} bar (${r.kc})` : (r.s != null ? `skor ${fmt(r.s, 2)}` : '');
      return `<tr><td>${NAMA_METODE[r.mt]}</td><td>${arah} gempa ${fmt(r.j, 0)} km, ${fmt(r.h, 1)} hari</td><td>${nilai}</td></tr>`;
    }).join('');
    return `<div class="popup"><h3>M${fmt(e.m)} ${esc(e.tp)}</h3>
      <div>${esc(e.w.replace('T', ' ').replace('Z', ' UTC'))} · kedalaman ${fmt(e.kd, 0)} km</div>
      <div>${NAMA_KELAS[e.kl] || ''}${e.z ? ' · zona ' + esc(e.z) : ''}${e.pe != null ? ' · peluang dipicu (ETAS) ' + fmt(100 * e.pe, 0) + '%' : ''}</div>
      ${baris ? `<table>${baris}</table>` : '<div>Tidak ada keterkaitan tercatat.</div>'}
      ${e.k ? `<div><a href="klaster/${encodeURIComponent(e.k)}.html">Baca narasi klaster &rarr;</a></div>` : ''}
      <div class="kecil">Sumber: ${esc(e.s)}</div></div>`;
  }

  function gambar() {
    lGaris.clearLayers(); lTitik.clearLayers();
    const m0 = +mmin.value;
    const aktif = new Set([...document.querySelectorAll('[data-mt]')].filter(x => x.checked).map(x => x.dataset.mt));
    const tampil = new Map(data.gempa.filter(e => e.m >= m0).map(e => [e.id, e]));
    let nGaris = 0;
    for (const r of data.relasi) {
      if (!aktif.has(r.mt) || !(tampil.has(r.b) || tampil.has(r.a))) continue;
      const gaya = r.mt === 'coulomb'
        ? {color: r.kc === 'naik' ? '#c0392b' : r.kc === 'turun' ? '#2471a3' : '#aab', weight: 1, opacity: .6}
        : GARIS[r.mt];
      L.polyline([r.pa, r.pb], gaya).addTo(lGaris); nGaris++;
    }
    for (const e of [...tampil.values()].sort((a, b) => a.m - b.m)) {
      L.circleMarker([e.la, e.lo], {radius: Math.max(2, (e.m - 4) * 3), color: '#222', weight: .5,
        fillColor: WARNA[e.kl] || '#95a5a6', fillOpacity: e.wl === 'utama' ? .75 : .35})
        .bindPopup(() => popup(e), {maxWidth: 380}).addTo(lTitik);
    }
    document.getElementById('ringkas').textContent = `${tampil.size} gempa, ${nGaris} garis keterkaitan ditampilkan.`;
  }

  pilihTahun.onchange = muat;
  mmin.oninput = () => { document.getElementById('mmin-o').textContent = fmt(mmin.value); gambar(); };
  document.querySelectorAll('[data-mt]').forEach(x => x.onchange = gambar);
  document.getElementById('l-sesar').onchange = e => e.target.checked ? peta.addLayer(lSesar) : peta.removeLayer(lSesar);
  document.getElementById('l-slab').onchange = e => e.target.checked ? peta.addLayer(lSlab) : peta.removeLayer(lSlab);
})();
