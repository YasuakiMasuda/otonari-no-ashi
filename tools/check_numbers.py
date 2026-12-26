"""文章の中の数字が、計算プログラムの出力（docs/data/ の facts, summary, spot_check, sensitivity_walk）にあるかを調べる： python -m tools.check_numbers

対象は README.md、docs/index.html、docs/cards.html、docs/app.js の日本語の文字列。
数字と単位の組で比べ、見つからなければ場所を表示して終了コード1を返す。
"""
import json
import re
import sys
import unicodedata
from html import unescape

from pipeline.config import PUBLIC, ROOT

FILES = ["README.md", "docs/index.html", "docs/cards.html", "docs/app.js"]
DATA = ["facts", "summary", "spot_check", "sensitivity_walk"]
UNITS = "ポイント|円|往復|メッシュ|ページ|施設|地点|地区|か所|時間|週間|km|人|分|便|%|歳|年|月|日|m|本|回|倍"
TOKEN = re.compile(rf"(?<![A-Za-z0-9.,])(\d{{1,2}}:\d{{2}}|\d[\d,]*(?:\.\d+)?)\s*({UNITS})?(?:四方|前後)?")
# 数量ではないもの：ライセンスの版、URL、置き換えの記号（$1など）
IGNORE = re.compile(r"https?://\S+|CC BY 4\.0|CC0 1\.0|ODbL 1\.0|\$\d")


def tokens(text):
    """文章 → [(数, 単位)]。「10〜20分」の10のように、範囲の前側は後ろの単位を引き継ぐ。"""
    text = IGNORE.sub(" ", unicodedata.normalize("NFKC", text)).replace("～", "~").replace("〜", "~")
    text = re.sub(rf"(\d[\d,]*(?:\.\d+)?)~(\d[\d,]*(?:\.\d+)?)\s*({UNITS})", r"\1\3~\2\3", text)
    return [(n.replace(",", ""), u) for n, u in TOKEN.findall(text)]


def _unit(path):
    """集計値の項目名から単位を決める。"""
    keys, last = "/".join(path), path[-1]
    if "share" in keys or "coverage" in keys:
        return "%"
    if last.startswith("pop_") or "_pop_" in last or "pop_65plus_by_band" in keys:
        return "人"
    if "trips" in last:
        return "便"
    if last.endswith("_km"):
        return "km"
    if last == "meshes" or last.endswith("_meshes"):
        return "メッシュ"
    if last.startswith("facilities"):
        return "施設"
    if last == "page":
        return "ページ"
    if "_min" in keys:
        return "分"
    if path[0] == "snap":
        return "m"
    return "m" if last.endswith("_m") else ""


def allowed(data):
    """facts/summary の全ての数 → {(数, 単位)}。"""
    out = set()

    def walk(v, path):
        if isinstance(v, dict):
            for k, x in v.items():
                walk(x, [*path, k])
        elif isinstance(v, list):
            for x in v:
                walk(x, path)
        elif isinstance(v, str):
            iso = re.fullmatch(r"(\d{4})-(\d\d)-(\d\d)", v)
            out.update(zip((str(int(x)) for x in iso.groups()), "年月日") if iso else [(n, "ページ") for n in re.findall(r"\d+", v)] if path[-1] == "page" else tokens(v) if path[-1] != "url" else [])
        elif isinstance(v, (int, float)) and not isinstance(v, bool):
            u = _unit(path)
            if u == "%":
                out.add((f"{v * 100:.1f}", u))
            else:
                out.add((str(v), u))
                if v == int(v):
                    out.add((str(int(v)), u))
    walk(data, [])
    return out


def visible_text(name, s):
    """人が読む文章だけを取り出す（コード、リンク先、書式を除く）。行番号は保つ。"""
    blank = lambda m: "\n" * m.group().count("\n")
    if name.endswith(".md"):
        s = re.sub(r"```.*?```", blank, s, flags=re.S)
        s = re.sub(r"`[^`\n]*`", " ", s)
        return re.sub(r"\]\([^)]*\)", "]", s)
    if name.endswith(".html"):
        s = re.sub(r"<(script|style)\b.*?</\1>|<!--.*?-->", blank, s, flags=re.S)
        s = re.sub(r"<[^>]*?\b(?:alt|content|aria-label)=\"([^\"]*[ぁ-ん][^\"]*)\"[^>]*>", r" \1 ", s)
        return unescape(re.sub(r"<[^>]*>", lambda m: blank(m) or " ", s))
    s = re.sub(r"^\s*//.*$|\s//\s.*$", "", s, flags=re.M)
    keep = []
    for line in s.split("\n"):
        line = re.sub(r"\$\{[^{}]*\}", " ", line)
        keep.append(" ".join(x for x in re.findall(r'"[^"]*"|`[^`]*`', line) if re.search(r"[ぁ-んァ-ヶ一-龠]", x)))
    return "\n".join(keep)


def load_allowed():
    ok = set()
    for f in DATA:
        ok |= allowed(json.loads((PUBLIC / f"{f}.json").read_text(encoding="utf-8")))
    return ok


def check(name, source, ok):
    return check_text(name, visible_text(name, source), ok)


def check_text(name, text, ok):
    bad = []
    any_unit = {n for n, _ in ok}
    for i, line in enumerate(text.split("\n"), 1):
        for n, u in tokens(line):
            if (n, u) not in ok and not (u == "" and n in any_unit):
                bad.append(f"{name}:{i}: {n}{u} … {line.strip()[:60]}")
    return bad


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ok = load_allowed()
    bad = [b for f in FILES for b in check(f, (ROOT / f).read_text(encoding="utf-8"), ok)]
    print("\n".join(bad) if bad else f"OK：{len(FILES)}ファイルの数字は、すべて docs/data/ の集計値にあります")
    sys.exit(bool(bad))


if __name__ == "__main__":
    main()
