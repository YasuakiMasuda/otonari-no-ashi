"""500mメッシュ（2分の1地域メッシュ、9桁）のコード変換。"""


def bounds(code):
    """メッシュコード → (西, 南, 東, 北)。単位は度、経度・緯度の順。"""
    code = str(code)
    if len(code) != 9 or not code.isdigit():
        raise ValueError(f"9桁の数字ではありません: {code}")
    lat1, lon1 = int(code[:2]), int(code[2:4])
    a, b, c, d, q = (int(ch) for ch in code[4:])
    if a > 7 or b > 7 or not 1 <= q <= 4:
        raise ValueError(f"500mメッシュコードとして不正です: {code}")
    dlat, dlon = 15 / 3600, 22.5 / 3600
    south = lat1 / 1.5 + a * 5 / 60 + c * 30 / 3600 + (q >= 3) * dlat
    west = lon1 + 100 + b * 7.5 / 60 + d * 45 / 3600 + (q % 2 == 0) * dlon
    return west, south, west + dlon, south + dlat
