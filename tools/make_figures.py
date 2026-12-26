"""説明資料の図を docs/figures/ に作る： python -m tools.make_figures [図の名前の先頭 ...]

例： python -m tools.make_figures screen districts_basemap は、名前がそれで始まる図だけを作る。

撮影の手順（すべて自動）
1. docs/ を手元のサーバーで開く（公開ページと同じHTML・データ。地理院タイルを読むので通信が必要）。
2. map_*、card_* は、図に不要な部分を隠して撮り、下の余白を切る（幅1600px）。
3. districts_basemap は、map_* と同じ大きさの地図に同じ範囲を表示し、地区A〜Dの外枠を重ねて撮る。
4. screen_* は、公開ページを変えずに、決まった大きさの枠の中に開いて撮る。
   PC：1600×900。スマホ：390×844の表示を、文字がぼやけないよう2倍の細かさ（780×1688px）で撮る。

地図とカードは、公開ページと同じHTMLをChrome（またはEdge）で撮る。場所が違う場合は、環境変数 CHROME に実行ファイルを指定する。
"""
import functools
import json
import logging
import os
import shutil
import subprocess
import sys
import tempfile
import threading
from concurrent.futures import ThreadPoolExecutor
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import geopandas as gpd
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from PIL import Image

from pipeline.config import PUBLIC, ROOT, load_config
from tools import make_cards, make_numbers

OUT, WIDTH = ROOT / "docs" / "figures", 1600
BROWSERS = [os.environ.get("CHROME", ""), "chrome", "google-chrome", "msedge", r"C:\Program Files\Google\Chrome\Application\chrome.exe",
            r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe", r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"]
MAP_CSS = """header, #layers, #headline, .hint, main > section, .leaflet-control-zoom { display: none !important; }
body { max-width: none; padding: 0; } #map { height: 640px !important; border: 0; } #legend { padding: 4px 12px 12px; margin: 0; }"""
CARD_CSS = """header, main > section, article { display: none !important; } body { max-width: none; padding: 12px; font-size: 21px; line-height: 1.5; }
#%s { display: block !important; margin: 0; padding: 10px 24px 16px; columns: 2; column-gap: 40px; } article h2, article .aim { column-span: all; }
article h3 { break-after: avoid; margin-top: 14px; } article li { break-inside: avoid; margin: 4px 0; } article h2 { margin-top: 0 !important; }
article p { margin: 6px 0; }"""


SCREENS = {"screen_car": ("car", 1600, 900, 1), "screen_walk": ("walk", 1600, 900, 1), "screen_bus": ("bus", 1600, 900, 1), "screen_mobile": ("walk", 390, 844, 2)}
FRAME = '<!DOCTYPE html><body style="margin:0"><iframe src="/index.html#{}" style="display:block;border:0;width:{}px;height:{}px"></iframe></body>'
# 地図の大きさ・ズームの刻み・余白は、docs/app.js と MAP_CSS に合わせる（同じ範囲を表示するため）
DISTRICTS = """<!DOCTYPE html><html lang="ja"><head><meta charset="utf-8"><link rel="stylesheet" href="vendor/leaflet/leaflet.css"><link rel="stylesheet" href="style.css">
<style>%s .mark { background: #191919; color: #fff; border: 2px solid #fff; border-radius: 6px; font-weight: 700; text-align: center; line-height: 26px; }</style></head>
<body><div id="map"></div><div id="legend"><strong>歩いて病院・診療所へ行くことも、バス停へ行くことも難しい4地区（人数は65歳以上）</strong></div>
<script src="vendor/leaflet/leaflet.js"></script><script>
const map = L.map("map", { zoomSnap: 0.25 }); map.attributionControl.setPrefix(false);
L.tileLayer("https://cyberjapandata.gsi.go.jp/xyz/pale/{z}/{x}/{y}.png", { attribution: "地理院タイル｜国土数値情報（国土交通省）を加工｜GTFS（君津市・日東交通）｜© OpenStreetMap contributors" }).addTo(map);
const get = (f) => fetch(f).then((r) => r.json()), legend = document.getElementById("legend");
const item = (style, label, cls = "box") => { const s = document.createElement("span"), i = document.createElement("i"); i.className = cls; i.style.cssText = style; s.append(i, label); legend.append(s); };
Promise.all(["data/mesh_metrics.geojson", "districts.json", "data/bus_stops.geojson", "data/hospitals.geojson"].map(get)).then(([mesh, districts, stops, hospitals]) => {
  const cells = L.geoJSON(mesh, { style: (f) => f.properties.district ? { fillColor: "#d9641f", fillOpacity: 0.62, color: "#fff", weight: 0.6 } : { fillColor: "#555", fillOpacity: 0.16, color: "#fff", weight: 0.6 } }).addTo(map);
  map.fitBounds(cells.getBounds(), { padding: [8, 8] });
  L.geoJSON(districts, { style: { fill: false, color: "#191919", weight: 2.5 } }).addTo(map);
  const dots = (data, color, radius) => L.geoJSON(data, { pointToLayer: (f, at) => L.circleMarker(at, { fillColor: color, color: "#fff", weight: 1, fillOpacity: 1, radius }) }).addTo(map);
  dots(stops, "#191919", 2.4); dots(hospitals, "#1757ac", 4.5);
  for (const { properties: p } of districts.features) {
    L.marker([p.lat, p.lon], { icon: L.divIcon({ className: "mark", html: p.id, iconSize: [28, 28] }) }).addTo(map);
    item("", `${p.id} ${p.name} ${p.pop_65plus.toLocaleString("ja-JP")}人`, "none");
  }
  item("background:#e08a56", "取り上げた地区"); item("background:#dcdcdc", "その他の、人が住むメッシュ");
  item("width:10px;height:10px;background:#1757ac", "病院・診療所", "dot"); item("width:6px;height:6px;background:#191919", "平日に便があるバス停", "dot");
});
</script></body></html>""".replace("%s", MAP_CSS)


