/* CASNMap Kemenkes — Standalone Interactive Map App */

const PAGE_SIZE = 25;
const INDONESIA_CENTER = [118.0, -2.2];
const INDONESIA_ZOOM = 4.3;

const UNIFIED_MAP_STYLE = {
  version: 8,
  glyphs: "https://demotiles.maplibre.org/font/{fontstack}/{range}.pbf",
  sources: {
    "osm-light": {
      type: "raster",
      tiles: ["https://tile.openstreetmap.org/{z}/{x}/{y}.png"],
      tileSize: 256,
      attribution: "© OpenStreetMap contributors",
    },
    "esri-dark": {
      type: "raster",
      tiles: [
        "https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Dark_Gray_Base/MapServer/tile/{z}/{y}/{x}",
      ],
      tileSize: 256,
      attribution: "© Esri, HERE, Garmin, © OpenStreetMap contributors",
    },
    "esri-sat": {
      type: "raster",
      tiles: [
        "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
      ],
      tileSize: 256,
      attribution: "© Esri, Maxar, Earthstar Geographics",
    },
    "esri-labels": {
      type: "raster",
      tiles: [
        "https://server.arcgisonline.com/ArcGIS/rest/services/Reference/World_Boundaries_and_Places/MapServer/tile/{z}/{y}/{x}",
      ],
      tileSize: 256,
    },
    "big-kab-boundary": {
      type: "raster",
      tiles: [
        "https://geoservices.big.go.id/rbi/rest/services/BATASWILAYAH/BATAS_KABKOTA_LN/MapServer/export?bbox={bbox-epsg-3857}&bboxSR=3857&imageSR=3857&size=256,256&format=png32&transparent=true&f=image",
      ],
      tileSize: 256,
      attribution: "Batas Wilayah: © BIG (Badan Informasi Geospasial)",
    },
  },
  layers: [
    { id: "base-light", type: "raster", source: "osm-light" },
    { id: "base-dark", type: "raster", source: "esri-dark", layout: { visibility: "none" } },
    { id: "base-sat", type: "raster", source: "esri-sat", layout: { visibility: "none" } },
    { id: "base-sat-labels", type: "raster", source: "esri-labels", layout: { visibility: "none" } },
    { id: "big-kab-line", type: "raster", source: "big-kab-boundary", paint: { "raster-opacity": 0.85 } },
  ],
};

const state = {
  allItems: [],
  filtered: [],
  kabCoords: {},
  provincesGeo: null,
  page: 1,
  mapMode: "cluster", // cluster | heatmap | choropleth
  theme: localStorage.getItem("casnmap_theme") || "light",
  basemap: localStorage.getItem("casnmap_basemap") || (localStorage.getItem("casnmap_theme") === "dark" ? "dark" : "light"),
  showBigBoundary: true,
  bookmarks: new Set(JSON.parse(localStorage.getItem("casnmap_bookmarks") || "[]")),
  compareIds: new Set(),
  selectedId: null,
  dropPinMode: false,
  filters: {
    keyword: "",
    jenis: "ALL",
    prov: "",
    kab: "",
    jenjang: "",
    spesialisasi: "",
    pendidikan: "",
    onlyBookmarks: false,
    pin: null, // { lat, lng, label }
    radiusKm: 0,
    sort: "quota_desc",
  },
  charts: {},
};

let map = null;
let pinMarker = null;
let activePopup = null;
let mapLayersReady = false;

const $ = (id) => document.getElementById(id);
const fmtNum = (n) => new Intl.NumberFormat("id-ID").format(n);

function haversineKm(lat1, lng1, lat2, lng2) {
  const R = 6371;
  const toRad = (d) => (d * Math.PI) / 180;
  const dLat = toRad(lat2 - lat1);
  const dLng = toRad(lng2 - lng1);
  const a =
    Math.sin(dLat / 2) ** 2 +
    Math.cos(toRad(lat1)) * Math.cos(toRad(lat2)) * Math.sin(dLng / 2) ** 2;
  return 2 * R * Math.asin(Math.sqrt(a));
}

function createCircleGeoJSON(lng, lat, radiusKm, points = 64) {
  const coords = [];
  const distX = radiusKm / (111.32 * Math.cos((lat * Math.PI) / 180));
  const distY = radiusKm / 110.574;
  for (let i = 0; i <= points; i++) {
    const theta = (i / points) * 2 * Math.PI;
    coords.push([lng + distX * Math.cos(theta), lat + distY * Math.sin(theta)]);
  }
  return {
    type: "FeatureCollection",
    features: [{ type: "Feature", geometry: { type: "Polygon", coordinates: [coords] }, properties: {} }],
  };
}

function jenisClass(jenis) {
  if (jenis === "PUSKESMAS") return "badge-puskesmas";
  if (jenis.startsWith("RSUD")) return "badge-rsud";
  return "badge-rsup";
}

function jenisShort(jenis) {
  if (jenis === "PUSKESMAS") return "Puskesmas";
  if (jenis.startsWith("RSUD")) return "RSUD";
  return "RSUP";
}

