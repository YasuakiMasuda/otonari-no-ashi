# おとなりの足

免許返納後も出かけられる街を考える材料として、病院への行きやすさを500mメッシュで地図化する（対象：千葉県君津市）。開発中。

返納を促すものではありません。

## 再現手順
```
conda env create -f environment.yml
conda activate otonari-no-ashi
python -m pipeline.run         # データ取得と前処理（初回は数分）
python -m pytest               # 受入テスト
python -m tools.plot_stops     # 停留所の確認図
```
生データは `data/raw/`、前処理の結果は `data/interim/` に保存する（どちらもコミットしない）。

- [地域選定の記録](docs/region_decision.md)
- [データの出典・ライセンス・加工方法](docs/data_sources.md)

## 限界と今後の課題
- 医療機関は国土数値情報の2020年度版で、休止・閉院は未反映。
- 人口は2025年推計（2020年国勢調査ベース）。
- バスに乗った場合の所要時間は計算していない（今後の課題）。
- 使ったバスデータに停留所がない地区にも、予約制のデマンドタクシーなど別の交通手段がある。
