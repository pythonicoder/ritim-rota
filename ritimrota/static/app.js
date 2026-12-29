import { applyLanguage, lang, setText, t } from "./i18n.js";

const $ = (id) => document.getElementById(id);

/** Safe DOM builder: text is always added as text, never parsed as HTML. */
function el(tag, props = {}, ...children) {
  const node = Object.assign(document.createElement(tag), props);
  node.append(...children.filter((c) => c != null));
  return node;
}

const hhmm = (iso) => iso.slice(11, 16);
const km = (m) => (m < 1000 ? `${m} m` : `${(m / 1000).toLocaleString(lang, { maximumFractionDigits: 1 })} km`);
function duration(min) {
  const h = Math.floor(min / 60), m = min % 60;
  return [h && `${h} ${t("unit.hour")}`, (m || !h) && `${m} ${t("unit.minute")}`].filter(Boolean).join(" ");
}

/** An error that can be shown again in another language. */
class AppError extends Error {
  constructor(code, params, fallback) {
    super(code);
    this.text = () => t(`error.${code}`, params, fallback ?? t("error.unknown"));
  }
}
const errorText = (error) => error.text ?? (() => t("error.unknown"));

async function api(path, options) {
  let response;
  try {
    response = await fetch(path, options);
  } catch {
    throw new AppError("offline");
  }
  const body = await response.json().catch(() => ({}));
  if (response.ok) return body;
  throw new AppError(body.code ?? "unknown", body.params);
}

/* ---------- Map ---------- */
const map = L.map("map", { zoomControl: false }).setView([41.0, 29.0], 12);
L.control.zoom({ position: "topright" }).addTo(map);
L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
  maxZoom: 19,
  attribution: '© <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>',
}).addTo(map);
const routeLayer = L.layerGroup().addTo(map);
const pickLayer = L.layerGroup().addTo(map);

const pin = (text, extra = "", size = 30) =>
  L.divIcon({ className: `pin ${extra}`, html: text, iconSize: [size, size] });

/* ---------- Form ---------- */
let picked = null;
let plan = null;
const placeName = (place) => place.name || t("result.picked_point");
const setHint = (key) => setText("place-hint", () => t(key));

function pick(lat, lon, hint) {
  picked = { lat, lon };
  $("place").value = "";
  setHint(hint);
  pickLayer.clearLayers();
  L.marker([lat, lon], { icon: pin("", "start", 22) }).addTo(pickLayer);
}
map.on("click", (e) => {
  if (!plan) pick(e.latlng.lat, e.latlng.wrap().lng, "hint.map");
});
$("place").addEventListener("input", () => {
  picked = null;
  pickLayer.clearLayers();
  setHint("hint.default");
});
$("locate").addEventListener("click", () => {
  setHint("hint.locating");
  navigator.geolocation.getCurrentPosition(
    ({ coords }) => {
      pick(coords.latitude, coords.longitude, "hint.located");
      map.setView([coords.latitude, coords.longitude], 15);
    },
    () => setHint("hint.locate_failed"),
    { timeout: 10000 },
  );
});

const showMinutes = () => setText("minutes-out", () => duration(+$("minutes").value));
$("minutes").addEventListener("input", showMinutes);
showMinutes();

function showError(id, build) {
  setText(id, build ?? (() => ""));
  $(id).hidden = !build;
}

const checked = (name) => document.querySelector(`input[name=${name}]:checked`).value;

function setBusy(busy) {
  $("submit").disabled = busy;
  setText("submit", () => t(busy ? "form.busy" : "form.submit"));
}
setBusy(false);

$("form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const interests = [...document.querySelectorAll("#interests input:checked")].map((i) => i.value);
  const place = $("place").value.trim();
  if (!place && !picked) return showError("error", () => t("error.no_place"));
  if (!interests.length) return showError("error", () => t("error.no_interest"));
  showError("error");
  setBusy(true);
  try {
    await createWalk({
      ...(picked ?? { place }),
      minutes: +$("minutes").value,
      interests,
      pace: checked("pace"),
      music: checked("music"),
      lang,
      round_trip: $("round-trip").checked,
      start_at: $("start-at").value || null,
    });
  } catch (error) {
    showError("error", errorText(error));
  } finally {
    setBusy(false);
  }
});