function escapeHtml(s) {
  return String(s || "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

/* ---------- Data Loading ---------- */
async function init() {
  applyTheme(state.theme, false);
  const [formRes, geoRes] = await Promise.all([
    fetch("./data/formations.json"),
    fetch("./data/provinces.geojson"),
  ]);
  const formData = await formRes.json();
  state.allItems = formData.items;
  state.kabCoords = formData.kabCoords;
  state.provincesGeo = await geoRes.json();

  // Precompute lowercase search text for ultra-fast filtering
  for (const it of state.allItems) {
    it._search = `${it.j} ${it.s} ${it.p} ${it.u} ${it.k} ${it.pr} ${it.i} ${it.d}`.toLowerCase();
  }

  $("globalCountBadge").textContent = `${fmtNum(formData.meta.totalFormations)} formasi · ${fmtNum(formData.meta.totalQuota)} kuota`;
  $("precisionFooterInfo").textContent = `Presisi: ${fmtNum(formData.meta.exactRsCount)} Titik RS · ${fmtNum(formData.meta.areaKabCount)} Area Kab/Kota`;

  populateSelects();
  updateBookmarkBadge();
  bindEvents();
  initMap();
  applyFilters();
  $("loadingOverlay").classList.add("hidden");
}

function populateSelects() {
  const provs = [...new Set(state.allItems.map((x) => x.pr))].sort();
  const jenjangs = [...new Set(state.allItems.map((x) => x.j))].sort();
  const specs = [...new Set(state.allItems.map((x) => x.s).filter(Boolean))].sort();
  const pends = [...new Set(state.allItems.map((x) => x.p).filter(Boolean))].sort();

  const fill = (sel, arr) => {
    const frag = document.createDocumentFragment();
    for (const v of arr) {
      const opt = document.createElement("option");
      opt.value = v;
      opt.textContent = v;
      frag.appendChild(opt);
    }
    sel.appendChild(frag);
  };

  fill($("provSelect"), provs);
  fill($("jenjangSelect"), jenjangs);
  fill($("spesialisasiSelect"), specs);
  fill($("pendidikanSelect"), pends);
}

/* ---------- Map Initialization & Layers ---------- */
function initMap() {
  map = new maplibregl.Map({
    container: "map",
    style: UNIFIED_MAP_STYLE,
    center: INDONESIA_CENTER,
    zoom: INDONESIA_ZOOM,
    minZoom: 3.5,
    maxZoom: 17,
  });

  map.addControl(new maplibregl.NavigationControl({ showCompass: false }), "bottom-right");

  const initLayersOnce = () => {
    if (mapLayersReady) return;
    setupMapSourcesAndLayers();
    syncBasemapTheme();
    updateMapData();
    renderLegend();
  };

  map.on("style.load", initLayersOnce);
  map.on("load", initLayersOnce);

  map.on("click", (e) => {
    if (state.dropPinMode) {
      setPin(e.lngLat.lat, e.lngLat.lng, `Pin (${e.lngLat.lat.toFixed(3)}, ${e.lngLat.lng.toFixed(3)})`, true);
      toggleDropPinMode(false);
    }
  });
}

function setupMapSourcesAndLayers() {
  // 1. Per-Kab/Kota aggregated cluster source (1 bubble per Kab/Kota)
  map.addSource("kab-clusters", {
    type: "geojson",
    data: { type: "FeatureCollection", features: [] },
  });

  // 2. Individual points source (for Heatmap & high-zoom individual pins)
  map.addSource("formations-raw", {
    type: "geojson",
    data: { type: "FeatureCollection", features: [] },
  });

  // 3. Provinces choropleth source
  map.addSource("provinces", {
    type: "geojson",
    data: state.provincesGeo,
  });

  // 4. Radius circle source
  map.addSource("radius-circle", {
    type: "geojson",
    data: { type: "FeatureCollection", features: [] },
  });

  // Choropleth fill & outline
  map.addLayer({
    id: "prov-fill",
    type: "fill",
    source: "provinces",
    layout: { visibility: state.mapMode === "choropleth" ? "visible" : "none" },
    paint: {
      "fill-color": [
        "interpolate",
        ["linear"],
        ["coalesce", ["get", "quota"], 0],
        0, "#e2e8f0",
        1, "#ccfbf1",
        100, "#5eead4",
        250, "#14b8a6",
        500, "#0f766e",
        900, "#134e4a",
      ],
      "fill-opacity": 0.78,
    },
  });

  map.addLayer({
    id: "prov-line",
    type: "line",
    source: "provinces",
    layout: { visibility: state.mapMode === "choropleth" ? "visible" : "none" },
    paint: {
      "line-color": state.theme === "dark" ? "#334155" : "#ffffff",
      "line-width": 1.2,
    },
  });

  // Radius circle layers
  map.addLayer({
    id: "radius-fill",
    type: "fill",
    source: "radius-circle",
    paint: { "fill-color": "#2563eb", "fill-opacity": 0.1 },
  });

  map.addLayer({
    id: "radius-line",
    type: "line",
    source: "radius-circle",
    paint: {
      "line-color": "#2563eb",
      "line-width": 2,
      "line-dasharray": [3, 2],
    },
  });

  // Heatmap layer
  map.addLayer({
    id: "formations-heat",
    type: "heatmap",
    source: "formations-raw",
    layout: { visibility: state.mapMode === "heatmap" ? "visible" : "none" },
    paint: {
      "heatmap-weight": ["interpolate", ["linear"], ["get", "q"], 1, 0.4, 5, 1, 20, 2],
      "heatmap-intensity": ["interpolate", ["linear"], ["zoom"], 4, 0.8, 12, 2.5],
      "heatmap-color": [
        "interpolate",
        ["linear"],
        ["heatmap-density"],
        0, "rgba(0,0,0,0)",
        0.15, "#06b6d4",
        0.35, "#22c55e",
        0.6, "#eab308",
        0.8, "#f97316",
        1, "#ef4444",
      ],
      "heatmap-radius": ["interpolate", ["linear"], ["zoom"], 4, 18, 10, 30, 14, 42],
      "heatmap-opacity": 0.82,
    },
  });

  // Per-Kab/Kota cluster bubbles (visible up to zoom 10.5)
  const clusterVis = state.mapMode === "cluster" ? "visible" : "none";
  map.addLayer({
    id: "clusters",
    type: "circle",
    source: "kab-clusters",
    maxzoom: 10.5,
    layout: { visibility: clusterVis },
    paint: {
      "circle-color": [
        "step",
        ["get", "count"],
        "#0d9488",
        10, "#2563eb",
        25, "#6366f1",
        50, "#7c3aed",
      ],
      "circle-radius": [
        "interpolate",
        ["linear"],
        ["zoom"],
        4, ["step", ["get", "count"], 8, 10, 11, 25, 14, 50, 17],
        8, ["step", ["get", "count"], 13, 10, 17, 25, 21, 50, 25],
      ],
      "circle-stroke-width": 1.8,
      "circle-stroke-color": "#ffffff",
      "circle-opacity": 0.92,
    },
  });

  map.addLayer({
    id: "cluster-count",
    type: "symbol",
    source: "kab-clusters",
    maxzoom: 10.5,
    layout: {
      visibility: clusterVis,
      "text-field": ["to-string", ["get", "count"]],
      "text-size": ["interpolate", ["linear"], ["zoom"], 4, 9.5, 8, 12],
      "text-font": ["Open Sans Semibold"],
      "text-allow-overlap": false,
    },
    paint: { "text-color": "#ffffff" },
  });

  // Individual pins colored by jenis fasyankes (auto-shown when zoomed >= 10.5)
  map.addLayer({
    id: "unclustered-point",
    type: "circle",
    source: "formations-raw",
    minzoom: 10.5,
    layout: { visibility: clusterVis },
    paint: {
      "circle-color": [
        "match",
        ["get", "t"],
        "PUSKESMAS", "#059669",
        "RSUD / RS DAERAH", "#2563eb",
        "#7c3aed",
      ],
      "circle-radius": ["interpolate", ["linear"], ["zoom"], 10.5, 6, 14, 9],
      "circle-stroke-width": 1.8,
      "circle-stroke-color": "#ffffff",
    },
  });

  // Click Kab/Kota cluster -> show Kab/Kota popup with formation list + Filter & Zoom actions
  const handleClusterClick = (e) => {
    if (state.dropPinMode) return;
    const features = map.queryRenderedFeatures(e.point, { layers: ["clusters", "cluster-count"] });
    if (!features.length) return;
    const feat = features[0];
    const p = feat.properties;
    const coords = feat.geometry.coordinates;
    const kabItems = state.filtered.filter((x) => x.k === p.kab);
    showKabClusterPopup(p.kab, p.prov, p.ibukota || "", kabItems, coords);
  };

  map.on("click", "clusters", handleClusterClick);
  map.on("click", "cluster-count", handleClusterClick);

  // Hover Kab/Kota cluster -> show summary tooltip
  const handleClusterHover = (e) => {
    if (state.dropPinMode || state.mapMode !== "cluster" || !e.features?.length) return;
    const p = e.features[0].properties;
    const tip = $("mapHoverTooltip");
    tip.innerHTML = `
      <div style="font-weight:800;margin-bottom:2px">${escapeHtml(p.kab)}</div>
      <div style="font-size:11px;color:var(--text-muted);margin-bottom:4px">${p.ibukota ? `Ibukota: <strong>${escapeHtml(p.ibukota)}</strong> · ` : ""}${escapeHtml(p.prov)}</div>
      <div>Formasi: <strong>${fmtNum(p.count)}</strong> · Kuota: <strong>${fmtNum(p.quota)}</strong></div>
      <div style="font-size:11px;color:var(--text-muted);margin-top:2px">
        Puskesmas: ${fmtNum(p.c_pusk)} · RSUD: ${fmtNum(p.c_rsud)} · RSUP: ${fmtNum(p.c_rsup)}
      </div>
      <div style="font-size:10.5px;color:var(--primary);margin-top:4px">Klik untuk lihat daftar formasi / zoom</div>
    `;
    tip.style.left = `${e.point.x + 14}px`;
    tip.style.top = `${e.point.y + 14}px`;
    tip.classList.remove("hidden");
    map.getCanvas().style.cursor = "pointer";
  };

  map.on("mousemove", "clusters", handleClusterHover);
  map.on("mousemove", "cluster-count", handleClusterHover);
  map.on("mouseleave", "clusters", () => {
    $("mapHoverTooltip").classList.add("hidden");
    if (!state.dropPinMode) map.getCanvas().style.cursor = "";
  });
  map.on("mouseleave", "cluster-count", () => {
    $("mapHoverTooltip").classList.add("hidden");
    if (!state.dropPinMode) map.getCanvas().style.cursor = "";
  });

  // Click individual point -> popup + detail trigger
  map.on("click", "unclustered-point", (e) => {
    if (state.dropPinMode) return;
    const f = e.features?.[0];
    if (!f) return;
    const item = state.allItems.find((x) => x.id === f.properties.id);
    if (!item) return;
    showPinPopup(item, f.geometry.coordinates);
  });

  // Choropleth hover & click
  map.on("mousemove", "prov-fill", (e) => {
    if (state.mapMode !== "choropleth" || !e.features?.length) return;
    const p = e.features[0].properties;
    const tip = $("mapHoverTooltip");
    tip.innerHTML = `
      <div style="font-weight:800;margin-bottom:4px">${escapeHtml(p.PROVINSI)}</div>
      <div>Formasi: <strong>${fmtNum(p.count || 0)}</strong> · Kuota: <strong>${fmtNum(p.quota || 0)}</strong></div>
      <div style="font-size:11px;color:var(--text-muted);margin-top:3px">
        Puskesmas: ${fmtNum(p.q_pusk || 0)} · RSUD: ${fmtNum(p.q_rsud || 0)} · RSUP: ${fmtNum(p.q_rsup || 0)}
      </div>
      <div style="font-size:10.5px;color:var(--primary);margin-top:4px">Klik provinsi untuk memfilter</div>
    `;
    tip.style.left = `${e.point.x + 14}px`;
    tip.style.top = `${e.point.y + 14}px`;
    tip.classList.remove("hidden");
    map.getCanvas().style.cursor = "pointer";
  });

  map.on("mouseleave", "prov-fill", () => {
    $("mapHoverTooltip").classList.add("hidden");
    if (!state.dropPinMode) map.getCanvas().style.cursor = "";
  });

  map.on("click", "prov-fill", (e) => {
    if (state.dropPinMode || state.mapMode !== "choropleth" || !e.features?.length) return;
    const prov = e.features[0].properties.PROVINSI;
    $("provSelect").value = state.filters.prov === prov ? "" : prov;
    state.filters.prov = $("provSelect").value;
    applyFilters();
  });

  for (const layer of ["clusters", "cluster-count", "unclustered-point"]) {
    map.on("mouseenter", layer, () => {
      if (!state.dropPinMode) map.getCanvas().style.cursor = "pointer";
    });
    map.on("mouseleave", layer, () => {
      if (!state.dropPinMode) map.getCanvas().style.cursor = "";
    });
  }

  mapLayersReady = true;
}

function showPinPopup(item, coords) {
  if (activePopup) activePopup.remove();
  const html = `
    <div class="badge-row">
      <span class="badge ${jenisClass(item.t)}">${jenisShort(item.t)}</span>
      <span class="badge badge-neutral">${fmtNum(item.q)} kuota</span>
    </div>
    <div class="popup-title">${escapeHtml(item.s || item.j)}</div>
    <div class="popup-sub">${escapeHtml(item.u)}<br>${escapeHtml(item.k)}, ${escapeHtml(item.pr)}</div>
    <button class="btn btn-primary btn-sm" style="width:100%" onclick="window.openFormationDetail(${item.id})">Lihat Detail Formasi</button>
  `;
  activePopup = new maplibregl.Popup({ offset: 12 }).setLngLat(coords).setHTML(html).addTo(map);
}

function showKabClusterPopup(kab, prov, ibukota, items, coords) {
  if (activePopup) activePopup.remove();
  $("mapHoverTooltip").classList.add("hidden");
  const totalQuota = items.reduce((s, x) => s + x.q, 0);
  const shown = items.slice(0, 20);
  const listHtml = shown
    .map(
      (it) => `
    <div class="sibling-item" style="margin-bottom:5px" onclick="window.openFormationDetail(${it.id})">
      <div style="min-width:0">
        <div style="font-weight:700;font-size:11.5px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis">${escapeHtml(it.s || it.j)}</div>
        <div style="font-size:10.5px;color:var(--text-muted);white-space:nowrap;overflow:hidden;text-overflow:ellipsis">${escapeHtml(it.u)}</div>
      </div>
      <span class="quota-pill" style="font-size:10.5px">${fmtNum(it.q)}</span>
    </div>`
    )
    .join("");
  const kabEnc = encodeURIComponent(kab);
  const html = `
    <div style="font-weight:800;font-size:13px">${escapeHtml(kab)}</div>
    <div style="font-size:11px;color:var(--text-muted);margin-bottom:7px">${ibukota ? `Ibukota: <strong>${escapeHtml(ibukota)}</strong> · ` : ""}${escapeHtml(prov)}<br><strong>${fmtNum(items.length)}</strong> formasi (${fmtNum(totalQuota)} kuota)</div>
    <div style="display:flex;gap:6px;margin-bottom:8px">
      <button class="btn btn-primary btn-sm" style="flex:1" onclick="window.filterByKab('${kabEnc}')">Filter Kab/Kota</button>
      <button class="btn btn-outline btn-sm" style="flex:1" onclick="window.zoomToKab(${coords[1]}, ${coords[0]})">Zoom ke Pin</button>
    </div>
    <div style="max-height:200px;overflow-y:auto;padding-right:2px">${listHtml}</div>
    ${items.length > shown.length ? `<div style="font-size:10.5px;color:var(--text-muted);margin-top:4px">Menampilkan ${shown.length} dari ${fmtNum(items.length)} formasi.</div>` : ""}
  `;
  activePopup = new maplibregl.Popup({ offset: 12, maxWidth: "320px" }).setLngLat(coords).setHTML(html).addTo(map);
}

window.filterByKab = (kabEnc) => {
  const kab = decodeURIComponent(kabEnc);
  state.filters.kab = kab;
  if (activePopup) activePopup.remove();
  applyFilters();
};

window.zoomToKab = (lat, lng) => {
  if (activePopup) activePopup.remove();
  map?.flyTo({ center: [lng, lat], zoom: 11.2, duration: 700 });
};

/* ---------- Filtering & Rendering ---------- */
function applyFilters() {
  const f = state.filters;
  const kw = f.keyword.trim().toLowerCase();
  const hasPin = Boolean(f.pin);

  let out = [];
  for (const it of state.allItems) {
    if (f.onlyBookmarks && !state.bookmarks.has(it.id)) continue;
    if (f.jenis !== "ALL" && it.t !== f.jenis) continue;
    if (f.prov && it.pr !== f.prov) continue;
    if (f.kab && it.k !== f.kab) continue;
    if (f.jenjang && it.j !== f.jenjang) continue;
    if (f.spesialisasi && it.s !== f.spesialisasi) continue;
    if (f.pendidikan && it.p !== f.pendidikan) continue;
    if (kw && !it._search.includes(kw)) continue;

    if (hasPin) {
      const dist = haversineKm(f.pin.lat, f.pin.lng, it.la, it.ln);
      if (f.radiusKm > 0 && dist > f.radiusKm) continue;
      it._dist = dist;
    } else {
      it._dist = null;
    }
    out.push(it);
  }

  // Sort
  if (f.sort === "quota_desc") {
    out.sort((a, b) => b.q - a.q || a.u.localeCompare(b.u));
  } else if (f.sort === "jabatan_asc") {
    out.sort((a, b) => (a.s || a.j).localeCompare(b.s || b.j));
  } else if (f.sort === "prov_asc") {
    out.sort((a, b) => a.pr.localeCompare(b.pr) || a.k.localeCompare(b.k));
  } else if (f.sort === "distance_asc" && hasPin) {
    out.sort((a, b) => (a._dist ?? 1e9) - (b._dist ?? 1e9));
  }

  state.filtered = out;
  state.page = 1;

  const totalQuota = out.reduce((acc, x) => acc + x.q, 0);
  $("filteredCount").textContent = fmtNum(out.length);
  $("filteredQuota").textContent = fmtNum(totalQuota);
  $("mobileFabCount").textContent = fmtNum(out.length);

  renderActiveChips();
  renderCards();
  updateMapData();
}

function renderActiveChips() {
  const f = state.filters;
  const chips = [];
  if (f.keyword) chips.push({ label: `Kata kunci: "${f.keyword}"`, clear: () => { f.keyword = ""; $("keywordInput").value = ""; } });
  if (f.jenis !== "ALL") chips.push({ label: `Jenis: ${jenisShort(f.jenis)}`, clear: () => { f.jenis = "ALL"; syncJenisButtons(); } });
  if (f.prov) chips.push({ label: `Provinsi: ${f.prov}`, clear: () => { f.prov = ""; $("provSelect").value = ""; } });
  if (f.kab) chips.push({ label: `Kab/Kota: ${f.kab}`, clear: () => { f.kab = ""; } });
  if (f.jenjang) chips.push({ label: `Jenjang: ${f.jenjang}`, clear: () => { f.jenjang = ""; $("jenjangSelect").value = ""; } });
  if (f.spesialisasi) chips.push({ label: `Jabatan: ${f.spesialisasi}`, clear: () => { f.spesialisasi = ""; $("spesialisasiSelect").value = ""; } });
  if (f.pendidikan) chips.push({ label: `Pendidikan: ${f.pendidikan}`, clear: () => { f.pendidikan = ""; $("pendidikanSelect").value = ""; } });
  if (f.onlyBookmarks) chips.push({ label: `Hanya Tersimpan`, clear: () => { f.onlyBookmarks = false; $("bookmarkFilterBtn").classList.remove("active"); } });
  if (f.pin) chips.push({ label: `Pin: ${f.pin.label}${f.radiusKm > 0 ? ` (${f.radiusKm} km)` : ""}`, clear: () => clearPin() });

  const bar = $("activeChipsBar");
  $("resetFiltersBtn").classList.toggle("hidden", chips.length === 0);
  if (!chips.length) {
    bar.classList.add("hidden");
    bar.innerHTML = "";
    return;
  }

  bar.classList.remove("hidden");
  bar.innerHTML = "";
  for (const ch of chips) {
    const el = document.createElement("span");
    el.className = "filter-chip";
    el.innerHTML = `<span>${escapeHtml(ch.label)}</span><button title="Hapus filter">×</button>`;
    el.querySelector("button").addEventListener("click", () => {
      ch.clear();
      applyFilters();
    });
    bar.appendChild(el);
  }
}

function renderCards() {
  const container = $("cardsContainer");
  const totalPages = Math.max(1, Math.ceil(state.filtered.length / PAGE_SIZE));
  state.page = Math.min(state.page, totalPages);
  const start = (state.page - 1) * PAGE_SIZE;
  const slice = state.filtered.slice(start, start + PAGE_SIZE);

  $("pageInfo").textContent = `Hal ${fmtNum(state.page)} / ${fmtNum(totalPages)}`;
  $("prevPageBtn").disabled = state.page <= 1;
  $("nextPageBtn").disabled = state.page >= totalPages;

  if (!slice.length) {
    container.innerHTML = `
      <div class="empty-state">
        <p><strong>Tidak ada formasi yang cocok dengan filter ini.</strong></p>
        <p>Coba perbesar radius atau reset filter.</p>
        <button class="btn btn-primary btn-sm" id="emptyResetBtn">Reset Semua Filter</button>
      </div>
    `;
    $("emptyResetBtn")?.addEventListener("click", resetAllFilters);
    return;
  }

  const frag = document.createDocumentFragment();
  for (const it of slice) {
    const isBm = state.bookmarks.has(it.id);
    const isCmp = state.compareIds.has(it.id);
    const card = document.createElement("article");
    card.className = `formation-card${state.selectedId === it.id ? " selected" : ""}`;
    card.innerHTML = `
      <div class="card-top">
        <div class="badge-row">
          <span class="badge ${jenisClass(it.t)}">${jenisShort(it.t)}</span>
          <span class="badge ${it.pc ? "badge-exact" : "badge-neutral"}">${it.pc ? "Titik RS" : "Area Kab/Kota"}</span>
        </div>
        <div class="card-actions">
          <button class="card-icon-btn ${isCmp ? "active" : ""}" data-act="compare" title="Bandingkan">⇄</button>
          <button class="card-icon-btn ${isBm ? "active" : ""}" data-act="bookmark" title="Simpan">${isBm ? "★" : "☆"}</button>
        </div>
      </div>
      <h3 class="card-title">${escapeHtml(it.s || it.j)}</h3>
      <p class="card-jenjang">${escapeHtml(it.j)}</p>
      <p class="card-unit">${escapeHtml(it.u)}</p>
      <div class="card-loc">
        <span>${escapeHtml(it.k)}, ${escapeHtml(it.pr)}</span>
        ${it._dist !== null ? `<span class="card-dist">${it._dist.toFixed(1)} km</span>` : ""}
      </div>
      <div class="card-meta">
        <span class="quota-pill">${fmtNum(it.q)} kuota</span>
        <span class="pend-text" title="${escapeHtml(it.p)}">${escapeHtml(it.p)}</span>
      </div>
    `;

    card.addEventListener("click", (e) => {
      const btn = e.target.closest("button[data-act]");
      if (btn) {
        e.stopPropagation();
        if (btn.dataset.act === "bookmark") toggleBookmark(it.id);
        if (btn.dataset.act === "compare") toggleCompare(it.id);
        return;
      }
      openDetail(it.id, true);
    });

    frag.appendChild(card);
  }
  container.innerHTML = "";
  container.appendChild(frag);
  container.scrollTop = 0;
}

function updateMapData() {
  if (!map || !mapLayersReady) return;

  const features = state.filtered.map((it) => ({
    type: "Feature",
    geometry: { type: "Point", coordinates: [it.ln, it.la] },
    properties: { id: it.id, q: it.q, t: it.t },
  }));
  const fc = { type: "FeatureCollection", features };
  map.getSource("formations-raw")?.setData(fc);

  // Aggregate 1 cluster bubble per Kabupaten/Kota
  const kabAgg = {};
  for (const it of state.filtered) {
    const a = (kabAgg[it.k] ||= {
      kab: it.k,
      prov: it.pr,
      count: 0,
      quota: 0,
      c_pusk: 0,
      c_rsud: 0,
      c_rsup: 0,
    });
    a.count += 1;
    a.quota += it.q;
    if (it.t === "PUSKESMAS") a.c_pusk += 1;
    else if (it.t.startsWith("RSUD")) a.c_rsud += 1;
    else a.c_rsup += 1;
  }

  const kabFeatures = Object.values(kabAgg).map((a) => {
    const coord = state.kabCoords[a.kab];
    const lat = coord ? coord[0] : -2.2;
    const lng = coord ? coord[1] : 118.0;
    const ibukota = coord && coord[3] ? coord[3] : "";
    return {
      type: "Feature",
      geometry: { type: "Point", coordinates: [lng, lat] },
      properties: { ...a, ibukota },
    };
  });
  map.getSource("kab-clusters")?.setData({ type: "FeatureCollection", features: kabFeatures });

  // Aggregate per province for choropleth
  const provAgg = {};
  for (const it of state.filtered) {
    const a = (provAgg[it.pr] ||= { count: 0, quota: 0, q_pusk: 0, q_rsud: 0, q_rsup: 0 });
    a.count += 1;
    a.quota += it.q;
    if (it.t === "PUSKESMAS") a.q_pusk += it.q;
    else if (it.t.startsWith("RSUD")) a.q_rsud += it.q;
    else a.q_rsup += it.q;
  }

  const enrichedProv = {
    type: "FeatureCollection",
    features: state.provincesGeo.features.map((feat) => {
      const pName = feat.properties.PROVINSI;
      const stats = provAgg[pName] || { count: 0, quota: 0, q_pusk: 0, q_rsud: 0, q_rsup: 0 };
      return {
        ...feat,
        properties: { ...feat.properties, ...stats },
      };
    }),
  };
  map.getSource("provinces")?.setData(enrichedProv);

  // Update radius circle
  if (state.filters.pin && state.filters.radiusKm > 0) {
    map
      .getSource("radius-circle")
      ?.setData(createCircleGeoJSON(state.filters.pin.lng, state.filters.pin.lat, state.filters.radiusKm));
  } else {
    map.getSource("radius-circle")?.setData({ type: "FeatureCollection", features: [] });
  }
}

function setMapMode(mode) {
  state.mapMode = mode;
  document.querySelectorAll(".mode-btn").forEach((b) => b.classList.toggle("active", b.dataset.mode === mode));
  if (map && mapLayersReady) {
    const setVis = (id, vis) => map.getLayer(id) && map.setLayoutProperty(id, "visibility", vis ? "visible" : "none");
    setVis("clusters", mode === "cluster");
    setVis("cluster-count", mode === "cluster");
    setVis("unclustered-point", mode === "cluster");
    setVis("formations-heat", mode === "heatmap");
    setVis("prov-fill", mode === "choropleth");
    setVis("prov-line", mode === "choropleth");
  }
  $("mapHoverTooltip").classList.add("hidden");
  renderLegend();
}

function renderLegend() {
  const title = $("legendTitle");
  const body = $("legendBody");
  if (state.mapMode === "cluster") {
    title.textContent = "Klaster per Kab/Kota";
    body.innerHTML = `
      <div class="legend-row"><span class="legend-swatch" style="background:#0d9488"></span>1 – 9 formasi</div>
      <div class="legend-row"><span class="legend-swatch" style="background:#2563eb"></span>10 – 24 formasi</div>
      <div class="legend-row"><span class="legend-swatch" style="background:#6366f1"></span>25 – 49 formasi</div>
      <div class="legend-row"><span class="legend-swatch" style="background:#7c3aed"></span>≥ 50 formasi</div>
      <div class="legend-tip">Klik titik Kab/Kota untuk lihat daftar formasi, atau zoom masuk (≥10.5) untuk pin individu (Puskesmas/RSUD/RSUP).</div>
    `;
  } else if (state.mapMode === "heatmap") {
    title.textContent = "Kepadatan Kuota";
    body.innerHTML = `
      <div class="legend-gradient"></div>
      <div class="legend-grad-labels"><span>Rendah</span><span>Sedang</span><span>Tinggi</span></div>
      <div class="legend-tip">Menampilkan konsentrasi alokasi CPNS berdasarkan filter aktif.</div>
    `;
  } else {
    title.textContent = "Sebaran Kuota Provinsi";
    body.innerHTML = `
      <div class="legend-row"><span class="legend-swatch legend-swatch-sq" style="background:#ccfbf1"></span>1 – 99 kuota</div>
      <div class="legend-row"><span class="legend-swatch legend-swatch-sq" style="background:#5eead4"></span>100 – 249 kuota</div>
      <div class="legend-row"><span class="legend-swatch legend-swatch-sq" style="background:#14b8a6"></span>250 – 499 kuota</div>
      <div class="legend-row"><span class="legend-swatch legend-swatch-sq" style="background:#0f766e"></span>500 – 899 kuota</div>
      <div class="legend-row"><span class="legend-swatch legend-swatch-sq" style="background:#134e4a"></span>≥ 900 kuota</div>
      <div class="legend-tip">Arahkan kursor ke provinsi untuk statistik, klik untuk memfilter.</div>
    `;
  }
}

/* ---------- Pin & Geolocation ---------- */
function setPin(lat, lng, label, autoRadius = false) {
  state.filters.pin = { lat, lng, label };
  if (autoRadius && state.filters.radiusKm === 0) {
    state.filters.radiusKm = 50;
    $("radiusSelect").value = "50";
  }
  $("sortDistOpt").disabled = false;
  $("locationSearch").value = label;
  $("clearLocationBtn").classList.remove("hidden");

  if (pinMarker) pinMarker.remove();
  pinMarker = new maplibregl.Marker({ color: "#2563eb" }).setLngLat([lng, lat]).addTo(map);
  map.flyTo({ center: [lng, lat], zoom: state.filters.radiusKm > 0 ? 9 : 10, duration: 900 });
  applyFilters();
}

function clearPin() {
  state.filters.pin = null;
  state.filters.radiusKm = 0;
  $("radiusSelect").value = "0";
  $("locationSearch").value = "";
  $("clearLocationBtn").classList.add("hidden");
  $("sortDistOpt").disabled = true;
  if (state.filters.sort === "distance_asc") {
    state.filters.sort = "quota_desc";
    $("sortSelect").value = "quota_desc";
  }
  if (pinMarker) {
    pinMarker.remove();
    pinMarker = null;
  }
  applyFilters();
}

function toggleDropPinMode(force) {
  state.dropPinMode = typeof force === "boolean" ? force : !state.dropPinMode;
  $("dropPinBtn").classList.toggle("active", state.dropPinMode);
  $("dropPinLabel").textContent = state.dropPinMode ? "Klik lokasi di peta..." : "Atur Pin di Peta";
  if (map) map.getCanvas().style.cursor = state.dropPinMode ? "crosshair" : "";
}

/* ---------- Detail Drawer ---------- */
function openDetail(id, fly = false) {
  const it = state.allItems.find((x) => x.id === id);
  if (!it) return;
  state.selectedId = id;

  $("drawerBadges").innerHTML = `
    <span class="badge ${jenisClass(it.t)}">${it.t}</span>
    <span class="badge ${it.pc ? "badge-exact" : "badge-neutral"}">${it.pc ? "Koordinat Titik RS" : "Centroid Area Kab/Kota"}</span>
  `;
  $("drawerTitle").textContent = it.s || it.j;
  $("drawerSubtitle").textContent = `${it.j} · ${it.u}`;

  const siblings = state.allItems.filter((x) => x.k === it.k && x.id !== it.id).slice(0, 25);
  $("drawerBody").innerHTML = `
    <div class="detail-metrics">
      <div class="metric-box"><span>Alokasi CPNS</span><strong>${fmtNum(it.q)}</strong></div>
      <div class="metric-box"><span>Jenis Fasyankes</span><strong style="font-size:13px">${jenisShort(it.t)}</strong></div>
      <div class="metric-box"><span>Jarak dari Pin</span><strong>${it._dist !== null ? `${it._dist.toFixed(1)} km` : "—"}</strong></div>
    </div>

    <div class="detail-section">
      <h4>Unit Penempatan &amp; Lokasi</h4>
      <div class="detail-kv">
        <div><strong>Unit Penempatan</strong>${escapeHtml(it.u)}</div>
        ${it.su ? `<div><strong>Sub-Unit / Direktorat</strong>${escapeHtml(it.su)}</div>` : ""}
        ${it.d ? `<div><strong>Departemen / KSM</strong>${escapeHtml(it.d)}</div>` : ""}
        ${it.i ? `<div><strong>Unit Induk / Pengampu</strong>${escapeHtml(it.i)}</div>` : ""}
        <div><strong>Eselon 1</strong>${escapeHtml(it.e)}</div>
        <div><strong>Kabupaten / Kota &amp; Provinsi</strong>${escapeHtml(it.k)}, ${escapeHtml(it.pr)}</div>
        <div><strong>Koordinat (${it.pc ? "Titik RS Pusdatin" : "Area Kab/Kota"})</strong>${it.la.toFixed(5)}, ${it.ln.toFixed(5)}</div>
      </div>
    </div>

    <div class="detail-section">
      <h4>Kualifikasi Pendidikan</h4>
      <div style="font-size:13px;font-weight:600">${escapeHtml(it.p)}</div>
    </div>

    <div class="detail-section">
      <h4>Formasi Lain di ${escapeHtml(it.k)} (${siblings.length}${siblings.length === 25 ? "+" : ""})</h4>
      <div class="sibling-list">
        ${
          siblings.length
            ? siblings
                .map(
                  (s) => `
            <div class="sibling-item" onclick="window.openFormationDetail(${s.id})">
              <div>
                <div style="font-weight:600">${escapeHtml(s.s || s.j)}</div>
                <div style="font-size:11px;color:var(--text-muted)">${escapeHtml(s.u)}</div>
              </div>
              <span class="quota-pill">${fmtNum(s.q)}</span>
            </div>`
                )
                .join("")
            : `<div class="muted">Tidak ada formasi lain di kabupaten/kota ini.</div>`
        }
      </div>
    </div>
  `;

  const gmapsQuery = encodeURIComponent(`${it.u}, ${it.k}, ${it.pr}`);
  $("drawerGmapsLink").href = `https://www.google.com/maps/search/?api=1&query=${gmapsQuery}`;
  $("drawerBookmarkBtn").textContent = state.bookmarks.has(id) ? "★ Tersimpan" : "☆ Simpan";
  $("drawerCompareBtn").textContent = state.compareIds.has(id) ? "✓ Dibandingkan" : "⇄ Bandingkan";

  $("drawerBackdrop").classList.remove("hidden");
  $("detailDrawer").classList.remove("hidden");

  if (fly && map) {
    map.flyTo({ center: [it.ln, it.la], zoom: Math.max(map.getZoom(), 11), duration: 800 });
  }
}

window.openFormationDetail = (id) => openDetail(id, true);

function closeDetail() {
  $("drawerBackdrop").classList.add("hidden");
  $("detailDrawer").classList.add("hidden");
}

/* ---------- Bookmarks & Compare ---------- */
function toggleBookmark(id) {
  if (state.bookmarks.has(id)) state.bookmarks.delete(id);
  else state.bookmarks.add(id);
  localStorage.setItem("casnmap_bookmarks", JSON.stringify([...state.bookmarks]));
  updateBookmarkBadge();
  if (state.selectedId === id) {
    $("drawerBookmarkBtn").textContent = state.bookmarks.has(id) ? "★ Tersimpan" : "☆ Simpan";
  }
  if (state.filters.onlyBookmarks) applyFilters();
  else renderCards();
}

function updateBookmarkBadge() {
  $("bookmarkCountBadge").textContent = fmtNum(state.bookmarks.size);
}

function toggleCompare(id) {
  if (state.compareIds.has(id)) {
    state.compareIds.delete(id);
  } else {
    if (state.compareIds.size >= 4) {
      alert("Maksimal 4 formasi dapat dibandingkan sekaligus.");
      return;
    }
    state.compareIds.add(id);
  }
  const badge = $("compareCountBadge");
  badge.textContent = String(state.compareIds.size);
  badge.classList.toggle("hidden", state.compareIds.size === 0);
  if (state.selectedId === id) {
    $("drawerCompareBtn").textContent = state.compareIds.has(id) ? "✓ Dibandingkan" : "⇄ Bandingkan";
  }
  renderCards();
}

function openCompareModal() {
  const body = $("compareBody");
  const items = [...state.compareIds].map((id) => state.allItems.find((x) => x.id === id)).filter(Boolean);
  if (!items.length) {
    body.innerHTML = `<div class="empty-state">Belum ada formasi dipilih. Klik tombol <strong>⇄</strong> pada kartu formasi untuk membandingkan hingga 4 formasi.</div>`;
  } else {
    body.innerHTML = `<div class="compare-grid">${items
      .map(
        (it) => `
      <div class="compare-col">
        <div class="badge-row">
          <span class="badge ${jenisClass(it.t)}">${jenisShort(it.t)}</span>
          <span class="quota-pill">${fmtNum(it.q)} kuota</span>
        </div>
        <h4 style="margin:0;font-size:14px">${escapeHtml(it.s || it.j)}</h4>
        <div class="detail-kv">
          <div><strong>Jenjang</strong>${escapeHtml(it.j)}</div>
          <div><strong>Unit Penempatan</strong>${escapeHtml(it.u)}</div>
          <div><strong>Kab/Kota</strong>${escapeHtml(it.k)}</div>
          <div><strong>Provinsi</strong>${escapeHtml(it.pr)}</div>
          <div><strong>Pendidikan</strong>${escapeHtml(it.p)}</div>
          <div><strong>Jarak dari Pin</strong>${it._dist !== null ? `${it._dist.toFixed(1)} km` : "—"}</div>
        </div>
        <button class="btn btn-outline btn-sm" onclick="window.removeCompare(${it.id})">Hapus</button>
      </div>`
      )
      .join("")}</div>`;
  }
  $("compareModal").classList.remove("hidden");
}

window.removeCompare = (id) => {
  toggleCompare(id);
  openCompareModal();
};

/* ---------- Analytics Modal ---------- */
function openAnalyticsModal() {
  const items = state.filtered;
  const totalQ = items.reduce((s, x) => s + x.q, 0);
  const kabs = new Set(items.map((x) => x.k)).size;
  const provs = new Set(items.map((x) => x.pr)).size;

  $("analyticsSubtitle").textContent = `Berdasarkan ${fmtNum(items.length)} formasi aktif (${fmtNum(totalQ)} kuota)`;
  $("kpiFormations").textContent = fmtNum(items.length);
  $("kpiQuota").textContent = fmtNum(totalQ);
  $("kpiKab").textContent = fmtNum(kabs);
  $("kpiProv").textContent = fmtNum(provs);

  // Aggregations
  const byProv = {};
  const byJenis = { PUSKESMAS: 0, "RSUD / RS DAERAH": 0, "RSUP / RS VERTIKAL": 0 };
  const byJab = {};
  for (const x of items) {
    byProv[x.pr] = (byProv[x.pr] || 0) + x.q;
    byJenis[x.t] = (byJenis[x.t] || 0) + x.q;
    const jName = x.s || x.j;
    byJab[jName] = (byJab[jName] || 0) + x.q;
  }

  const topProv = Object.entries(byProv).sort((a, b) => b[1] - a[1]).slice(0, 10);
  const topJab = Object.entries(byJab).sort((a, b) => b[1] - a[1]).slice(0, 10);

  const textColor = state.theme === "dark" ? "#cbd5e1" : "#334155";
  const gridColor = state.theme === "dark" ? "rgba(148,163,184,0.14)" : "rgba(15,23,42,0.08)";

  Object.values(state.charts).forEach((c) => c?.destroy());

  state.charts.prov = new Chart($("chartTopProv"), {
    type: "bar",
    data: {
      labels: topProv.map((x) => x[0]),
      datasets: [{ label: "Kuota", data: topProv.map((x) => x[1]), backgroundColor: "#0f766e", borderRadius: 6 }],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      indexAxis: "y",
      plugins: { legend: { display: false } },
      scales: {
        x: { ticks: { color: textColor }, grid: { color: gridColor } },
        y: { ticks: { color: textColor, font: { size: 11 } }, grid: { display: false } },
      },
    },
  });

  state.charts.jenis = new Chart($("chartFasyankes"), {
    type: "doughnut",
    data: {
      labels: ["Puskesmas", "RSUD / RS Daerah", "RSUP / RS Vertikal"],
      datasets: [
        {
          data: [byJenis["PUSKESMAS"], byJenis["RSUD / RS DAERAH"], byJenis["RSUP / RS VERTIKAL"]],
          backgroundColor: ["#059669", "#2563eb", "#7c3aed"],
          borderWidth: 0,
        },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      plugins: { legend: { position: "bottom", labels: { color: textColor } } },
    },
  });

  state.charts.jab = new Chart($("chartTopJabatan"), {
    type: "bar",
    data: {
      labels: topJab.map((x) => (x[0].length > 44 ? x[0].slice(0, 44) + "…" : x[0])),
      datasets: [{ label: "Kuota", data: topJab.map((x) => x[1]), backgroundColor: "#2563eb", borderRadius: 6 }],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      indexAxis: "y",
      plugins: { legend: { display: false } },
      scales: {
        x: { ticks: { color: textColor }, grid: { color: gridColor } },
        y: { ticks: { color: textColor, font: { size: 11 } }, grid: { display: false } },
      },
    },
  });

  $("analyticsModal").classList.remove("hidden");
}

/* ---------- Table Modal & CSV Export ---------- */
function openTableModal() {
  $("tableModalCount").textContent = fmtNum(state.filtered.length);
  const rows = state.filtered.slice(0, 500);
  $("tableModalBody").innerHTML = rows
    .map(
      (it, idx) => `
    <tr onclick="document.getElementById('tableModal').classList.add('hidden'); window.openFormationDetail(${it.id})">
      <td>${idx + 1}</td>
      <td>${escapeHtml(it.j)}</td>
      <td><strong>${escapeHtml(it.s || it.j)}</strong></td>
      <td style="text-align:right;font-weight:700">${fmtNum(it.q)}</td>
      <td><span class="badge ${jenisClass(it.t)}">${jenisShort(it.t)}</span></td>
      <td>${escapeHtml(it.u)}</td>
      <td>${escapeHtml(it.k)}</td>
      <td>${escapeHtml(it.pr)}</td>
      <td>${escapeHtml(it.p)}</td>
    </tr>`
    )
    .join("");
  $("tableModal").classList.remove("hidden");
}

function exportFilteredCsv() {
  const headers = [
    "JENJANG JABATAN",
    "SPESIALISASI / RINCIAN JABATAN",
    "KUALIFIKASI PENDIDIKAN",
    "ALOKASI KEBUTUHAN CPNS",
    "ESELON 1",
    "JENIS FASYANKES",
    "UNIT INDUK / PENGAMPU",
    "UNIT PENEMPATAN",
    "SUB-UNIT / DIREKTORAT",
    "DEPARTEMEN / KSM",
    "KAB/KOTA",
    "PROVINSI",
  ];
  const esc = (v) => `"${String(v ?? "").replace(/"/g, '""')}"`;
  const lines = [headers.map(esc).join(",")];
  for (const x of state.filtered) {
    lines.push([x.j, x.s, x.p, x.q, x.e, x.t, x.i, x.u, x.su, x.d, x.k, x.pr].map(esc).join(","));
  }
  const blob = new Blob(["\uFEFF" + lines.join("\r\n")], { type: "text/csv;charset=utf-8;" });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = `casn_kemkes_filtered_${state.filtered.length}.csv`;
  a.click();
  URL.revokeObjectURL(a.href);
}

/* ---------- Theme & Basemap Switching (Instant visibility toggle — zero layer loss!) ---------- */
function setBasemap(bm) {
  state.basemap = bm;
  localStorage.setItem("casnmap_basemap", bm);
  document.querySelectorAll(".bm-btn").forEach((b) => b.classList.toggle("active", b.dataset.basemap === bm));
  syncBasemapTheme();
}

function syncBasemapTheme() {
  if (!map || !mapLayersReady) return;
  const bm = state.basemap;
  const setVis = (id, vis) => map.getLayer(id) && map.setLayoutProperty(id, "visibility", vis ? "visible" : "none");
  setVis("base-light", bm === "light");
  setVis("base-dark", bm === "dark");
  setVis("base-sat", bm === "satellite");
  setVis("base-sat-labels", bm === "satellite");
  if (map.getLayer("prov-line")) {
    map.setPaintProperty("prov-line", "line-color", bm === "dark" ? "#334155" : "#ffffff");
  }
}

function applyTheme(theme, syncMap = true) {
  state.theme = theme;
  document.documentElement.setAttribute("data-theme", theme);
  localStorage.setItem("casnmap_theme", theme);
  $("themeIconMoon").classList.toggle("hidden", theme === "dark");
  $("themeIconSun").classList.toggle("hidden", theme !== "dark");

  // Jika basemap bukan satelit, ikut selaraskan dengan tema Terang/Gelap
  if (syncMap && state.basemap !== "satellite") {
    setBasemap(theme === "dark" ? "dark" : "light");
  } else if (syncMap) {
    syncBasemapTheme();
  }
}

/* ---------- Helpers & Event Binding ---------- */
function syncJenisButtons() {
  document.querySelectorAll(".pill-btn").forEach((b) => {
    b.classList.toggle("active", b.dataset.jenis === state.filters.jenis);
  });
}

function resetAllFilters() {
  state.filters.keyword = "";
  state.filters.jenis = "ALL";
  state.filters.prov = "";
  state.filters.kab = "";
  state.filters.jenjang = "";
  state.filters.spesialisasi = "";
  state.filters.pendidikan = "";
  state.filters.onlyBookmarks = false;
  $("keywordInput").value = "";
  $("provSelect").value = "";
  $("jenjangSelect").value = "";
  $("spesialisasiSelect").value = "";
  $("pendidikanSelect").value = "";
  $("bookmarkFilterBtn").classList.remove("active");
  syncJenisButtons();
  clearPin();
}

function bindEvents() {
  let kwTimer = null;
  $("keywordInput").addEventListener("input", (e) => {
    clearTimeout(kwTimer);
    kwTimer = setTimeout(() => {
      state.filters.keyword = e.target.value;
      applyFilters();
    }, 140);
  });

  document.querySelectorAll(".pill-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      state.filters.jenis = btn.dataset.jenis;
      syncJenisButtons();
      applyFilters();
    });
  });

  $("provSelect").addEventListener("change", (e) => {
    state.filters.prov = e.target.value;
    applyFilters();
  });

  $("jenjangSelect").addEventListener("change", (e) => {
    state.filters.jenjang = e.target.value;
    applyFilters();
  });

  $("spesialisasiSelect").addEventListener("change", (e) => {
    state.filters.spesialisasi = e.target.value;
    applyFilters();
  });

  $("pendidikanSelect").addEventListener("change", (e) => {
    state.filters.pendidikan = e.target.value;
    applyFilters();
  });

  $("sortSelect").addEventListener("change", (e) => {
    state.filters.sort = e.target.value;
    applyFilters();
  });

  $("radiusSelect").addEventListener("change", (e) => {
    state.filters.radiusKm = Number(e.target.value);
    applyFilters();
  });

  // Location autocomplete (local 496 Kab/Kota — instant!)
  const locInput = $("locationSearch");
  const locDrop = $("locationDropdown");
  const kabEntries = Object.entries(state.kabCoords);

  locInput.addEventListener("input", () => {
    const q = locInput.value.trim().toLowerCase();
    if (!q) {
      locDrop.classList.add("hidden");
      return;
    }
    const matches = kabEntries
      .filter(([kab, info]) => kab.toLowerCase().includes(q) || info[2].toLowerCase().includes(q))
      .slice(0, 12);

    if (!matches.length) {
      locDrop.innerHTML = `<div class="ac-item" style="color:var(--text-muted)">Kab/Kota tidak ditemukan</div>`;
    } else {
      locDrop.innerHTML = matches
        .map(([kab, info]) => `<div class="ac-item" data-kab="${escapeHtml(kab)}"><span>${escapeHtml(kab)}</span><span class="ac-prov">${escapeHtml(info[2])}</span></div>`)
        .join("");
      locDrop.querySelectorAll(".ac-item[data-kab]").forEach((el) => {
        el.addEventListener("click", () => {
          const kab = el.dataset.kab;
          const [lat, lng] = state.kabCoords[kab];
          locDrop.classList.add("hidden");
          setPin(lat, lng, kab, true);
        });
      });
    }
    locDrop.classList.remove("hidden");
  });

  document.addEventListener("click", (e) => {
    if (!e.target.closest(".location-search-wrap")) locDrop.classList.add("hidden");
  });

  $("clearLocationBtn").addEventListener("click", clearPin);

  $("gpsBtn").addEventListener("click", () => {
    if (!navigator.geolocation) {
      alert("Browser tidak mendukung geolokasi.");
      return;
    }
    navigator.geolocation.getCurrentPosition(
      (pos) => setPin(pos.coords.latitude, pos.coords.longitude, "Lokasi Saya (GPS)", true),
      () => alert("Izin lokasi ditolak atau gagal mendeteksi GPS.")
    );
  });

  $("dropPinBtn").addEventListener("click", () => toggleDropPinMode());
  $("resetViewBtn").addEventListener("click", () => {
    map?.flyTo({ center: INDONESIA_CENTER, zoom: INDONESIA_ZOOM, duration: 800 });
  });

  document.querySelectorAll(".mode-btn").forEach((b) => {
    b.addEventListener("click", () => setMapMode(b.dataset.mode));
  });

  document.querySelectorAll(".bm-btn").forEach((b) => {
    b.classList.toggle("active", b.dataset.basemap === state.basemap);
    b.addEventListener("click", () => setBasemap(b.dataset.basemap));
  });

  $("bigBoundaryBtn").addEventListener("click", () => {
    state.showBigBoundary = !state.showBigBoundary;
    $("bigBoundaryBtn").classList.toggle("active", state.showBigBoundary);
    if (map && map.getLayer("big-kab-line")) {
      map.setLayoutProperty("big-kab-line", "visibility", state.showBigBoundary ? "visible" : "none");
    }
  });

  $("toggleLegendBtn").addEventListener("click", () => {
    const body = $("legendBody");
    const isHidden = body.classList.toggle("hidden");
    $("toggleLegendBtn").textContent = isHidden ? "+" : "−";
  });

  $("prevPageBtn").addEventListener("click", () => {
    if (state.page > 1) {
      state.page -= 1;
      renderCards();
    }
  });
  $("nextPageBtn").addEventListener("click", () => {
    const total = Math.ceil(state.filtered.length / PAGE_SIZE);
    if (state.page < total) {
      state.page += 1;
      renderCards();
    }
  });

  $("themeToggleBtn").addEventListener("click", () => applyTheme(state.theme === "dark" ? "light" : "dark", true));
  $("resetFiltersBtn").addEventListener("click", resetAllFilters);
  $("exportCsvBtn").addEventListener("click", exportFilteredCsv);
  $("tableExportBtn").addEventListener("click", exportFilteredCsv);

  $("bookmarkFilterBtn").addEventListener("click", () => {
    state.filters.onlyBookmarks = !state.filters.onlyBookmarks;
    $("bookmarkFilterBtn").classList.toggle("active", state.filters.onlyBookmarks);
    applyFilters();
  });

  $("analyticsBtn").addEventListener("click", openAnalyticsModal);
  $("compareBtn").addEventListener("click", openCompareModal);
  $("clearCompareBtn").addEventListener("click", () => {
    state.compareIds.clear();
    $("compareCountBadge").classList.add("hidden");
    openCompareModal();
    renderCards();
  });

  $("viewTableBtn").addEventListener("click", openTableModal);
  $("viewCardBtn").addEventListener("click", () => $("tableModal").classList.add("hidden"));

  $("closeDrawerBtn").addEventListener("click", closeDetail);
  $("drawerBackdrop").addEventListener("click", closeDetail);
  $("drawerBookmarkBtn").addEventListener("click", () => state.selectedId && toggleBookmark(state.selectedId));
  $("drawerCompareBtn").addEventListener("click", () => state.selectedId && toggleCompare(state.selectedId));

  document.querySelectorAll(".modal-close").forEach((btn) => {
    btn.addEventListener("click", () => $(btn.dataset.close).classList.add("hidden"));
  });

  document.querySelectorAll(".modal").forEach((m) => {
    m.addEventListener("click", (e) => {
      if (e.target === m) m.classList.add("hidden");
    });
  });

  // Escape closes drawers, modals, drop-pin mode
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") {
      closeDetail();
      toggleDropPinMode(false);
      document.querySelectorAll(".modal").forEach((m) => m.classList.add("hidden"));
      locDrop.classList.add("hidden");
    }
  });

  // Mobile sidebar toggle
  $("mobileToggleListBtn").addEventListener("click", () => {
    const sb = $("sidebar");
    const open = sb.classList.toggle("mobile-open");
    $("mobileToggleListBtn").innerHTML = open
      ? "Lihat Peta"
      : `Lihat Daftar (<span id="mobileFabCount">${fmtNum(state.filtered.length)}</span>)`;
  });
}

init().catch((err) => {
  console.error(err);
  $("loadingOverlay").innerHTML = `<p style="color:#dc2626;font-weight:700">Gagal memuat data: ${escapeHtml(err.message)}</p><p class="muted">Jalankan melalui local HTTP server (mis. python -m http.server 8080 di folder web/).</p>`;
});
