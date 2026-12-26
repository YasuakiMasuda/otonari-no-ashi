"""説明資料の図を docs/figures/ に作る： python -m tools.make_figures

地図とカードは、公開ページと同じHTMLをChrome（またはEdge）で撮る。場所が違う場合は、環境変数 CHROME に実行ファイルを指定する。
"""
import functools
import json
import logging
import os
import shutil
import subprocess
import tempfile
import threading
from concurrent.futures import ThreadPoolExecutor
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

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


class Handler(SimpleHTTPRequestHandler):
    """/map.html と /card-A.html に、図に不要な部分を隠すCSSを足して返す。"""

    def do_GET(self):
        name = self.path.split("?")[0].strip("/")
        if name == "map.html" or name.startswith("card-"):
            page, css = ("index.html", MAP_CSS) if name == "map.html" else ("cards.html", CARD_CSS % name[5])
            body = (ROOT / "docs" / page).read_text(encoding="utf-8").replace("</head>", f"<style>{css}</style></head>").encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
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


def shoot(browser, url, path, height, scale):
    for _ in range(4):  # 描画の前に撮れて白紙になることがあるので、撮り直す
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as prof:
            subprocess.run([browser, "--headless", "--disable-gpu", "--hide-scrollbars", f"--user-data-dir={prof}", f"--force-device-scale-factor={scale}",
                            f"--window-size={WIDTH // scale},{height}", "--virtual-time-budget=20000", f"--screenshot={path}", url],
                           check=True, capture_output=True, timeout=120)
        done = crop_bottom(path)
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
    browser = next((p for b in BROWSERS if b and (p := shutil.which(b) or (b if Path(b).is_file() else None))), None)
    if not browser:
        raise SystemExit("ChromeかEdgeが見つかりません。環境変数 CHROME に実行ファイルを指定してください")
    OUT.mkdir(parents=True, exist_ok=True)
    facts = json.loads((PUBLIC / "facts.json").read_text(encoding="utf-8"))
    summary = json.loads((PUBLIC / "summary.json").read_text(encoding="utf-8"))
    server = ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Handler, directory=str(ROOT / "docs")))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_port}"
    jobs = [(f"{base}/map.html#{k}", OUT / f"map_{i}_{k}.png", 1000, 2) for i, k in enumerate(("car", "walk", "gap", "bus"), 1)]
    jobs += [(f"{base}/card-{d['id']}.html", OUT / f"card_{d['id']}.png", 2600, 1) for d in facts["districts"]]
    with ThreadPoolExecutor(3) as ex:
        list(ex.map(lambda j: shoot(browser, *j), jobs))
    server.shutdown()
    bands_chart(summary)
    make_cards.draw(facts, load_config()["region"]["projected_crs"], OUT / "districts.png", WIDTH)
    make_numbers.main()
    print("\n".join(f"{p.name} {Image.open(p).size}" for p in sorted(OUT.glob("*.png"))))


if __name__ == "__main__":
    main()