async function createWalk(body) {
  const created = await api("/api/walks", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  remember(created);
  history.pushState(null, "", `?walk=${created.id}`);
  showPlan(created);
}

/* ---------- Recent walks (this browser only) ---------- */
function recent() {
  try { return JSON.parse(localStorage.getItem("walks")) ?? []; } catch { return []; }
}
function remember({ id, start, stats }) {
  const entry = { id, name: start.name, minutes: stats.total_minutes };
  localStorage.setItem("walks", JSON.stringify([entry, ...recent()].slice(0, 5)));
}
function renderHistory() {
  const items = recent();
  $("history").hidden = !items.length;
  $("history").querySelector("ul").replaceChildren(
    ...items.map(({ id, name, minutes }) => el("li", {}, el("a", { href: `?walk=${encodeURIComponent(id)}`, textContent: [name || t("result.picked_point"), minutes && duration(minutes)].filter(Boolean).join(", ") }))),
  );
}

/* ---------- Result ---------- */
function stopItem(stop, index) {
  const { poi } = stop;
  const facts = [
    t(`category.${poi.category}`),
    t("stop.duration", { time: duration(Math.round((new Date(stop.leave) - new Date(stop.begin)) / 60000)) }),
    ...stop.reasons.map((code) => t(`reason.${code}`, {}, code)),
    stop.hours_estimated && t("stop.hours_unknown"),
  ].filter(Boolean);
  const link = poi.wikipedia ?? poi.website;
  const name = el("button", { type: "button", textContent: `${index + 1}. ${poi.name}` });
  name.addEventListener("click", () => map.setView([poi.lat, poi.lon], 17));
  const drop = el("button", { type: "button", className: "drop", textContent: t("stop.replace") });
  drop.setAttribute("aria-label", t("stop.replace_label", { place: poi.name }));
  drop.addEventListener("click", () => replaceStop(poi.id, drop));
  return el("li", { className: "stop" },
    el("time", { textContent: hhmm(stop.begin) }),
    el("div", {},
      el("h3", {}, name),
      el("p", {}, facts.join(" · "), link ? " · " : null,
        link ? el("a", { href: link, target: "_blank", rel: "noopener", textContent: t(poi.wikipedia ? "stop.wikipedia" : "stop.website") }) : null)),
    drop);
}

const genreName = (leg) => t(`genre.${leg.genre}`, {}, leg.genre);

function legItem(leg, index) {
  const button = el("button", { type: "button", disabled: !leg.track },
    t(plan.stops[index] ? "leg.walk" : "leg.return", { time: duration(leg.minutes), distance: km(leg.distance_m) }),
    el("small", { textContent: leg.track ? `♪ ${leg.track.artist}: ${leg.track.title}` : `♪ ${genreName(leg)}` }));
  button.addEventListener("click", () => player.play(index));
  return el("li", { className: "leg" }, button);
}

async function replaceStop(id, button) {
  button.disabled = true;
  button.textContent = t("stop.replacing");
  showError("result-error");
  try {
    await createWalk({
      ...plan.request,
      lang,
      start_at: plan.start_at,
      exclude: [...plan.request.exclude, id],
    });
  } catch (error) {
    showError("result-error", errorText(error));
    button.disabled = false;
    button.textContent = t("stop.replace");
  }
}

/** Everything in the result panel that depends on the language. */
function renderPlanText() {
  const { stats, weather, start, stops, legs } = plan;
  $("title").textContent = t("result.title", { place: placeName(start), count: stops.length, time: duration(stats.total_minutes) });
  $("summary").textContent = [
    t("result.summary", { from: hhmm(plan.start_at), to: hhmm(plan.end_at), distance: km(stats.distance_m) }),
    weather && `${t(`weather.${weather.condition}`)}, ${Math.round(weather.temperature)}°C.`,
    t("result.candidates", { count: stats.candidates }),
  ].filter(Boolean).join(" ");
  $("warnings").replaceChildren(...plan.warnings.map((code) => el("li", { textContent: t(`warning.${code}`, {}, code) })));
  $("stops").replaceChildren(...legs.flatMap((leg, i) => [legItem(leg, i), stops[i] && stopItem(stops[i], i)].filter(Boolean)));
}

function showPlan(next) {
  player.stop();
  plan = next;
  const { start, stops, legs } = plan;
  $("form").hidden = true;
  $("result").hidden = false;
  showError("result-error");
  renderPlanText();

  $("gpx").href = `/api/walks/${plan.id}/gpx`;
  const spots = stops.map(({ poi }) => `${poi.lat},${poi.lon}`);
  const origin = `${start.lat},${start.lon}`;
  const destination = plan.request.round_trip ? origin : spots.pop();
  $("gmaps").href = `https://www.google.com/maps/dir/?${new URLSearchParams({
    api: 1, travelmode: "walking", origin, destination, waypoints: spots.slice(0, 9).join("|"),
  })}`;

  pickLayer.clearLayers();
  routeLayer.clearLayers();
  const lines = legs.map((leg) => L.polyline(leg.geometry, { color: "#24439b", weight: 5, opacity: 0.85 }).addTo(routeLayer));
  L.marker([start.lat, start.lon], { icon: pin("", "start", 22), title: t("result.start") }).addTo(routeLayer);
  stops.forEach(({ poi }, i) => {
    L.marker([poi.lat, poi.lon], { icon: pin(i + 1), title: poi.name })
      .bindTooltip(el("span", { textContent: poi.name })).addTo(routeLayer);
  });
  const small = innerWidth <= 860;
  map.fitBounds(L.featureGroup(lines).getBounds(), {
    paddingTopLeft: [40, 40], paddingBottomRight: [40, small ? 30 : 180],
  });
  player.load(lines);
  document.querySelector(".panel").scrollTop = 0;
  if (small) scrollTo(0, 0);
}

function showForm() {
  player.stop();
  plan = null;
  picked = null;
  setHint("hint.default");
  routeLayer.clearLayers();
  $("player").hidden = true;
  document.body.classList.remove("has-player");
  $("result").hidden = true;
  $("form").hidden = false;
  renderHistory();
}
$("back").addEventListener("click", () => { history.pushState(null, "", "./"); showForm(); });
$("share").addEventListener("click", async () => {
  try {
    await navigator.clipboard.writeText(location.href);
    setText("share", () => t("result.copied"));
  } catch {
    setText("share", () => t("result.copy_failed"));
  }
  setTimeout(() => setText("share", () => t("result.share")), 2000);
});
setText("share", () => t("result.share"));

/* ---------- Cassette player: the orange marker walks the route as the song plays ---------- */
const player = (() => {
  const audio = $("audio");
  let lines = [], index = -1, walker = null, frame = 0;

  const playable = (from, step) => {
    for (let i = from; i >= 0 && i < (plan?.legs.length ?? 0); i += step) if (plan.legs[i].track) return i;
    return -1;
  };

  function pointAt(path, ratio) {
    const lengths = path.slice(1).map((p, i) => map.distance(path[i], p));
    let left = lengths.reduce((a, b) => a + b, 0) * ratio;
    for (let i = 0; i < lengths.length; i++) {
      if (left <= lengths[i] && lengths[i]) {
        const t = left / lengths[i];
        return [path[i][0] + (path[i + 1][0] - path[i][0]) * t, path[i][1] + (path[i + 1][1] - path[i][1]) * t];
      }
      left -= lengths[i];
    }
    return path.at(-1);
  }

  function tick() {
    const ratio = audio.duration ? audio.currentTime / audio.duration : 0;
    $("progress").style.transform = `scaleX(${ratio})`;
    walker?.setLatLng(pointAt(plan.legs[index].geometry, ratio));
    if (!audio.paused) frame = requestAnimationFrame(tick);
  }

  function markLeg() {
    document.querySelectorAll(".leg").forEach((leg, i) => leg.classList.toggle("playing", i === index));
  }

  function select(next) {
    index = next;
    const leg = plan.legs[index];
    const { track, geometry } = leg;
    const destination = plan.stops[index]?.poi ?? plan.start;
    setText("genre", () => genreName(leg));
    $("track-title").textContent = track.title;
    $("track-artist").textContent = track.artist;
    setText("track-leg", () => t("player.toward", { place: placeName(destination) }));
    $("store").href = track.store_url;
    $("progress").style.transform = "scaleX(0)";
    audio.src = track.preview_url;
    walker ??= L.marker(geometry[0], { icon: pin("♪", "walker", 28), zIndexOffset: 1000 }).addTo(routeLayer);
    walker.setLatLng(geometry[0]);
    lines.forEach((line, i) => line.setStyle({ color: i === index ? "#ff6b1a" : "#24439b" }));
    markLeg();
    $("prev").disabled = playable(index - 1, -1) < 0;
    $("next").disabled = playable(index + 1, 1) < 0;
  }

  async function play(next) {
    if (next !== index) select(next);
    try {
      await audio.play();
    } catch (error) {
      if (error.name !== "AbortError") setText("track-leg", () => t("player.failed"));
    }
  }

  function sync() {
    $("player").classList.toggle("is-playing", !audio.paused);
    $("play").textContent = audio.paused ? "▶\uFE0E" : "⏸\uFE0E";
    $("play").setAttribute("aria-label", t(audio.paused ? "player.play" : "player.pause"));
    cancelAnimationFrame(frame);
    if (!audio.paused) tick();
  }
  audio.addEventListener("play", sync);
  audio.addEventListener("pause", sync);
  audio.addEventListener("ended", () => {
    const next = playable(index + 1, 1);
    if (next >= 0) play(next);
  });
  $("play").addEventListener("click", () => (audio.paused ? play(index) : audio.pause()));
  $("prev").addEventListener("click", () => play(playable(index - 1, -1)));
  $("next").addEventListener("click", () => play(playable(index + 1, 1)));

  return {
    play,
    refresh() { markLeg(); sync(); },
    stop() { audio.pause(); cancelAnimationFrame(frame); walker = null; index = -1; },
    load(routeLines) {
      lines = routeLines;
      const first = playable(0, 1);
      $("player").hidden = first < 0;
      document.body.classList.toggle("has-player", first >= 0);
      if (first >= 0) select(first);
    },
  };
})();

/* ---------- Language ---------- */
function setLanguage(next) {
  applyLanguage(next);
  document.querySelectorAll("[data-lang]").forEach((button) => {
    button.setAttribute("aria-pressed", button.dataset.lang === lang);
  });
  renderHistory();
  if (plan) {
    renderPlanText();
    player.refresh();
  }
}
document.querySelectorAll("[data-lang]").forEach((button) => {
  button.addEventListener("click", () => setLanguage(button.dataset.lang));
});
setLanguage(lang);

/* ---------- Startup ---------- */
async function openFromUrl() {
  const id = new URLSearchParams(location.search).get("walk");
  if (!id) return showForm();
  try {
    showPlan(await api(`/api/walks/${encodeURIComponent(id)}`));
  } catch (error) {
    showForm();
    showError("error", errorText(error));
  }
}
addEventListener("popstate", openFromUrl);

function categoryName(key) {
  const span = el("span", { textContent: t(`category.${key}`) });
  span.dataset.i18n = `category.${key}`;
  return span;
}

const defaults = new Set(["history", "cafe", "park"]);
api("/api/categories")
  .then((categories) => {
    $("interests").replaceChildren(...categories.map((key) =>
      el("label", {}, el("input", { type: "checkbox", value: key, checked: defaults.has(key) }), categoryName(key))));
  })
  .catch((error) => showError("error", errorText(error)));
openFromUrl();
