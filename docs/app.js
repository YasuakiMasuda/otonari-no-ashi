"use strict";
// 数字はすべて data/ のファイル（計算プログラムの出力）から読む。ここには書かない。
const BANDS = [
  { max: 10, color: "#fbd3ba", label: "10分まで" },
  { max: 20, color: "#f29c66", label: "20分まで" },
  { max: 30, color: "#d9641f", label: "30分まで" },
  { max: 60, color: "#9c3c0b", label: "60分まで" },
  { max: Infinity, color: "#541a03", label: "60分を超える" },
];
const STOP_SIZES = [
  { min: 30, r: 8, label: "30便以上" },
  { min: 8, r: 5.5, label: "8〜29便" },
  { min: 1, r: 3.5, label: "7便以下" },
];
const STOP = "#191919", HOSPITAL = "#1757ac";
const n = (v) => Math.round(v).toLocaleString("ja-JP");
const pct = (v) => (v * 100).toFixed(1) + "%";
const band = (v) => BANDS.find((b) => v <= b.max);

const LAYERS = {
  car: {
    prop: "car_min_to_hospital", title: "車で、最寄りの病院・診療所まで（走行時間のみ）",
    head: (s) => `車の走行時間だけなら、65歳以上の約${n(s.pop_65plus)}人のうち約${n(s.pop_65plus_by_band.car["0-10"])}人が、10分以内に病院・診療所へ着く計算です。`,
  },
  walk: {
    prop: "walk_only_min_to_hospital", title: "徒歩のみ（バス利用を含まない）で、最寄りの病院・診療所まで（目安）",
    head: (s) => `徒歩のみでは、65歳以上の約${n(s.elderly_pop_over_threshold)}人（${pct(s.elderly_share_over_threshold)}）が、病院・診療所まで${s.threshold_min}分を超えます。`,
  },
  gap: {
    prop: "gap_min", title: "徒歩のみと車の、所要時間の差",
    head: (s) => `車がないと、病院・診療所までの時間は平均で約${n(s.weighted_mean_min.gap)}分長くなります（65歳以上人口で重み付け）。`,
  },
  bus: {
    prop: "nearest_bus_stop_walk_min", title: "最寄りのバス停まで歩く時間",
    head: (s) => `65歳以上の${pct(s.bus_coverage_straight_500m.any)}は、バス停から直線距離で500m以内に住んでいます。平日30便以上（両方向合計）のバス停に限ると${pct(s.bus_coverage_straight_500m.trips_30plus)}です。`,
  },
};

const map = L.map("map", { scrollWheelZoom: false, minZoom: 9, maxZoom: 16, zoomSnap: 0.25 });
map.attributionControl.setPrefix(false);
L.tileLayer("https://cyberjapandata.gsi.go.jp/xyz/pale/{z}/{x}/{y}.png", {
  maxZoom: 18, attribution: "地理院タイル｜国土数値情報（国土交通省）を加工｜GTFS（君津市・日東交通）｜© OpenStreetMap contributors",
}).addTo(map);
map.createPane("points").style.zIndex = 450;

const text = (tag, t) => { const e = document.createElement(tag); e.textContent = t; return e; };

function meshPopup(p) {
  const box = document.createElement("div"), dl = document.createElement("dl");
  const row = (k, v) => dl.append(text("dt", k), text("dd", v));
  row("65歳以上", p.pop_65plus < 5 ? "5人未満" : `約${n(p.pop_65plus)}人`);
  row("車で（走行のみ）", p.car_min_to_hospital < 1 ? "1分未満" : `約${n(p.car_min_to_hospital)}分`);
  row("徒歩のみ", `約${n(p.walk_only_min_to_hospital)}分`);
  row("歩く距離", `約${(p.walk_only_dist_m / 1000).toFixed(1)}km`);
  row("時間の差", `約${n(p.gap_min)}分`);
  row("バス停まで", `徒歩 約${n(p.nearest_bus_stop_walk_min)}分`);
  row("その便数", `平日${p.bus_trips_per_weekday}便（両方向合計）`);
  box.append(dl);
  if (p.nearest_bus_stop_walk_min > 60) box.append(text("p", "使ったバスデータでは、近くに停留所がありません。別の交通手段がある場合があります。"));
  if (p.low_confidence) box.append(text("p", "道路から離れているため、特に誤差が大きい場所です。"));
  return box;
}