@functools.cache
def districts_json():
    crs = load_config()["region"]["projected_crs"]
    facts = json.loads((PUBLIC / "facts.json").read_text(encoding="utf-8"))
    rows = make_cards.outlines(facts, gpd.read_file(PUBLIC / "mesh_metrics.geojson").to_crs(crs), crs)
    at = gpd.GeoSeries([p for *_, p in rows], crs=crs).to_crs(4326)
    shape = [s.to_crs(4326).iloc[0] for _, s, _ in rows]
    return gpd.GeoDataFrame({"id": [d["id"] for d, *_ in rows], "name": [d["name"] for d, *_ in rows], "pop_65plus": [d["pop_65plus"] for d, *_ in rows],
                             "lat": at.y, "lon": at.x}, geometry=shape, crs=4326).to_json()


class Handler(SimpleHTTPRequestHandler):
    """docs/ のほかに、撮影用のページ（/map.html、/card-A.html、/districts.html、/screen_car.html など）を返す。"""

    def do_GET(self):
        name = self.path.split("?")[0].strip("/")
        body = None
        if name == "map.html" or name.startswith("card-"):
            page, css = ("index.html", MAP_CSS) if name == "map.html" else ("cards.html", CARD_CSS % name[5])
            body = (ROOT / "docs" / page).read_text(encoding="utf-8").replace("</head>", f"<style>{css}</style></head>")
        elif name == "districts.html":
            body = DISTRICTS
        elif name == "districts.json":
            body = districts_json()
        elif name.removesuffix(".html") in SCREENS:
            body = FRAME.format(*SCREENS[name.removesuffix(".html")][:3])
        if body is not None:
            body = body.encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json" if name.endswith(".json") else "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        else:
            super().do_GET()

    def log_message(self, *a):
        pass


def crop_bottom(path):
    """下の余白（白）を切る。下まで写りきっていれば True、白紙なら None。"""
    im = Image.open(path).convert("RGB")
    rows = np.flatnonzero((np.asarray(im) < 250).any(axis=(1, 2)))
    if not len(rows):
        return None
    im.crop((0, 0, im.width, min(im.height, rows[-1] + 32))).save(path)
    if im.width != WIDTH:
        raise RuntimeError(f"{path.name} の幅が {im.width}px です")
    return im.height - rows[-1] > 32


