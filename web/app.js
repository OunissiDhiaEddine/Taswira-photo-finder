"use strict";

const $ = (id) => document.getElementById(id);
const el = (tag, props = {}, ...children) => {
  const node = Object.assign(document.createElement(tag), props);
  node.append(...children);
  return node;
};
const svg = (paths) => {
  const t = document.createElement("template");
  t.innerHTML = `<svg viewBox="0 0 24 24" aria-hidden="true">${paths}</svg>`;
  return t.content.firstChild;
};
const ICON = {
  folder: '<path d="M4 7a2 2 0 0 1 2-2h3.5l2 2H18a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2z"/>',
  photos: '<rect x="3" y="5" width="18" height="14" rx="3"/><circle cx="9" cy="10.5" r="1.6"/><path d="m4 17 5-4.5 3.5 3 3-2.5L20 17"/>',
  spark: '<path d="M12 3v4M12 17v4M3 12h4M17 12h4M6 6l2.5 2.5M15.5 15.5 18 18M18 6l-2.5 2.5M8.5 15.5 6 18"/>',
  refresh: '<path d="M20 11a8 8 0 0 0-14.5-4L4 9M4 4v5h5M4 13a8 8 0 0 0 14.5 4L20 15M20 20v-5h-5"/>',
  similar: '<rect x="4" y="4" width="11" height="11" rx="2.5"/><path d="M9 20h8.500a2.5 2.5 0 0 0 2.5-2.5V9"/>',
  close: '<path d="M6 6l12 12M18 6 6 18"/>',
};
const CHIPS = [
  "sunset by the sea", "montagnes enneigées", "قطة", "a laptop on a desk",
  "vieilles voitures", "غروب الشمس", "people walking", "une route dans la forêt", "شلال",
];

let status = { count: 0, job: {}, folders: [] };
let shown = [];       // photos currently on screen, in order, for the lightbox
let lightboxAt = -1;
let searchToken = 0;

// ---- API --------------------------------------------------------------------

async function api(path, options) {
  const response = await fetch(path, options);
  if (!response.ok) {
    let detail = response.statusText;
    try { detail = (await response.json()).detail || detail; } catch {}
    throw new Error(detail);
  }
  return response.json();
}
const post = (path, body) =>
  api(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body || {}) });

function toast(message) {
  const node = el("div", { className: "toast", textContent: message });
  $("toasts").append(node);
  setTimeout(() => node.remove(), 4500);
}

// ---- photo tiles ------------------------------------------------------------

function tile(photo, i, withScore) {
  const img = el("img", { alt: photo.name, loading: "lazy", decoding: "async" });
  img.src = `api/thumb/${photo.id}?s=640&v=${photo.v}`;
  img.onload = () => img.classList.add("loaded");
  const info = el("div", { className: "tile-info" });
  if (withScore) info.append(el("b", { textContent: photo.score.toFixed(2) }));
  info.append(photo.name);
  const like = el("button", { className: "tile-like", type: "button", title: "Find similar photos" }, svg(ICON.similar));
  like.setAttribute("aria-label", "Find similar photos");
  like.onclick = (event) => { event.stopPropagation(); go({ like: photo.id }); };
  const node = el("div", { className: "tile", tabIndex: 0 }, img, info, like);
  node.setAttribute("role", "button");
  node.setAttribute("aria-label", `Open ${photo.name}`);
  node.style.setProperty("--r", Math.min(Math.max(photo.ratio || 1.5, 0.5), 2.4));
  node.style.setProperty("--i", Math.min(i, 24));
  const index = shown.push(photo) - 1;
  node.onclick = () => openLightbox(index);
  node.onkeydown = (event) => { if (event.key === "Enter" || event.key === " ") { event.preventDefault(); openLightbox(index); } };
  return node;
}

function fill(grid, photos, withScore) {
  grid.classList.toggle("few", photos.length <= 4);
  grid.replaceChildren(...photos.map((p, i) => tile(p, i, withScore)));
}

