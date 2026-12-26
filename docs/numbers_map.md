# 数字と丸めの対応表

`python -m tools.make_numbers` で作る。手で直さない。資料では「表示」をそのまま使う。

- 元の値は、メッシュごとに小数第1位へ丸めた地図の値から集計している。人口は、合計したあとで整数に丸める。このため、階級ごとの人数の合計は、全体と1〜2人ずれることがある。
- 差の平均は、各メッシュの差の平均。平均どうしの引き算とは、丸めで0.1分ずれる。
- 地図の見出しと吹き出しは、集計値をさらに整数へ丸めて「約」を付ける（例：差の平均は「約19分」）。
- 「同じ表記がある場所」は、文字列が一致したファイル。画面の app.js は実行時に値を入れるため、ここには出ない。

| 項目 | 表示 | 丸め | 値の場所（docs/data/） | 同じ表記がある場所 |
|---|---|---|---|---|
| 65歳以上人口（市全体） | 27,428人 | 整数 | `summary.json: pop_65plus` | — |
| 計算したメッシュ | 516メッシュ | 整数 | `summary.json: meshes` | — |
| 徒歩のみ30分超の65歳以上人口 | 5,706人 | 整数 | `summary.json: elderly_pop_over_threshold` | README.md |
| 徒歩のみ30分超の割合 | 20.8% | %の小数第1位（元の値は小数第3位まで） | `summary.json: elderly_share_over_threshold` | — |
| 平均 車で | 1.9分 | 小数第1位 | `summary.json: weighted_mean_min > car` | README.md |
| 平均 徒歩のみ | 20.6分 | 小数第1位 | `summary.json: weighted_mean_min > walk_only` | README.md |
| 平均 差（徒歩のみ−車） | 18.6分 | 小数第1位 | `summary.json: weighted_mean_min > gap` | README.md |
| 平均どうしの引き算（徒歩のみ−車） | 18.7分 | 小数第1位 | `summary.json: walk_mean_minus_car_mean_min` | README.md |
| 車で 10分まで | 27,004人 | 整数 | `summary.json: pop_65plus_by_band > car > 0-10` | README.md |
| 車で 10分超〜20分 | 424人 | 整数 | `summary.json: pop_65plus_by_band > car > 10-20` | README.md |
| 車で 20分超〜30分 | 0人 | 整数 | `summary.json: pop_65plus_by_band > car > 20-30` | README.md、cards.html |
| 車で 30分超 | 0人 | 整数 | `summary.json: pop_65plus_by_band > car > 30+` | README.md、cards.html |
| 徒歩のみ 10分まで | 11,577人 | 整数 | `summary.json: pop_65plus_by_band > walk_only > 0-10` | README.md |
| 徒歩のみ 10分超〜20分 | 7,374人 | 整数 | `summary.json: pop_65plus_by_band > walk_only > 10-20` | README.md |
| 徒歩のみ 20分超〜30分 | 2,771人 | 整数 | `summary.json: pop_65plus_by_band > walk_only > 20-30` | README.md |
| 徒歩のみ 30分超 | 5,706人 | 整数 | `summary.json: pop_65plus_by_band > walk_only > 30+` | README.md |
| バス停から直線500m以内（全停留所） | 73.7% | %の小数第1位（元の値は小数第3位まで） | `summary.json: bus_coverage_straight_500m > any` | — |
| 同（平日8便以上、両方向合計） | 73.6% | %の小数第1位（元の値は小数第3位まで） | `summary.json: bus_coverage_straight_500m > trips_8plus` | — |
| 同（平日30便以上、両方向合計） | 44.7% | %の小数第1位（元の値は小数第3位まで） | `summary.json: bus_coverage_straight_500m > trips_30plus` | — |
| 使った医療機関（市内） | 43施設 | 整数 | `summary.json: sensitivity_medical > published > facilities_in_city` | README.md |
| 最寄りの候補に入れた医療機関（市内＋市外） | 121施設 | 整数 | `medical_area.json: facilities_used` | — |
| 最寄りの候補に入れた市外の医療機関（市の境界から直線5km以内） | 78施設 | 整数 | `medical_area.json: facilities_outside` | README.md |
| 徒歩のみで、最寄りが市外の施設になる65歳以上人口 | 1,177人 | 整数 | `medical_area.json: outside_nearest > walk_only > pop_65plus` | README.md |
| 車で、最寄りが市外の施設になる65歳以上人口 | 1,443人 | 整数 | `medical_area.json: outside_nearest > car > pop_65plus` | README.md |
| 徒歩に加えた紐づけ分の平均 | 0.97分 | 小数第2位 | `summary.json: snap > walk_added_min` | README.md |
| 行きにくさが重なる65歳以上人口（市全体） | 3,979人 | 整数 | `facts.json: all_districts > pop_65plus` | README.md、cards.html |
| 同じく割合 | 14.5% | %の小数第1位（元の値は小数第3位まで） | `facts.json: all_districts > share_of_city_65plus` | README.md、cards.html |
| カードの4地区の合計 | 2,956人 | 整数 | `facts.json: all_districts > cards_pop_65plus` | cards.html |
| 地区A 名前 | 向郷付近 | なし | `facts.json: districts > 0 > name` | cards.html |
| 地区A 65歳以上人口 | 1,795人 | 整数 | `facts.json: districts > 0 > pop_65plus` | cards.html |
| 地区A 市全体に占める割合 | 6.5% | %の小数第1位（元の値は小数第3位まで） | `facts.json: districts > 0 > share_of_city_65plus` | cards.html |
| 地区A 徒歩のみの平均 | 43.0分 | 小数第1位 | `facts.json: districts > 0 > walk_only_mean_min` | cards.html |
| 地区A 車の平均 | 4.1分 | 小数第1位 | `facts.json: districts > 0 > car_mean_min` | cards.html |
| 地区A 最寄りのバス停まで徒歩の平均（**資料では使わない**） | 125.8分 | 小数第1位 | `facts.json: districts > 0 > bus_stop_walk_mean_min` | — |
| 地区A 最寄りの停留所まで直線（いちばん近い場所） | 2.3km | 小数第1位 | `facts.json: districts > 0 > bus_stop_straight_nearest_km` | cards.html |
| 地区A 平日の便数の最小（両方向合計） | 5便 | 整数 | `facts.json: districts > 0 > trips_lowest` | — |
| 地区A 平日の便数の最大（両方向合計） | 26便 | 整数 | `facts.json: districts > 0 > trips_highest` | — |
| 地区A 試算：停留所を1か所足したとき500m圏に入る65歳以上人口の最大 | 136人 | 整数 | `facts.json: districts > 0 > trial_one_stop_pop_65plus` | cards.html |
| 地区A 試算：停留所を1か所足したときに届く割合（上の人数÷地区の65歳以上人口） | 8% | %の整数 | `facts.json: districts > 0 > trial_one_stop_pop_65plus ÷ pop_65plus` | — |
| 地区B 名前 | 尾車付近 | なし | `facts.json: districts > 1 > name` | cards.html |
| 地区B 65歳以上人口 | 499人 | 整数 | `facts.json: districts > 1 > pop_65plus` | cards.html |
| 地区B 市全体に占める割合 | 1.8% | %の小数第1位（元の値は小数第3位まで） | `facts.json: districts > 1 > share_of_city_65plus` | cards.html |
| 地区B 徒歩のみの平均 | 50.4分 | 小数第1位 | `facts.json: districts > 1 > walk_only_mean_min` | cards.html |
| 地区B 車の平均 | 4.9分 | 小数第1位 | `facts.json: districts > 1 > car_mean_min` | cards.html |
| 地区B 最寄りのバス停まで徒歩の平均 | 28.8分 | 小数第1位 | `facts.json: districts > 1 > bus_stop_walk_mean_min` | cards.html |
| 地区B 最寄りの停留所まで直線（いちばん近い場所） | 0.5km | 小数第1位 | `facts.json: districts > 1 > bus_stop_straight_nearest_km` | — |
| 地区B 平日の便数の最小（両方向合計） | 7便 | 整数 | `facts.json: districts > 1 > trips_lowest` | app.js |
| 地区B 平日の便数の最大（両方向合計） | 36便 | 整数 | `facts.json: districts > 1 > trips_highest` | cards.html |
| 地区B 試算：停留所を1か所足したとき500m圏に入る65歳以上人口の最大 | 114人 | 整数 | `facts.json: districts > 1 > trial_one_stop_pop_65plus` | cards.html |
| 地区B 試算：停留所を1か所足したときに届く割合（上の人数÷地区の65歳以上人口） | 23% | %の整数 | `facts.json: districts > 1 > trial_one_stop_pop_65plus ÷ pop_65plus` | — |
| 地区C 名前 | 吉野付近 | なし | `facts.json: districts > 2 > name` | cards.html |
| 地区C 65歳以上人口 | 359人 | 整数 | `facts.json: districts > 2 > pop_65plus` | cards.html |
| 地区C 市全体に占める割合 | 1.3% | %の小数第1位（元の値は小数第3位まで） | `facts.json: districts > 2 > share_of_city_65plus` | cards.html |
| 地区C 徒歩のみの平均 | 47.5分 | 小数第1位 | `facts.json: districts > 2 > walk_only_mean_min` | cards.html |
| 地区C 車の平均 | 4.7分 | 小数第1位 | `facts.json: districts > 2 > car_mean_min` | cards.html |
| 地区C 最寄りのバス停まで徒歩の平均（**資料では使わない**） | 169.1分 | 小数第1位 | `facts.json: districts > 2 > bus_stop_walk_mean_min` | — |
| 地区C 最寄りの停留所まで直線（いちばん近い場所） | 5.9km | 小数第1位 | `facts.json: districts > 2 > bus_stop_straight_nearest_km` | cards.html |
| 地区C 平日の便数の最小（両方向合計） | 10便 | 整数 | `facts.json: districts > 2 > trips_lowest` | — |
| 地区C 平日の便数の最大（両方向合計） | 10便 | 整数 | `facts.json: districts > 2 > trips_highest` | — |
| 地区C 試算：停留所を1か所足したとき500m圏に入る65歳以上人口の最大 | 111人 | 整数 | `facts.json: districts > 2 > trial_one_stop_pop_65plus` | cards.html |
| 地区C 試算：停留所を1か所足したときに届く割合（上の人数÷地区の65歳以上人口） | 31% | %の整数 | `facts.json: districts > 2 > trial_one_stop_pop_65plus ÷ pop_65plus` | — |
| 地区D 名前 | 大井戸付近 | なし | `facts.json: districts > 3 > name` | cards.html |
| 地区D 65歳以上人口 | 303人 | 整数 | `facts.json: districts > 3 > pop_65plus` | cards.html |
| 地区D 市全体に占める割合 | 1.1% | %の小数第1位（元の値は小数第3位まで） | `facts.json: districts > 3 > share_of_city_65plus` | cards.html |
| 地区D 徒歩のみの平均 | 60.8分 | 小数第1位 | `facts.json: districts > 3 > walk_only_mean_min` | cards.html |
| 地区D 車の平均 | 5.4分 | 小数第1位 | `facts.json: districts > 3 > car_mean_min` | cards.html |
| 地区D 最寄りのバス停まで徒歩の平均 | 18.1分 | 小数第1位 | `facts.json: districts > 3 > bus_stop_walk_mean_min` | cards.html |
| 地区D 最寄りの停留所まで直線（いちばん近い場所） | 0.5km | 小数第1位 | `facts.json: districts > 3 > bus_stop_straight_nearest_km` | — |
| 地区D 平日の便数の最小（両方向合計） | 10便 | 整数 | `facts.json: districts > 3 > trips_lowest` | — |
| 地区D 平日の便数の最大（両方向合計） | 37便 | 整数 | `facts.json: districts > 3 > trips_highest` | cards.html |
| 地区D 試算：停留所を1か所足したとき500m圏に入る65歳以上人口の最大 | 98人 | 整数 | `facts.json: districts > 3 > trial_one_stop_pop_65plus` | cards.html |
| 地区D 試算：停留所を1か所足したときに届く割合（上の人数÷地区の65歳以上人口） | 32% | %の整数 | `facts.json: districts > 3 > trial_one_stop_pop_65plus ÷ pop_65plus` | — |
| 照合 地点の数 | 10地点 | なし | `spot_check.json: points` | README.md、index.html、cards.html |
| 照合 徒歩が合格した地点 | 8地点 | なし | `spot_check.json: walk_ok_points` | README.md |
| 照合 徒歩が外れた地点 | 2地点 | なし | `spot_check.json: walk_ng_points` | README.md |
| 照合 徒歩：5番の計算した距離÷地図アプリの距離 | 51% | なし | `spot_check.json: walk_ng_calc_over_map > 5` | README.md |
| 照合 徒歩：10番の計算した距離÷地図アプリの距離 | 64% | なし | `spot_check.json: walk_ng_calc_over_map > 10` | README.md |
| 照合 車：地図アプリのほうが長い地点 | 9地点 | なし | `spot_check.json: car_map_longer_points` | README.md、index.html、cards.html |
| 照合 車：長い分の最小 | 0.4分 | 小数第1位 | `spot_check.json: car_map_longer_least_min` | — |
| 照合 車：長い分の最大 | 3.4分 | 小数第1位 | `spot_check.json: car_map_longer_most_min` | README.md、index.html、cards.html |
| 照合 車：地図アプリのほうが短い地点 | 1地点 | なし | `spot_check.json: car_map_shorter_points` | README.md、index.html、cards.html |
| 照合 車：短い分の最大 | 2.1分 | 小数第1位 | `spot_check.json: car_map_shorter_most_min` | README.md、index.html、cards.html |
| 感度確認（除外なし（比較用））30分超の65歳以上人口 | 5,693人 | 整数 | `sensitivity_walk.json: 除外なし（比較用） > elderly_pop_over_threshold` | — |
| 感度確認（除外なし（比較用））割合 | 20.8% | %の小数第1位（元の値は小数第3位まで） | `sensitivity_walk.json: 除外なし（比較用） > share_over_threshold` | — |
| 感度確認（除外なし（比較用））徒歩のみの平均 | 20.6分 | 小数第1位 | `sensitivity_walk.json: 除外なし（比較用） > walk_only_mean_min` | README.md |
| 感度確認（農道・林道（track）を除く）30分超の65歳以上人口 | 5,755人 | 整数 | `sensitivity_walk.json: 農道・林道（track）を除く > elderly_pop_over_threshold` | README.md |
| 感度確認（農道・林道（track）を除く）割合 | 21.0% | %の小数第1位（元の値は小数第3位まで） | `sensitivity_walk.json: 農道・林道（track）を除く > share_over_threshold` | — |
| 感度確認（農道・林道（track）を除く）徒歩のみの平均 | 20.8分 | 小数第1位 | `sensitivity_walk.json: 農道・林道（track）を除く > walk_only_mean_min` | — |
| 感度確認（農道・林道・山道・階段を除く）30分超の65歳以上人口 | 5,755人 | 整数 | `sensitivity_walk.json: 農道・林道・山道・階段を除く > elderly_pop_over_threshold` | README.md |
| 感度確認（農道・林道・山道・階段を除く）割合 | 21.0% | %の小数第1位（元の値は小数第3位まで） | `sensitivity_walk.json: 農道・林道・山道・階段を除く > share_over_threshold` | — |
| 感度確認（農道・林道・山道・階段を除く）徒歩のみの平均 | 21.0分 | 小数第1位 | `sensitivity_walk.json: 農道・林道・山道・階段を除く > walk_only_mean_min` | README.md |
| 感度確認（車道のみ（住宅道路以上））30分超の65歳以上人口 | 5,755人 | 整数 | `sensitivity_walk.json: 車道のみ（住宅道路以上） > elderly_pop_over_threshold` | README.md |
| 感度確認（車道のみ（住宅道路以上））割合 | 21.0% | %の小数第1位（元の値は小数第3位まで） | `sensitivity_walk.json: 車道のみ（住宅道路以上） > share_over_threshold` | — |
| 感度確認（車道のみ（住宅道路以上））徒歩のみの平均 | 21.0分 | 小数第1位 | `sensitivity_walk.json: 車道のみ（住宅道路以上） > walk_only_mean_min` | README.md |