function legend(key) {
  const el = document.getElementById("legend");
  const item = (cls, style, label) => {
    const s = document.createElement("span"), i = document.createElement("i");
    i.className = cls; Object.assign(i.style, style); s.append(i, label); return s;
  };
  const dot = (r, color, label) => item("dot", { width: r * 2 + "px", height: r * 2 + "px", background: color }, label);
  el.replaceChildren(
    text("strong", LAYERS[key].title),
    ...BANDS.map((b) => item("box", { background: b.color }, b.label)),
    item("box low", {}, "誤差が大きい場所"),
    ...(key === "bus" ? [text("em", "東側の濃い色は、使ったバスデータに停留所がない地区です。デマンドタクシーなど別の交通手段があります。")] : []),
    ...(key === "bus"
      ? STOP_SIZES.map((s) => dot(s.r, STOP, `バス停 平日${s.label}`))
      : [dot(8, HOSPITAL, "病院"), dot(5, HOSPITAL, "診療所")]),
  );
}

function table(s) {
  const t = document.getElementById("bands"), names = { "0-10": "10分まで", "10-20": "20分まで", "20-30": "30分まで", "30+": "30分を超える" };
  const head = document.createElement("tr");
  head.append(...["所要時間", "車で", "徒歩のみ"].map((h) => Object.assign(text("th", h), { scope: "col" })));
  const rows = Object.entries(names).map(([k, label]) => {
    const tr = document.createElement("tr");
    tr.append(Object.assign(text("th", label), { scope: "row" }), ...["car", "walk_only"].map((m) => text("td", n(s.pop_65plus_by_band[m][k]) + "人")));
    return tr;
  });
  const thead = document.createElement("thead"), tbody = document.createElement("tbody");
  thead.append(head); tbody.append(...rows); t.append(thead, tbody);
}

// 通信が途切れたときは、少し待って3回まで試す
const get = (f, left = 3) => fetch(`data/${f}`)
  .then((r) => { if (!r.ok) throw new Error(`${f}: ${r.status}`); return r.json(); })
  .catch((e) => { if (left <= 1) throw e; return new Promise((ok) => setTimeout(ok, 800)).then(() => get(f, left - 1)); });

Promise.all(["mesh_metrics.geojson", "hospitals.geojson", "bus_stops.geojson", "summary.json"].map((f) => get(f))).then(([mesh, hospitals, stops, s]) => {
  const cells = L.geoJSON(mesh, { onEachFeature: (f, l) => l.bindPopup(() => meshPopup(f.properties), { maxWidth: 300 }) }).addTo(map);
  const points = (data, opt, label) => L.geoJSON(data, {
    pointToLayer: (f, at) => L.circleMarker(at, { pane: "points", color: "#fff", weight: 1.5, fillOpacity: 1, ...opt(f.properties) }),
    onEachFeature: (f, l) => l.bindPopup(() => text("strong", label(f.properties))),
  });
  const groups = {
    hospital: points(hospitals, (p) => ({ fillColor: HOSPITAL, radius: p.class === 1 ? 8 : 5 }), (p) => p.name),
    bus: points(stops, (p) => ({ fillColor: STOP, radius: STOP_SIZES.find((z) => p.trips_weekday >= z.min).r }),
      (p) => `${p.stop_name}：平日${p.trips_weekday}便（両方向合計）`),
  };
  function show(key) {
    const { prop, head } = LAYERS[key];
    cells.setStyle((f) => ({
      fillColor: band(f.properties[prop]).color, fillOpacity: 0.78,
      color: f.properties.low_confidence ? "#191919" : "#fff",
      weight: f.properties.low_confidence ? 1.5 : 0.6, dashArray: f.properties.low_confidence ? "4 3" : null,
    }));
    groups[key === "bus" ? "hospital" : "bus"].remove();
    groups[key === "bus" ? "bus" : "hospital"].addTo(map);
    document.getElementById("headline").textContent = head(s);
    legend(key);
  }
  // 広い範囲を見るときは点を小さくし、下の色を隠さない
  const base = (l) => (l.options.baseRadius ??= l.options.radius);
  const resize = () => {
    const k = Math.min(1.2, Math.max(0.45, (map.getZoom() - 8) / 5));
    Object.values(groups).forEach((g) => g.eachLayer((l) => l.setRadius(base(l) * k)));
  };
  map.on("zoomend", resize);
  map.fitBounds(cells.getBounds(), { padding: [8, 8] });
  resize();
  document.getElementById("basis").textContent = s.population_basis;
  document.getElementById("day").textContent = s.representative_weekday.replace(/(\d+)-0?(\d+)-0?(\d+)/, "$1年$2月$3日");
  table(s);
  const radios = document.querySelectorAll('input[name="layer"]');
  radios.forEach((r) => r.addEventListener("change", () => show(r.value)));
  const wanted = [...radios].find((r) => r.value === location.hash.slice(1)); // 例: index.html#car
  if (wanted) wanted.checked = true;
  show(document.querySelector('input[name="layer"]:checked').value);
}).catch((e) => { console.error(e); document.getElementById("headline").textContent = "データを読み込めませんでした。時間をおいて、もう一度開いてください。"; });
