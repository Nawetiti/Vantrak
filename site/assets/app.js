// Vantrak — application d'une seule page, sans dépendance.
const TZ = "Europe/Paris";
const $app = document.getElementById("app");
const store = {
  get(k, d) { try { return JSON.parse(localStorage.getItem("vk:" + k)) ?? d; } catch { return d; } },
  set(k, v) { localStorage.setItem("vk:" + k, JSON.stringify(v)); },
};
const prefs = {
  favs: new Set(store.get("favs", [])),
  zones: new Set(store.get("zones", [])),
  cats: new Set(store.get("cats", [])),
  onlyFavs: store.get("onlyFavs", false),
  spoilers: store.get("spoilers", false), // true = masquer les résultats
  save() {
    store.set("favs", [...this.favs]); store.set("zones", [...this.zones]); store.set("cats", [...this.cats]);
    store.set("onlyFavs", this.onlyFavs); store.set("spoilers", this.spoilers);
  },
};
const D = { series: {}, list: [], events: [], next: [], articles: [], meta: {}, detail: {} };
const ZONES = ["Europe", "Amérique du Nord", "Asie", "Moyen-Orient", "Amérique du Sud", "Océanie", "Afrique", "Monde"];

// ------------------------------------------------------------------ outils
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const safeUrl = (u) => (/^https?:\/\//.test(u || "") ? u : "#");
const fmt = (opts) => new Intl.DateTimeFormat("fr-FR", { timeZone: TZ, ...opts });
const F = {
  time: fmt({ hour: "2-digit", minute: "2-digit" }),
  day: fmt({ weekday: "long", day: "numeric", month: "long" }),
  dayShort: fmt({ weekday: "short" }),
  dnum: fmt({ day: "numeric" }),
  dm: fmt({ day: "numeric", month: "short" }),
  month: fmt({ month: "long", year: "numeric" }),
  key: fmt({ year: "numeric", month: "2-digit", day: "2-digit" }),
};
const parisKey = (d) => { const p = F.key.formatToParts(d); const g = (t) => p.find((x) => x.type === t).value; return `${g("year")}-${g("month")}-${g("day")}`; };
const dateOnly = (s) => new Date(s + "T12:00:00Z"); // une date sans heure, lue comme le jour même partout
const ts = (iso) => Date.parse(iso);
const now = () => Date.now();
function range(a, b) {
  const A = dateOnly(a), B = dateOnly(b || a);
  if (a === b || !b) return F.dm.format(A);
  if (A.getUTCMonth() === B.getUTCMonth()) return `${F.dnum.format(A)}–${F.dm.format(B)}`;
  return `${F.dm.format(A)} – ${F.dm.format(B)}`;
}
const cap = (s) => s.charAt(0).toUpperCase() + s.slice(1);
const color = (sid) => D.series[sid]?.color || "#eceef1";
const sname = (sid) => D.series[sid]?.name || sid;
const KIND = { practice: "EL", qualifying: "Q", sprint: "SPR", race: "GO", other: "•", event: "•" };
const kindLabel = (k, name) => (k === "practice" ? (name.match(/\d/) ? "EL" + name.match(/\d/)[0] : "EL") : KIND[k] || "•");
const icon = {
  go: '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"><path d="m9 6 6 6-6 6"/></svg>',
  star: '<svg width="18" height="18" viewBox="0 0 24 24" fill="currentColor"><path d="m12 2.8 2.8 5.8 6.3.9-4.6 4.4 1.1 6.3L12 17.2l-5.6 3 1.1-6.3L2.9 9.5l6.3-.9z"/></svg>',
  starO: '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="m12 2.8 2.8 5.8 6.3.9-4.6 4.4 1.1 6.3L12 17.2l-5.6 3 1.1-6.3L2.9 9.5l6.3-.9z"/></svg>',
};

function visible(sid, zone) {
  const s = D.series[sid];
  if (!s) return false;
  if (prefs.onlyFavs && prefs.favs.size && !prefs.favs.has(sid)) return false;
  if (prefs.cats.size && !prefs.cats.has(s.category)) return false;
  if (prefs.zones.size && !prefs.zones.has(zone || s.zone)) return false;
  return true;
}

async function getJSON(path) {
  const r = await fetch(path, { cache: "no-cache" });
  if (!r.ok) throw new Error(path + " " + r.status);
  return r.json();
}
async function detail(sid) {
  if (!D.detail[sid]) D.detail[sid] = await getJSON(`data/series/${sid}.json`);
  return D.detail[sid];
}

// ------------------------------------------------------------------ navigation avec transitions
function go() {
  const run = () => route().catch((e) => { $app.innerHTML = `<div class="empty">Impossible de charger les données.<br><span class="faint">${esc(e.message)}</span></div>`; });
  if (document.startViewTransition && !matchMedia("(prefers-reduced-motion: reduce)").matches) document.startViewTransition(run);
  else run();
}
window.addEventListener("hashchange", () => { go(); window.scrollTo({ top: 0 }); });

async function route() {
  const [, page = "", arg] = location.hash.split("/");
  document.querySelectorAll("[data-nav]").forEach((a) => a.setAttribute("aria-current", a.dataset.nav === (page || "home") || (page === "serie" && a.dataset.nav === "series") ? "page" : "false"));
  const views = { "": home, calendrier: calendar, series: seriesList, serie: () => serie(arg), course: () => course(arg), abonnements: subs };
  const html = await (views[page] || home)();
  $app.innerHTML = html + footer();
  stagger();
  tick(true);
}
function stagger() { $app.querySelectorAll(".in").forEach((el, i) => el.style.setProperty("--i", Math.min(i, 18))); }
const footer = () => `<footer class="foot"><span>Données mises à jour ${D.meta.generated ? "le " + fmt({ day: "numeric", month: "long", hour: "2-digit", minute: "2-digit" }).format(new Date(D.meta.generated)) : ""}</span><span>Heures de Paris</span><span>Sources : OpenF1, Jolpica, NASCAR, Wikipédia, flux RSS des sites</span></footer>`;

// ------------------------------------------------------------------ filtres partagés
function filters(opts = {}) {
  const cats = [...new Set(Object.values(D.series).map((s) => s.category))].sort((a, b) => a.localeCompare(b, "fr"));
  const z = ZONES.filter((zz) => Object.values(D.series).some((s) => s.zone === zz) || D.list.some((e) => e.z === zz));
  const chip = (group, v, on, label = v) => `<button class="chip" data-filter="${group}" data-v="${esc(v)}" aria-pressed="${on}">${esc(label)}</button>`;
  return `<div class="toolbar">
    ${opts.search ? `<input class="search" type="search" placeholder="Chercher une série, un circuit, un pays…" value="${esc(opts.q || "")}" data-search aria-label="Recherche">` : ""}
    <div class="chips" role="group" aria-label="Favoris et zones">
      ${prefs.favs.size ? chip("favs", "1", prefs.onlyFavs, "★ Mes séries") : ""}
      ${z.map((v) => chip("zones", v, prefs.zones.has(v))).join("")}
    </div>
    <div class="chips" role="group" aria-label="Disciplines">${cats.map((v) => chip("cats", v, prefs.cats.has(v))).join("")}</div>
  </div>`;
}
document.addEventListener("click", (ev) => {
  const f = ev.target.closest("[data-filter]");
  if (f) {
    const { filter, v } = f.dataset;
    if (filter === "favs") prefs.onlyFavs = !prefs.onlyFavs;
    else { const set = prefs[filter]; set.has(v) ? set.delete(v) : set.add(v); }
    prefs.save(); go(); return;
  }
  const st = ev.target.closest("[data-star]");
  if (st) {
    ev.preventDefault();
    const id = st.dataset.star;
    prefs.favs.has(id) ? prefs.favs.delete(id) : prefs.favs.add(id);
    prefs.save();
    st.setAttribute("aria-pressed", prefs.favs.has(id));
    st.innerHTML = prefs.favs.has(id) ? icon.star : icon.starO;
    return;
  }
  const un = ev.target.closest("[data-unveil]");
  if (un) { un.closest(".spoiler").classList.remove("hide"); return; }
  const day = ev.target.closest("[data-day]");
  if (day) { homeDay = day.dataset.day; go(); return; }
  const tab = ev.target.closest("[data-tab]");
  if (tab) {
    const box = tab.closest("[data-tabs]");
    box.querySelectorAll("[data-tab]").forEach((b) => b.setAttribute("aria-pressed", b === tab));
    box.querySelectorAll("[data-pane]").forEach((p) => (p.hidden = p.dataset.pane !== tab.dataset.tab));
  }
});
let searchQ = "";
document.addEventListener("input", (ev) => {
  if (ev.target.matches("[data-search]")) {
    searchQ = ev.target.value;
    clearTimeout(ev.target._t);
    ev.target._t = setTimeout(() => { const pos = ev.target.selectionStart; route().then(() => { const s = $app.querySelector("[data-search]"); if (s) { s.focus(); s.setSelectionRange(pos, pos); } }); }, 180);
  }
  if (ev.target.matches("[data-spoilers]")) { prefs.spoilers = ev.target.checked; prefs.save(); }
});

// ------------------------------------------------------------------ compte à rebours
function countdown(target) {
  return `<div class="count" data-count="${target}" aria-live="off">${["j", "h", "min", "s"].map((u) => `<div><b class="mono" data-u="${u}">--</b><span>${u === "j" ? "jours" : u === "h" ? "heures" : u}</span></div>`).join("")}</div>`;
}
function tick(first) {
  document.querySelectorAll("[data-count]").forEach((el) => {
    let d = Math.max(0, Math.floor((+el.dataset.count - now()) / 1000));
    const v = { j: Math.floor(d / 86400), h: Math.floor((d % 86400) / 3600), min: Math.floor((d % 3600) / 60), s: d % 60 };
    for (const [u, n] of Object.entries(v)) {
      const b = el.querySelector(`[data-u="${u}"]`);
      const t = String(n).padStart(2, "0");
      if (b.textContent !== t) { b.textContent = t; if (!first) { b.classList.remove("tick"); void b.offsetWidth; b.classList.add("tick"); } }
    }
    if (d === 0 && !el.dataset.done) { el.dataset.done = 1; setTimeout(go, 1500); }
  });
}
setInterval(() => tick(false), 1000);

// ------------------------------------------------------------------ éléments communs
function sessionRow(it, i = 0) {
  const s = ts(it.start), e = ts(it.end), n = now();
  const state = n >= s && n < e ? "now" : e < n ? "past" : "";
  const t = it.allDay ? "Horaire à venir" : F.time.format(new Date(s));
  const link = it.url ? "#/course/" + it.url.split("#/course/")[1] : "#/";
  return `<a class="row in ${state}" style="--c:${esc(it.color)};--i:${i}" href="${esc(link)}">
    <div class="row-time">${it.allDay ? "—" : esc(t)}<small>${state === "now" ? '<span class="tag live-t">En piste</span>' : esc(kindLabel(it.kind, it.session || ""))}</small></div>
    <div class="row-main"><div class="row-title">${esc(it.session || it.title)}</div>
    <div class="row-sub"><span class="serie-name" style="--c:${esc(it.color)}">${esc(it.series)}</span> · ${esc(it.title)}${it.country ? " · " + esc(it.country) : ""}</div></div>
    <span class="row-go">${icon.go}</span></a>`;
}
function eventRow(e, i = 0) {
  const past = e.b < parisKey(new Date());
  const tags = [e.st ? `<span class="tag ${e.st === "Annulée" ? "bad" : "warn"}">${esc(e.st)}</span>` : "", e.ex ? '<span class="tag">Hors championnat</span>' : ""].join(" ");
  const win = past && e.w && !prefs.spoilers ? ` · <span class="faint">🏁 ${esc(e.w)}</span>` : "";
  return `<a class="row in ${past ? "past" : ""}" style="--c:${color(e.s)};--i:${i}" href="#/course/${esc(e.id)}">
    <div class="row-time">${esc(range(e.a, e.b))}<small>${esc(F.dayShort.format(dateOnly(e.a)))}</small></div>
    <div class="row-main"><div class="row-title">${esc(e.t)} ${tags}</div>
    <div class="row-sub"><span class="serie-name" style="--c:${color(e.s)}">${esc(sname(e.s))}</span> · ${esc([e.c, e.co].filter(Boolean).join(", "))}${win}</div></div>
    <span class="row-go">${icon.go}</span></a>`;
}
function articleCard(a, i = 0) {
  const when = a.ts ? fmt({ day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" }).format(new Date(a.ts * 1000)) : "";
  return `<a class="card art in ${a.image ? "" : "noimg"}" style="--i:${i}" href="${esc(safeUrl(a.link))}" target="_blank" rel="noopener">
    <div><div class="src">${esc(a.source)} · ${esc(when)}</div><h4>${esc(a.title)}</h4></div>
    ${a.image ? `<img src="${esc(safeUrl(a.image))}" alt="" loading="lazy" referrerpolicy="no-referrer" onerror="this.parentNode.classList.add('noimg');this.remove()">` : ""}</a>`;
}

// ------------------------------------------------------------------ accueil : que regarder ?
let homeDay = null;
const nextEv = () => { const t = parisKey(new Date()); return D.list.find((e) => e.a >= t && visible(e.s, e.z)); };
function itemsVisible() { return D.next.filter((it) => visible(it.sid, D.events.find((e) => e.id === it.url.split("#/course/")[1])?.z)); }
async function home() {
  const items = itemsVisible();
  const n = now();
  const live = items.filter((it) => !it.allDay && ts(it.start) <= n && ts(it.end) > n);
  const upcoming = items.filter((it) => !it.allDay && ts(it.start) > n);
  const nx = upcoming[0];
  let hero;
  if (live.length) {
    const it = live[0];
    hero = `<section class="card hero in" style="--c:${esc(it.color)}"><div class="hero-glow"></div>
      <span class="live">En piste maintenant</span>
      <h1 class="h-xl">${esc(it.series)}</h1>
      <div class="hero-meta">${esc(it.session)} · ${esc(it.title)} · fin vers ${esc(F.time.format(new Date(ts(it.end))))}</div>
      ${live.length > 1 ? `<div class="btn-row">${live.slice(1, 5).map((l) => `<a class="btn" href="#/course/${esc(l.url.split("#/course/")[1])}"><span class="serie-name" style="--c:${esc(l.color)}">${esc(l.series)}</span> ${esc(l.session)}</a>`).join("")}</div>` : ""}
      ${nx ? `<div class="btn-row"><span class="muted">Ensuite : <b>${esc(nx.series)}</b> ${esc(nx.session)} à ${esc(F.time.format(new Date(ts(nx.start))))}</span></div>` : ""}
    </section>`;
  } else if (nx) {
    hero = `<section class="card hero in" style="--c:${esc(nx.color)}"><div class="hero-glow"></div>
      <div class="eyebrow">Prochain départ · ${esc(cap(F.day.format(new Date(ts(nx.start)))))} à ${esc(F.time.format(new Date(ts(nx.start))))}</div>
      <div class="hero-row"><div><h1 class="h-xl">${esc(nx.series)}</h1>
      <div class="hero-meta">${esc(nx.session)} · ${esc(nx.title)}${nx.country ? " · " + esc(nx.country) : ""}</div></div>
      ${countdown(ts(nx.start))}</div>
      <div class="btn-row"><a class="btn primary" href="#/course/${esc(nx.url.split("#/course/")[1])}">Voir le week-end</a></div>
    </section>`;
  } else if (nextEv()) {
    const e = nextEv(), c = color(e.s);
    hero = `<section class="card hero in" style="--c:${esc(c)}"><div class="hero-glow"></div>
      <div class="eyebrow">Prochaine épreuve · ${esc(cap(F.day.format(dateOnly(e.a))))}</div>
      <div class="hero-row"><div><h1 class="h-xl">${esc(sname(e.s))}</h1>
      <div class="hero-meta">${esc(e.t)} · ${esc([e.c, e.co].filter(Boolean).join(", "))}</div></div>
      ${countdown(ts(e.f || e.a + "T00:00:00Z"))}</div>
      <div class="btn-row"><a class="btn primary" href="#/course/${esc(e.id)}">Voir l'épreuve</a></div>
    </section>`;
  } else {
    hero = `<section class="card hero in"><div class="eyebrow">Trêve</div><h1 class="h-xl">Rien en piste pour l'instant</h1><div class="hero-meta">Les prochaines dates sont dans le calendrier.</div><div class="btn-row"><a class="btn primary" href="#/calendrier">Ouvrir le calendrier</a></div></section>`;
  }

  // frise des 7 prochains jours
  const days = [...Array(7)].map((_, i) => parisKey(new Date(n + i * 864e5)));
  const byDay = Object.fromEntries(days.map((d) => [d, []]));
  for (const it of items) {
    if (it.allDay) {
      for (const d of days) if (it.start.slice(0, 10) <= d && it.end.slice(0, 10) >= d) byDay[d].push(it);
    } else {
      const k = parisKey(new Date(ts(it.start)));
      if (byDay[k]) byDay[k].push(it);
    }
  }
  if (!homeDay || !byDay[homeDay]) homeDay = days.find((d) => byDay[d].some((it) => it.allDay || ts(it.end) > n)) || days[0];
  const strip = `<div class="strip in" role="group" aria-label="Les 7 prochains jours">${days.map((d, i) => {
    const date = dateOnly(d);
    const ser = [...new Set(byDay[d].map((x) => x.color))].slice(0, 12);
    return `<button class="strip-day ${i === 0 ? "today" : ""}" data-day="${d}" aria-pressed="${d === homeDay}">
      <b>${i === 0 ? "Auj." : esc(F.dayShort.format(date))}</b><strong>${esc(F.dnum.format(date))}</strong>
      <div class="bars">${ser.map((c) => `<i style="--c:${esc(c)}"></i>`).join("")}</div></button>`;
  }).join("")}</div>`;
  const dayItems = byDay[homeDay].slice().sort((a, b) => (a.allDay ? -1 : 0) - (b.allDay ? -1 : 0) || ts(a.start) - ts(b.start));
  const dayList = dayItems.length ? `<div class="rows">${dayItems.map(sessionRow).join("")}</div>` : `<div class="card empty">Aucune séance ce jour-là avec ces filtres.</div>`;

  // rattrapage : épreuves terminées ces 10 derniers jours
  const today = parisKey(new Date());
  const since = parisKey(new Date(n - 10 * 864e5));
  const recent = D.list.filter((e) => e.b < today && e.b >= since && visible(e.s, e.z)).sort((a, b) => b.b.localeCompare(a.b));
  const arts = D.articles.filter((a) => true).slice(0, 6);

  return `${hero}
  ${filters()}
  <section class="section"><div class="section-head"><h2 class="h-l">Que regarder ?</h2><span class="faint">${esc(cap(F.day.format(dateOnly(homeDay))))}</span></div>${strip}<div style="margin-top:12px">${dayList}</div></section>
  <section class="section"><div class="section-head"><h2 class="h-l">Rattrapage</h2><span class="faint">10 derniers jours</span></div>
    ${recent.length ? `<div class="rows">${recent.slice(0, 12).map(eventRow).join("")}</div>` : '<div class="card empty">Pas de course ces derniers jours avec ces filtres.</div>'}</section>
  ${arts.length ? `<section class="section"><div class="section-head"><h2 class="h-l">À lire</h2></div><div class="grid grid-2">${arts.map(articleCard).join("")}</div></section>` : ""}`;
}

// ------------------------------------------------------------------ calendrier complet
async function calendar() {
  const today = parisKey(new Date());
  const showPast = location.hash.includes("passees");
  const q = searchQ.trim().toLowerCase();
  const list = D.list.filter((e) => visible(e.s, e.z) && (showPast || e.b >= today) &&
    (!q || [e.t, e.c, e.co, sname(e.s), e.z].join(" ").toLowerCase().includes(q)));
  const groups = {};
  for (const e of list) (groups[e.a.slice(0, 7)] ||= []).push(e);
  const body = Object.entries(groups).map(([m, evs]) => `<div class="day-head"><b>${esc(cap(F.month.format(dateOnly(m + "-15"))))}</b><span>${evs.length} épreuve${evs.length > 1 ? "s" : ""}</span></div><div class="rows">${evs.map(eventRow).join("")}</div>`).join("");
  return `<div class="eyebrow">Saison</div><h1 class="h-xl" style="margin-top:8px">Calendrier</h1>
    ${filters({ search: true, q: searchQ })}
    <div class="btn-row" style="margin:0 0 6px"><a class="btn" href="${showPast ? "#/calendrier" : "#/calendrier/passees"}">${showPast ? "Masquer les courses passées" : "Afficher aussi les courses passées"}</a><span class="muted" style="align-self:center">${list.length} épreuves</span></div>
    ${body || '<div class="card empty">Aucune épreuve avec ces filtres.</div>'}`;
}

// ------------------------------------------------------------------ séries
async function seriesList() {
  const by = {};
  for (const s of Object.values(D.series)) if (!prefs.cats.size || prefs.cats.has(s.category)) (by[s.category] ||= []).push(s);
  const nextOf = (s) => D.list.find((e) => e.id === s.next);
  return `<div class="eyebrow">${Object.keys(D.series).length} championnats</div><h1 class="h-xl" style="margin-top:8px">Séries</h1>
  <p class="muted">Touche l'étoile pour suivre une série : l'accueil peut n'afficher que tes favorites.</p>
  ${filters()}
  ${Object.entries(by).sort().map(([cat, list]) => `<section class="section"><div class="section-head"><h2 class="h-m eyebrow" style="font-size:12px">${esc(cat)}</h2></div>
    <div class="grid grid-3">${list.sort((a, b) => a.name.localeCompare(b.name, "fr")).map((s, i) => {
      const nx = nextOf(s);
      return `<a class="card serie-card in" style="--c:${esc(s.color)};--i:${i}" href="#/serie/${esc(s.id)}">
        <div style="display:flex;align-items:center;gap:8px"><h3>${esc(s.name)}</h3>
        <button class="star" data-star="${esc(s.id)}" aria-pressed="${prefs.favs.has(s.id)}" aria-label="Suivre ${esc(s.name)}">${prefs.favs.has(s.id) ? icon.star : icon.starO}</button></div>
        <div class="next">${nx ? `Prochaine : <b>${esc(nx.t)}</b> · ${esc(range(nx.a, nx.b))}` : "Saison terminée ou calendrier à venir"}</div>
        <div class="faint" style="font-size:12px">${esc(s.zone)} · ${s.count} épreuves${s.sessions ? " · horaires des séances" : ""}</div></a>`;
    }).join("")}</div></section>`).join("")}`;
}

const stTable = (rows) => `<table class="table"><tbody>${rows.map((r) => `<tr><td class="pos">${r.pos}</td><td>${esc(r.name)}${r.team ? `<span class="team">${esc(r.team)}</span>` : ""}</td><td class="pts">${esc(r.points)}</td></tr>`).join("")}</tbody></table>`;
function standingsBlock(st) {
  if (!st?.length) return "";
  return `<section class="section"><div class="section-head"><h2 class="h-l">Classements</h2></div>
  <div class="card" style="padding:14px" data-tabs>
    <div class="tabs">${st.map((t, i) => `<button class="chip" data-tab="${i}" aria-pressed="${i === 0}">${esc(t.title)}</button>`).join("")}</div>
    ${st.map((t, i) => `<div data-pane="${i}" ${i ? "hidden" : ""} class="spoiler ${prefs.spoilers ? "hide" : ""}">${stTable(t.rows.slice(0, 10))}${t.rows.length > 10 ? `<details class="more-rows"><summary>Voir les ${t.rows.length - 10} suivants</summary>${stTable(t.rows.slice(10))}</details>` : ""}
    <div class="unveil"><button data-unveil>Afficher le classement</button></div></div>`).join("")}
  </div></section>`;
}

async function serie(id) {
  const d = await detail(id);
  const s = D.series[id] || d.series;
  const today = parisKey(new Date());
  const evs = d.events.map((e) => D.list.find((x) => x.id === e.id) || null).filter(Boolean);
  const nx = evs.find((e) => e.b >= today);
  return `<section class="band in" style="--c:${esc(s.color)}">
      <div style="display:flex;align-items:center;gap:10px"><span class="eyebrow">${esc(s.category)} · ${esc(s.zone)}</span>
      <button class="star" data-star="${esc(id)}" aria-pressed="${prefs.favs.has(id)}" aria-label="Suivre ${esc(s.name)}">${prefs.favs.has(id) ? icon.star : icon.starO}</button></div>
      <h1 class="h-xl" style="margin-top:6px">${esc(s.name)}</h1>
      ${nx ? `<div class="hero-row" style="margin-top:14px"><div class="hero-meta">Prochaine épreuve<br><b style="color:var(--ink);font-size:18px">${esc(nx.t)}</b><br>${esc(range(nx.a, nx.b))} · ${esc([nx.c, nx.co].filter(Boolean).join(", "))}</div>${countdown(ts(nx.f || nx.a + "T00:00:00Z"))}</div>
      <div class="btn-row"><a class="btn primary" href="#/course/${esc(nx.id)}">Programme du week-end</a><a class="btn" href="ics/${esc(id)}.ics">S'abonner au calendrier</a></div>` : '<p class="muted">Pas de prochaine épreuve connue pour l\'instant.</p>'}
    </section>
    ${standingsBlock(d.standings)}
    <section class="section"><div class="section-head"><h2 class="h-l">Saison</h2><span class="faint">${evs.length} épreuves</span></div>
      <div class="rows">${evs.map(eventRow).join("")}</div></section>
    ${d.articles?.length ? `<section class="section"><div class="section-head"><h2 class="h-l">Articles</h2></div><div class="grid grid-2">${d.articles.slice(0, 10).map(articleCard).join("")}</div></section>` : ""}`;
}

// ------------------------------------------------------------------ un week-end de course
async function course(id) {
  const lite = D.list.find((e) => e.id === id);
  if (!lite) return '<div class="card empty">Épreuve introuvable. <a href="#/calendrier">Retour au calendrier</a></div>';
  const d = await detail(lite.s);
  const e = d.events.find((x) => x.id === id) || {};
  const s = D.series[lite.s];
  const n = now();
  const sessions = (e.sessions || []).filter((x) => /^\d{4}/.test(x.start || ""));
  let lastDay = "";
  const sesHtml = sessions.map((x, i) => {
    const st = ts(x.start), en = x.end ? ts(x.end) : st + 3600e3;
    const state = n >= st && n < en ? "now" : en < n ? "past" : "";
    const dk = parisKey(new Date(st));
    const head = dk !== lastDay ? `<div class="day-head"><b>${esc(cap(F.day.format(new Date(st))))}</b></div>` : "";
    lastDay = dk;
    const res = x.results?.length ? `<div class="spoiler ${prefs.spoilers ? "hide" : ""}"><table class="table"><tbody>${x.results.map((r) => `<tr><td class="pos">${r.pos}</td><td>${esc(r.name)}${r.team ? `<span class="team">${esc(r.team)}</span>` : ""}</td><td class="pts">${esc(r.info || "")}</td></tr>`).join("")}</tbody></table><div class="unveil"><button data-unveil>Afficher le résultat</button></div></div>` : "";
    return `${head}<details class="card session in" style="--i:${i}" ${state === "now" || (res && i === sessions.length - 1) ? "open" : ""}>
      <summary class="session-head"><span class="kind ${x.kind === "race" ? "race" : ""}">${esc(kindLabel(x.kind, x.name))}</span>
        <div><div class="h-m">${esc(x.name)} ${x.cancelled ? '<span class="tag bad">Annulée</span>' : ""}${state === "now" ? ' <span class="tag live-t">En piste</span>' : ""}</div>
        <div class="faint" style="font-size:13px">${res ? `${x.results.length} premiers` : state === "past" ? "Résultat pas encore disponible" : ""}</div></div>
        <div class="when">${esc(F.time.format(new Date(st)))}<small>heure de Paris</small></div>
        ${res ? `<span class="chev">${icon.go}</span>` : ""}</summary>
      ${res ? `<div class="session-body">${res}</div>` : ""}</details>`;
  }).join("");
  const winners = (e.winners || []).length ? `<section class="section"><div class="section-head"><h2 class="h-l">Vainqueurs</h2></div>
    <div class="card spoiler ${prefs.spoilers ? "hide" : ""}" style="padding:6px 14px"><table class="table"><tbody>${e.winners.map((w) => `<tr><td style="width:34%" class="muted">${esc(w.label)}</td><td>${esc(w.value)}</td></tr>`).join("")}</tbody></table><div class="unveil"><button data-unveil>Afficher les vainqueurs</button></div></div></section>` : "";
  const first = sessions[0] ? ts(sessions[0].start) : ts(e.start + "T00:00:00Z");
  return `<section class="band in" style="--c:${esc(s.color)}">
      <a class="eyebrow" href="#/serie/${esc(s.id)}">← ${esc(s.name)}</a>
      <h1 class="h-xl" style="margin-top:10px">${esc(e.title)}</h1>
      <div class="hero-row" style="margin-top:12px"><div class="hero-meta">${esc(range(e.start, e.end))} · ${esc([e.circuit, e.location && e.location !== e.circuit ? e.location : "", e.country].filter(Boolean).join(", "))}
        ${e.status ? ` <span class="tag warn">${esc(e.status)}</span>` : ""}${e.note ? `<br><span class="faint">${esc(e.note)}</span>` : ""}</div>
        ${first > n ? countdown(first) : ""}</div>
      <div class="btn-row"><a class="btn" href="ics/${esc(s.id)}.ics">Ajouter à mon calendrier</a>
        <label class="switch"><input type="checkbox" data-spoilers ${prefs.spoilers ? "checked" : ""} onchange="location.reload()"> Sans spoiler</label></div>
    </section>
    <section class="section"><div class="section-head"><h2 class="h-l">Programme</h2>${sessions.length ? "" : '<span class="faint">horaires pas encore publiés</span>'}</div>
      ${sessions.length ? `<div class="sessions">${sesHtml}</div>` : `<div class="card empty">Le championnat n'a pas encore publié les horaires de cette épreuve, ou aucune source gratuite ne les donne. Ils s'ajoutent ici tout seuls dès qu'ils sont disponibles.<br>Les dates et les vainqueurs s'affichent dès qu'ils sont connus.</div>`}</section>
    ${winners}
    ${d.articles?.length ? `<section class="section"><div class="section-head"><h2 class="h-l">Articles ${esc(s.name)}</h2></div><div class="grid grid-2">${d.articles.slice(0, 6).map(articleCard).join("")}</div></section>` : ""}`;
}

// ------------------------------------------------------------------ alertes et widget
async function subs() {
  const base = new URL(".", location.href);
  const webcal = (p) => "webcal://" + base.host + base.pathname + p;
  const list = Object.values(D.series).sort((a, b) => (prefs.favs.has(b.id) - prefs.favs.has(a.id)) || a.name.localeCompare(b.name, "fr"));
  return `<div class="eyebrow">Ne rien rater</div><h1 class="h-xl" style="margin-top:8px">Alertes</h1>
  <p class="muted" style="max-width:60ch">Abonne-toi au calendrier d'une série : chaque séance s'ajoute à l'app Calendrier de ton iPhone, avec une alerte 30 minutes avant. Il se met à jour tout seul.</p>
  <div class="btn-row"><a class="btn primary" href="${esc(webcal("ics/tout.ics"))}">S'abonner à toutes les courses</a></div>
  <section class="section"><div class="section-head"><h2 class="h-l">Par série</h2></div>
    <div class="rows">${list.map((s, i) => `<a class="row in" style="--c:${esc(s.color)};--i:${i}" href="${esc(webcal(`ics/${s.id}.ics`))}">
      <div class="row-time">${prefs.favs.has(s.id) ? "★" : ""}</div><div class="row-main"><div class="row-title">${esc(s.name)}</div><div class="row-sub">${esc(s.category)} · ${s.upcoming} épreuves à venir</div></div><span class="row-go">${icon.go}</span></a>`).join("")}</div></section>
  <section class="section card" style="padding:20px"><h2 class="h-m">Sur l'écran d'accueil</h2>
    <p class="muted">Dans Safari, touche Partager puis « Sur l'écran d'accueil » : Vantrak s'ouvre alors comme une app, en plein écran.</p>
    <label class="switch" style="margin-top:6px"><input type="checkbox" data-spoilers ${prefs.spoilers ? "checked" : ""}> Mode sans spoiler : masquer les résultats et classements tant que je ne les ai pas ouverts</label>
  </section>`;
}

// ------------------------------------------------------------------ démarrage
(async function start() {
  try {
    const [series, list, next, articles, meta] = await Promise.all([
      getJSON("data/series.json"), getJSON("data/events.json"), getJSON("data/next.json"),
      getJSON("data/articles.json").catch(() => []), getJSON("data/meta.json").catch(() => ({})),
    ]);
    for (const s of series) D.series[s.id] = s;
    D.list = list; D.events = list; D.next = next.items || []; D.articles = articles; D.meta = meta;
    await route();
  } catch (e) {
    $app.innerHTML = `<div class="card empty">Impossible de charger les données.<br><span class="faint">${esc(e.message)}</span></div>`;
  }
  if ("serviceWorker" in navigator) navigator.serviceWorker.register("sw.js").catch(() => {});
})();
