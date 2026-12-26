# AGENTS.md — おとなりの足（縮小版）

## ゴール
- 締切：2026-12-27 23:59（本応募）。人間の作業可能時間は合計約15時間。
- 成果物：1地域で動く静的Web地図、再現可能なパイプライン、README。GitHub Pagesで公開する。
- 目的：免許返納後も出かけられる街を考える材料として、「車がある場合」と「高齢の歩行」で病院へ行きやすさがどれだけ違うかを、500mメッシュ単位で地図化する。
- 今回やらないこと：勾配、買い物施設、複数地域、AIのリアルタイム呼び出し、船橋の診断、シミュレーション、過去事例での検証。余力があっても、先に必須を完成させる。

## 進め方のルール（開発役）
- 1回の作業は1〜2時間で終わる大きさにする。終わったら変更点・実行方法・未解決点を短く報告する。
- 先に受入条件（tests/）を書き、それを通す実装を行う。
- 生データはコミットしない。取得スクリプトと出典・ライセンス表記だけをコミットする。
- 秘密情報、個人情報は扱わない。
- 数値を出すのはプログラムのみ。文章（提案カード）のために数値を推測しない。

## レビュー役のルール
- 開発役の差分を、このファイルの「計算仕様」と「品質ゲート」に照らして確認する。
- 特に次を点検する：座標の順序（緯度経度）、座標系、単位（m・分・秒）、歩行速度の値、メッシュコードの変換、GTFSの運行日の扱い、ゼロ除算と欠損。
- 問題があれば修正案つきで返す。レビュー役自身は大きな実装をしない。

## Task 0：地域選定ゲート（最初に実施）
候補（いずれもGTFSデータリポジトリ上のURL。ライセンスと有効期限は取得時に再確認する）
1. 君津市
   - https://api.gtfs-data.jp/v2/organizations/kimitsucity/feeds/Kimitsu_City_Community_Bus/files/feed.zip
   - https://api.gtfs-data.jp/v2/organizations/kimitsucity/feeds/Local_buses_via_Kimitsu_City/files/feed.zip
2. 香取市
   - https://api.gtfs-data.jp/v2/organizations/katoricity/feeds/katori-junkan/files/feed.zip

合格条件（すべて満たす地域を採用）
- feed_end_date が 2027-02-21 以降。
- 停留所が100か所以上。
- 医療機関が地域内に10件以上。
- 500mメッシュの65歳以上人口が取得できる（e-Statの国勢調査メッシュ統計、または国土数値情報のメッシュ別将来推計人口。取得しやすい方）。
結果を docs/region_decision.md に記録する。不合格の場合は次の候補へ。両方不合格なら作業を止めて人間に報告する。

## データ
- 医療機関：国土数値情報（https://nlftp.mlit.go.jp/ksj/）。ブラウザから手動ダウンロードが必要な場合は、人間が data/raw/ に置く。
- 人口：上記のメッシュ統計（65歳以上人口が必須）。
- 道路網：OpenStreetMap（osmnx）。
- 出典とライセンス表記を README と docs/data_sources.md にまとめる。

## 計算仕様
- メッシュ：500m。メッシュコードから矩形と重心を作る。
- 歩行速度：一般＝分速80m、高齢＝分速60m（設定ファイルで変更可能。出典は目黒区の資料の仮定と国の徒歩圏の考え方。READMEに明記）。
- 車：osmnxのdriveネットワークと既定速度。信号・渋滞は考慮しない（目安である旨を明記）。
- 病院までの時間：施設を最寄りノードに紐づけ、グラフを反転して多始点ダイクストラ（networkx.multi_source_dijkstra_path_length）で全ノードの時間を求め、メッシュ重心の最寄りノードの値を使う。
- 指標：
  1. car_min_to_hospital
  2. walk_elderly_min_to_hospital
  3. gap_min（2から1を引いた値）
  4. nearest_bus_stop_walk_min（高齢の歩行）
  5. bus_trips_per_weekday（最寄り停留所の平日の便数。GTFSのcalendarとcalendar_datesから代表的な平日を1日決める）
  6. elderly_pop_over_threshold（高齢の歩行が閾値超のメッシュの65歳以上人口。閾値は設定ファイル、初期値30分）
- 出力：data/processed/mesh_metrics.geojson、docs/data/mesh_metrics.geojson（公開用）。

## リポジトリ構成
- pipeline/（取得、前処理、計算）、tests/、tools/（数値検査）、docs/（GitHub Pagesの公開物）、config/、README.md
- 再生成は1コマンドで行えること（例：python -m pipeline.run）。

## 画面（docs/index.html）
- 静的ページ。地図ライブラリはMapLibreまたはLeaflet。
- レイヤー切替：①車で病院まで ②高齢の歩行で病院まで ③差 ④バス停までの徒歩と便数。
- 凡例、出典、限界、「返納を促すものではない」旨の注意書きを画面に載せる。
- スマホで表示でき、文字は大きく、コントラストは高く。特別な環境構築を不要にする。

## 品質ゲート
- tests/ が通る（停留所数、有効期限、メッシュ数、指標の範囲）。
- 人間による10地点の照合（docs/spot_check.csv）。地図アプリで算出した時間と、指標1・2の差を記録する。
- tools/check_numbers.py：提案カード内の数字がすべて mesh_metrics の集計値と一致することを確認する。
- READMEに再現手順・出典・限界を書く。

## タスク（順に実施）
- Task 0：地域選定ゲート。
- Task 1：データ取得と前処理（GTFS、医療機関、人口、道路網）。
- Task 2：計算（指標1〜6）とテスト。
- Task 3：GeoJSON出力と画面（レイヤー切替、凡例、注意書き）。
- Task 4：数値検査と、提案カード用の集計表（地区ごとの数値）。
- Task 5：README、出典表記、GitHub Pagesの公開設定。
- Task 6：余力があれば、デモ動画用の画面の整備。

## タイムボックスと切る順番
- Task 0〜2は合計5時間以内。超えたら、指標4・5を後回しにして、先に1〜3と画面を完成させる。
- 時間が足りなければ、次の順に切る：Task 6 → 指標4・5 → 提案カード。
- 説明資料（PDF）が審査の中心。開発が遅れても、資料の作成時間は削らない。
