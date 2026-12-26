"""文章の中の数字が、計算プログラムの出力（docs/data/ の facts, summary, spot_check, sensitivity_walk）にあるかを調べる： python -m tools.check_numbers

1. README.md、docs/index.html、docs/cards.html、docs/app.js の日本語の文字列を、数字と単位の組で比べる。
2. 照合の「合格」「外れ」の地点数は、意味まで比べる（別の項目と偶然同じ数でも通さない）。記録の文書（CLAIM_FILES）も対象。
3. 元の表や集計値を更新したのに、作り直していないファイルがないかを調べる。
問題があれば場所を表示して終了コード1を返す。
"""
import json
import re
import sys
import unicodedata
from html import unescape

from pipeline.config import PUBLIC, ROOT

FILES = ["README.md", "docs/index.html", "docs/cards.html", "docs/app.js"]
CLAIM_FILES = [*FILES, "docs/data_sources.md", "docs/card_review.md"]
# 照合の件数の書き方 → spot_check.json の項目。「8地点が合格」「合格 8地点」のどちらの順でもよい
CLAIMS = [(r"(\d+地点)(?:\([^)]*\))?[がは]?合格", "walk_ok_points"), (r"合格[がは:]?\s*(\d+地点)", "walk_ok_points"),
          (r"(\d+地点)(?:\([^)]*\))?[がは]?外れ", "walk_ng_points"), (r"外れ[たがは:]*\s*(\d+地点)", "walk_ng_points")]
TRIAL_SHARE = ("trial_one_stop_pop_65plus", "pop_65plus")  # 停留所を1か所足したときに届く割合（整数%）= 前÷後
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
        ok |= allowed(_json(f))
    a, b = TRIAL_SHARE
    return ok | {(f"{d[a] / d[b] * 100:.0f}", "%") for d in _json("facts")["districts"]}


def _json(name):
    return json.loads((PUBLIC / f"{name}.json").read_text(encoding="utf-8"))


def check_claims(name, text, spot):
    """照合の合格・外れの件数が、spot_check.json と意味まで合っているか。"""
    bad = []
    for i, line in enumerate(unicodedata.normalize("NFKC", text).split("\n"), 1):
        for rx, key in CLAIMS:
            bad += [f"{name}:{i}: {x} … 照合の結果は {spot[key]}（{key}）" for x in re.findall(rx, line) if x != spot[key]]
    return bad


def stale():
    """元の表や集計値より古いファイルの一覧。"""
    import pandas as pd

    from tools import make_cards, make_numbers, make_spot_check

    def differs(path, text):
        return not path.exists() or path.read_text(encoding="utf-8") != text

    out, rows = [], make_numbers.build()
    if _json("spot_check") != make_spot_check.summarize(pd.read_csv(make_spot_check.OUT)):
        out.append("docs/data/spot_check.json が docs/spot_check.csv と合わない → python -m tools.make_spot_check")
    if differs(make_cards.OUT, make_cards.render(*make_cards.load())):
        out.append("docs/cards.html が古い → python -m tools.make_cards")
    if differs(make_numbers.JSON_OUT, make_numbers.render_json(rows)) or differs(make_numbers.MD_OUT, make_numbers.render_md(rows)):
        out.append("docs/deck_numbers.json か docs/numbers_map.md が古い → python -m tools.make_numbers")
    return out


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
    texts = {f: (ROOT / f).read_text(encoding="utf-8") for f in CLAIM_FILES}
    bad = [b for f in FILES for b in check(f, texts[f], ok)]
    bad += [b for f in CLAIM_FILES for b in check_claims(f, visible_text(f, texts[f]), _json("spot_check"))]
    bad += stale()
    print("\n".join(bad) if bad else f"OK：{len(FILES)}ファイルの数字は、すべて docs/data/ の集計値にあります。照合の件数と、作り直すファイルも最新です")
    sys.exit(bool(bad))


if __name__ == "__main__":
    main()
