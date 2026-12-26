"""説明資料（PDF）の数字が、集計値にあるかを調べる： python -m tools.check_pdf_numbers 資料.pdf [--allow 309 3人 ...]

ページ番号だけの行は除く。集計値にない数字（聞き取りの人数、エントリー番号など）は、確かめたうえで --allow に並べる。
画像の中の文字は調べられない。
"""
import argparse
import re
import sys

from pypdf import PdfReader

from tools.check_numbers import check_text, load_allowed, tokens


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    a = argparse.ArgumentParser()
    a.add_argument("pdf")
    a.add_argument("--allow", nargs="*", default=[])
    args = a.parse_args()
    ok = load_allowed() | {t for s in args.allow for t in tokens(s)}
    bad, empty = [], []
    for i, page in enumerate(PdfReader(args.pdf).pages, 1):
        text = page.extract_text() or ""
        if not text.strip():
            empty.append(i)
        text = "\n".join("" if re.fullmatch(r"\s*\d+(\s*/\s*\d+)?\s*", line) else line for line in text.split("\n"))
        bad += check_text(f"{i}ページ", text, ok)
    if empty:
        print("文字を取り出せないページ（目で確認する）：", *empty)
    print("\n".join(bad) if bad else "OK：取り出せた文字の数字は、すべて集計値か --allow にあります")
    sys.exit(bool(bad))


if __name__ == "__main__":
    main()