function skeleton(grid, n = 6) {
  grid.classList.remove("few");
  grid.replaceChildren(...Array.from({ length: n }, (_, i) => {
    const node = el("div", { className: "tile skeleton" });
    node.style.setProperty("--r", [1.5, 1.33, 0.8, 1.6, 1.33, 1.5][i % 6]);
    return node;
  }));
}

// ---- views ------------------------------------------------------------------

function show(view) {
  for (const id of ["welcome", "home", "results"]) $(id).hidden = id !== view;
  window.scrollTo({ top: 0 });
}

async function renderHome() {
  if (!status.count) return show("welcome");
  show("home");
  shown = [];
  const { photos } = await api("api/browse?limit=60");
  fill($("browse"), photos, false);
}

function head(title, sub, seedUrl) {
  const text = el("div", {}, el("h1", { textContent: title }), el("p", { textContent: sub }));
  const nodes = seedUrl ? [el("img", { className: "seed", src: seedUrl, alt: "" }), text] : [text];
  $("results-head").replaceChildren(...nodes);
}

function renderResults(data, title, seedUrl) {
  shown = [];
  $("more").hidden = true;
  $("more-row").hidden = true;
  if (data.confident) {
    head(title, data.best.length === 1 ? "1 best match" : `${data.best.length} best matches`, seedUrl);
    fill($("best"), data.best, true);
    if (data.more.length) {
      $("more-row").hidden = false;
      $("show-more").textContent = `Show ${data.more.length} weaker matches`;
      $("show-more").onclick = () => {
        $("more-row").hidden = true;
        $("more").hidden = false;
        fill($("more"), data.more, true);
      };
    }
  } else {
    head(title, "No strong match in your library. These are the closest photos.", seedUrl);
    $("best").replaceChildren();
    $("more").hidden = false;
    fill($("more"), data.more.slice(0, 4), true);
    if (!data.more.length) $("more").replaceChildren(el("p", { className: "none", textContent: "Nothing to show yet." }));
  }
}

async function run(title, seedUrl, request) {
  const token = ++searchToken;
  show("results");
  head(title, status.model_ready ? "Searching…" : "Waking up the search model. The first search takes a moment…", seedUrl);
  $("more").hidden = true;
  $("more-row").hidden = true;
  skeleton($("best"));
  try {
    const data = await request();
    if (token === searchToken) renderResults(data, title, seedUrl);
    status.model_ready = true;
  } catch (error) {
    if (token !== searchToken) return;
    $("best").replaceChildren();
    head(title, error.message, seedUrl);
  }
}

const searchText = (query) => run(query, null, () => api(`api/search?q=${encodeURIComponent(query)}`));
const searchLike = (id) => run("Similar photos", `api/thumb/${id}?s=320`, () => api(`api/similar/${id}`));

function searchUpload(file) {
  if (!status.count) return toast("Add some photos to your library first.");
  history.replaceState(null, "", "#");
  $("q").value = "";
  syncClear();
  const body = new FormData();
  body.append("file", file);
  run(`Similar to ${file.name || "your photo"}`, URL.createObjectURL(file), () => api("api/similar", { method: "POST", body }));
}

// ---- routing: #q=… and #like=… keep back/forward working ---------------------

function go(state) {
  const hash = new URLSearchParams(state).toString();
  if (location.hash.slice(1) === hash) route(); else location.hash = hash;
}

function route() {
  closeLightbox();
  const params = new URLSearchParams(location.hash.slice(1));
  const query = params.get("q"), like = params.get("like");
  $("q").value = query || "";
  syncClear();
  if (!status.count) return show("welcome");
  if (query) searchText(query);
  else if (like) searchLike(like);
  else renderHome();
}

const syncClear = () => { $("clear").hidden = !$("q").value; };

// ---- lightbox ---------------------------------------------------------------