def shoot(browser, url, path, height, scale, width=None, clip=None):
    """clip（幅, 高さ。px）があれば左上からその大きさに切り、なければ下の余白だけを切る。"""
    for _ in range(4):  # 描画の前に撮れて白紙になることがあるので、撮り直す
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as prof:
            subprocess.run([browser, "--headless", "--disable-gpu", "--hide-scrollbars", f"--user-data-dir={prof}", f"--force-device-scale-factor={scale}",
                            f"--window-size={width or WIDTH // scale},{height}", "--virtual-time-budget=20000", f"--screenshot={path}", url],
                           check=True, capture_output=True, timeout=120)
        if clip:
            im = Image.open(path).convert("RGB").crop((0, 0, *clip))
            im.save(path)
            done = np.asarray(im).std() > 20 or None  # ほぼ白紙なら撮り直す
        else:
            done = crop_bottom(path)
            if done and np.asarray(Image.open(path).convert("L"))[:800].std() < 10:  # 地図の読み込みが間に合っていない
                done = None
        if done:
            return
        if done is False:
            raise RuntimeError(f"{path.name} が途中で切れています。高さを増やしてください")
    raise RuntimeError(f"{path.name} が白紙のままです")


def bands_chart(summary):
    logging.getLogger("matplotlib.font_manager").setLevel(logging.ERROR)  # 無いフォントの警告を抑える
    plt.rcParams["font.family"] = ["Yu Gothic", "Meiryo", "Noto Sans CJK JP", "sans-serif"]
    b = summary["pop_65plus_by_band"]
    labels, y, h = list(make_numbers.BANDS.values()), np.arange(4), 0.36
    fig, ax = plt.subplots(figsize=(8, 4.6), dpi=WIDTH / 8)
    for off, key, name, color in ((-h / 2 - 0.015, "car", "車で（走行時間のみ）", "#257de0"), (h / 2 + 0.015, "walk_only", "徒歩のみ（目安。バス利用を含まない）", "#f47230")):
        v = list(b[key].values())
        ax.barh(y + off, v, h, color=color, label=name)
        for i, x in enumerate(v):
            ax.text(x + 250, i + off, f"{x:,}人", va="center", fontsize=12, color="#191919")
    ax.set_yticks(y, labels, fontsize=13)
    ax.invert_yaxis()
    ax.set_xlim(0, 31500)
    ax.xaxis.set_visible(False)
    ax.spines[:].set_visible(False)
    ax.tick_params(length=0)
    ax.legend(loc="lower right", fontsize=12, frameon=False)
    ax.set_title("最寄りの病院・診療所までの時間ごとの、65歳以上人口", fontsize=14, fontweight="bold", loc="left", x=-0.17)
    fig.text(0.01, 0.01, f"人口：{summary['population_basis']}。国土数値情報、© OpenStreetMap contributors を加工", fontsize=9.5, color="#4a4a4a")
    fig.tight_layout(rect=(0, 0.04, 1, 1))
    fig.savefig(OUT / "bands.png")
    plt.close(fig)


def main():
    wanted = tuple(sys.argv[1:]) or ("",)
    browser = next((p for b in BROWSERS if b and (p := shutil.which(b) or (b if Path(b).is_file() else None))), None)
    if not browser:
        raise SystemExit("ChromeかEdgeが見つかりません。環境変数 CHROME に実行ファイルを指定してください")
    OUT.mkdir(parents=True, exist_ok=True)
    facts = json.loads((PUBLIC / "facts.json").read_text(encoding="utf-8"))
    summary = json.loads((PUBLIC / "summary.json").read_text(encoding="utf-8"))
    districts_json()  # 撮影中に待たせないよう、先に作っておく
    server = ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Handler, directory=str(ROOT / "docs")))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_port}"
    jobs = [(f"{base}/map.html#{k}", OUT / f"map_{i}_{k}.png", 1000, 2) for i, k in enumerate(("car", "walk", "gap", "bus"), 1)]
    jobs += [(f"{base}/card-{d['id']}.html", OUT / f"card_{d['id']}.png", 2600, 1) for d in facts["districts"]]
    jobs += [(f"{base}/districts.html", OUT / "districts_basemap.png", 1000, 2)]
    jobs += [(f"{base}/{k}.html", OUT / f"{k}.png", h + 200, x, w + 200, (w * x, h * x)) for k, (_, w, h, x) in SCREENS.items()]
    with ThreadPoolExecutor(3) as ex:
        list(ex.map(lambda j: shoot(browser, *j), [j for j in jobs if j[1].stem.startswith(wanted)]))
    server.shutdown()
    if "bands".startswith(wanted):
        bands_chart(summary)
    if "districts".startswith(wanted):
        make_cards.draw(facts, load_config()["region"]["projected_crs"], OUT / "districts.png", WIDTH)
    make_numbers.main()
    print("\n".join(f"{p.name} {Image.open(p).size}" for p in sorted(OUT.glob("*.png"))))


if __name__ == "__main__":
    main()