function openLightbox(index) {
  const photo = shown[index];
  if (!photo) return;
  lightboxAt = index;
  $("lb-img").src = `api/photo/${photo.id}?v=${photo.v}`;
  $("lb-img").alt = photo.name;
  $("lb-name").textContent = photo.name;
  $("lb-path").textContent = photo.path;
  $("lb-score").textContent = photo.score ? `match ${photo.score.toFixed(3)}` : "";
  $("lb-reveal").hidden = !status.mac;
  $("lb-prev").hidden = index === 0;
  $("lb-next").hidden = index === shown.length - 1;
  $("lightbox").hidden = false;
  document.body.style.overflow = "hidden";
}

function closeLightbox() {
  if ($("lightbox").hidden) return;
  $("lightbox").hidden = true;
  $("lb-img").removeAttribute("src");
  document.body.style.overflow = "";
}

// ---- library ----------------------------------------------------------------

function action(icon, title, hint, onclick, primary) {
  const node = el("button", { className: "action" + (primary ? " primary" : ""), type: "button", onclick },
    svg(ICON[icon]), el("span", {}, title, el("small", { textContent: hint })));
  node.disabled = !!status.job.running;
  return node;
}

function actions(primaryFirst) {
  const list = [];
  if (status.mac) list.push(action("folder", "Choose a folder…", "Any folder of photos on this Mac", pickFolder, primaryFirst));
  if (status.mac) list.push(action("photos", "Use my Photos library", "The library of the Photos app", () => index({ source: "photos" })));
  if (!status.has_demo || !status.count) list.push(action("spark", "Try with 50 demo photos", "Free-licence photos, downloaded once", () => index({ source: "demo" }), primaryFirst && !status.mac));
  return list;
}

function progress(node) {
  const job = status.job;
  node.hidden = !job.running;
  if (!job.running) return;
  const known = job.total > 0;
  const fillBar = el("div", { className: "fill" + (known ? "" : " unknown") });
  if (known) fillBar.style.width = `${Math.round((job.done / job.total) * 100)}%`;
  node.replaceChildren(el("div", { className: "track" }, fillBar),
    el("div", { textContent: known ? `${job.phase} · ${job.done} of ${job.total}` : job.phase }));
}

function renderLibrary() {
  const n = status.count.toLocaleString();
  $("lib-count").textContent = status.job.running ? "Indexing…" : status.count ? `${n} photos` : "Library";
  $("open-library").classList.toggle("busy", !!status.job.running);
  $("stat-count").textContent = n;
  progress($("drawer-progress"));
  progress($("welcome-progress"));
  $("welcome-actions").replaceChildren(...actions(true));
  const list = actions(false);
  if (status.folders.length) list.push(action("refresh", "Refresh", "Pick up new, changed and deleted photos", () => index({ source: "refresh" })));
  $("drawer-actions").replaceChildren(...list);
  $("folders").replaceChildren(...(status.folders.length ? status.folders.map((folder) => {
    const remove = el("button", { className: "icon-btn", type: "button", title: "Remove from library" }, svg(ICON.close));
    remove.onclick = async () => {
      await api(`api/folder?folder=${encodeURIComponent(folder)}`, { method: "DELETE" });
      await refresh();
      route();
    };
    return el("li", {}, el("span", { textContent: folder, title: folder }), remove);
  }) : [el("li", { className: "empty", textContent: "No folders yet." })]));
  const gpu = status.device === "cpu" ? "the processor" : "the graphics chip";
  $("fine").textContent = `Photos never leave this computer. Running on ${gpu}. Taswira ${status.version}.`;
}

async function refresh() {
  status = await api("api/status");
  renderLibrary();
  return status;
}

let polling = false;
async function poll() {
  if (polling) return;
  polling = true;
  let before = status.count;
  try {
    while ((await refresh()).job.running) {
      if (status.count !== before && !$("home").hidden) { before = status.count; renderHome(); }
      await new Promise((resolve) => setTimeout(resolve, 600));
    }
  } finally { polling = false; }
  if (status.job.error) toast(status.job.error);
  else if (status.job.message) toast(`Library updated: ${status.job.message}.`);
  route();
}

async function index(request) {
  try {
    await post("api/index", request);
    poll();
  } catch (error) { toast(error.message); }
}

async function pickFolder() {
  try {
    const { folder } = await post("api/pick-folder");
    if (folder) index({ source: "folder", folder });
  } catch (error) { toast(error.message); }
}

const drawer = (open) => { $("drawer").hidden = $("scrim").hidden = !open; };

// ---- events -----------------------------------------------------------------

$("search").onsubmit = (event) => {
  event.preventDefault();
  const query = $("q").value.trim();
  if (query) go({ q: query }); else location.hash = "";
  $("q").blur();
};
$("q").oninput = syncClear;
$("clear").onclick = () => { $("q").value = ""; syncClear(); $("q").focus(); };
$("file").onchange = (event) => { const file = event.target.files[0]; if (file) searchUpload(file); event.target.value = ""; };
$("open-library").onclick = () => drawer(true);
$("close-library").onclick = $("scrim").onclick = () => drawer(false);
$("path-form").onsubmit = (event) => {
  event.preventDefault();
  const folder = $("path").value.trim();
  if (folder) { index({ source: "folder", folder }); $("path").value = ""; }
};
$("lb-close").onclick = closeLightbox;
$("lb-prev").onclick = () => openLightbox(lightboxAt - 1);
$("lb-next").onclick = () => openLightbox(lightboxAt + 1);
$("lb-similar").onclick = () => go({ like: shown[lightboxAt].id });
$("lb-reveal").onclick = () => post(`api/reveal/${shown[lightboxAt].id}`).catch((error) => toast(error.message));
$("lightbox").onclick = (event) => { if (event.target === $("lightbox") || event.target === $("lb-img")) closeLightbox(); };

addEventListener("hashchange", route);
addEventListener("scroll", () => document.querySelector(".bar").classList.toggle("scrolled", scrollY > 8), { passive: true });
addEventListener("keydown", (event) => {
  if (!$("lightbox").hidden) {
    if (event.key === "Escape") closeLightbox();
    if (event.key === "ArrowLeft" && lightboxAt > 0) openLightbox(lightboxAt - 1);
    if (event.key === "ArrowRight" && lightboxAt < shown.length - 1) openLightbox(lightboxAt + 1);
  } else if (event.key === "Escape") drawer(false);
  else if (event.key === "/" && document.activeElement !== $("q") && document.activeElement !== $("path")) { event.preventDefault(); $("q").focus(); }
});

let dragDepth = 0;
const hasFiles = (event) => [...(event.dataTransfer?.types || [])].includes("Files");
addEventListener("dragenter", (event) => { if (hasFiles(event)) { dragDepth++; $("drop").hidden = false; } });
addEventListener("dragleave", () => { if (--dragDepth <= 0) { dragDepth = 0; $("drop").hidden = true; } });
addEventListener("dragover", (event) => { if (hasFiles(event)) event.preventDefault(); });
addEventListener("drop", (event) => {
  event.preventDefault();
  dragDepth = 0;
  $("drop").hidden = true;
  const file = [...event.dataTransfer.files].find((f) => f.type.startsWith("image/") || /\.hei[cf]$/i.test(f.name));
  if (file) searchUpload(file);
});
addEventListener("paste", (event) => {
  const file = [...(event.clipboardData?.files || [])].find((f) => f.type.startsWith("image/"));
  if (file) searchUpload(file);
});

$("chips").replaceChildren(...CHIPS.map((text) => {
  const chip = el("button", { className: "chip", type: "button", textContent: text, dir: "auto" });
  chip.onclick = () => go({ q: text });
  return chip;
}));

if ("serviceWorker" in navigator) navigator.serviceWorker.register("sw.js").catch(() => {});

refresh().then(() => { route(); if (status.job.running) poll(); }).catch((error) => toast(error.message));
