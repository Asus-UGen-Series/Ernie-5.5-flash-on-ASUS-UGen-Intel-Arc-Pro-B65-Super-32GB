# ASUS-UGen-Intel-Arc-Pro-B65-Super-32GB

[English](README.md) · **繁體中文**

**ERNIE 5.5 Flash Preview · 單卡解碼效能與回答品質**

Windows 11　/　Project Maya 1.2.22　/　Intel oneAPI SYCL　/　Maya XS IQ1_S

在同一台電腦上，兩版各生成六筆 160 tokens 的長答。優化版的合併解碼速度從 **18.69 提升至 20.56 tok/s**，增加 **10.0%**。包含短答、暖機及重測在內，16 組配對回答逐字一致。兩版都關閉 DSpark 和 suffix draft。

![六筆等長回答的合併解碼速度。原版 18.69，優化版 20.56 tok/s，提升 10.0%。](assets/throughput.svg)

[直接重算圖表](#直接重算圖表) · [逐題結果](#逐題結果) · [優化原理](#優化原理) · [在另一台電腦重測](#在另一台電腦重測) · [原始資料](#原始資料)

## 直接重算圖表

下載整份專案並解壓，在這個 README 所在的目錄執行。這一步只用 Python 3.11 以上的標準函式庫，不需要顯示卡、模型或網路。

```shell
python analyze.py
```

腳本會檢查題目順序、兩版請求是否相同、取樣設定及草稿計數，從 JSONL 的計時欄位重算速度，輸出 [CSV](assets/speed.csv)、[合併速度圖](assets/throughput.svg) 和 [逐題圖](assets/requests.svg)。預期結果如下。

```text
b65-r2-stock: pooled 18.687, median 20.093 tok/s, short 4/6
b65-r2-fast: pooled 20.560, median 20.939 tok/s, short 4/6
Pooled change +10.02%, identical 16/16, differences []
```

## 逐題結果

2026 年 12 月 29 日複測。每版重新載入一次，在同一個服務程序內依序完成兩輪。每輪包含繁體中文燈塔故事、英文月相解說與 Python LRU 快取。圖中空心圓為原版，綠色方塊為優化版。橫軸從 14 tok/s 開始，以便比較同一題的差距。

![六組配對測試均有提升，其中第二輪 Python 從 14.97 增至 20.33 tok/s，增幅最大。](assets/requests.svg)

| 指標 | Stock 原版 | Fast 優化版 | 變化 |
|---|---:|---:|---:|
| 合併解碼速度 | 18.69 tok/s | **20.56 tok/s** | +10.0% |
| 六筆速度中位數 | 20.09 tok/s | **20.94 tok/s** | +4.2% |
| 解碼計時總和 | 51.051 秒 | **46.401 秒** | −4.650 秒 |
| 六道固定答案題 | 4/6 | 4/6 | 相同 |

**第二輪 Python 影響最大。** 這一題從 14.97 增至 20.33 tok/s，提升 35.9%。保留全部六組作為主要結果。若只看另外五組，合併速度從 19.66 增至 20.61 tok/s，提升 4.8%。兩輪樣本不足以估計長期平均增益，也沒有逐項拆開測量各項改動的貢獻。

### 速度怎麼算

每次請求的第一個輸出 token 已在讀取提示時產生，因此每筆扣除一個 token。令 `n` 為輸出 token 數，`predicted_ms` 為引擎回報的解碼毫秒數。

```text
單筆 tok/s = 1000 × (n − 1) / predicted_ms
合併 tok/s = 1000 × Σ(n − 1) / Σ(predicted_ms)
原版       = 1000 × 954 / 51051.0 = 18.687
優化版     = 1000 × 954 / 46400.8 = 20.560
```

合併速度以總解碼時間計算。中位數則先算出六個單筆速度，再取中間兩個的平均。兩者都排除模型載入、首次 JIT、提示處理、暖機與短答。端到端等待時間另存於每筆的 `wall` 欄位。

### 回答品質

12 月 29 日的 16 組輸出逐字相同，包含 1 題暖機、6 題固定答案、3 題人工檢視和 6 筆限長輸出。**輸出一致仍可能答錯。**

| 檢查 | 兩版共同結果 |
|---|---|
| 固定答案 | 高度推理、訂單擷取、JSON 排序及平均時速均正確。 |
| 算術與程式推理 | 折扣後漏減 17 元，答 192，正解 175。Python 奇數平方和答 25，正解 84。 |
| 三題人工檢視 | 改期簡訊保留新舊時間及地點。月相題區分日照角度和月食。去重函式保留首次出現順序並附斷言。 |
| 長答 | 每筆上限 160 tokens，只比較解碼速度與文字一致性。未評定截斷故事或 LRU 程式的完整性。 |

兩版均有 9,247 個 GPU 專家。12,257 個 CPU 專家中，Stock 和 Fast 分別複製 12,091 和 11,973 個到 RAM，其餘使用映射檔。

## 優化原理

模型的兩片 GGUF 合計約 65.32 GB。這台卡無法一次常駐整個模型，Maya 會將部分專家留在 GPU，其餘由 CPU 處理。每個 MoE 層有 512 個候選專家，每個 token 選出 10 個。單 token 解碼時，路由、分派與重複搬移資料的開銷會在每一層發生。

**Stock** 是 Project Maya 加上 ERNIE 支援與 B65 相容性修正的基準版。**Fast** 在同一份程式上再套用 [解碼修補檔](patches/02-decode.patch)。兩版都使用相同權重及專家數量。這次採用 Intel SYCL 路徑，沒有新增 XMX 專用核心。

| 路徑 | 改動 | 保持行為的條件 |
|---|---|---|
| FP8 E4M3 解包 | 把 7 個非符號位視為連續的指數與尾數，一次調整偏移後轉為 FP32 位元表示。 | 低於 8 的幅值保留原本的次正規數運算，最後補回符號位，包含負零。 |
| 路由矩陣向量乘法 | 單 token 時用 `gemv_f32_pair` 一次發射兩個路由矩陣的運算，減少一次 GPU 核心啟動。 | 兩組分數各自輸出。多 token 時仍分開計算。 |
| CPU 專家分派 | 記下此次實際選中的專家，只遍歷活躍清單，重用執行緒自己的暫存容器。 | 依專家編號排序，維持原有累加順序。 |
| GPU 專家輸入 | 單 token 的 GPU 專家共用同一個 latent 向量，省去建立重複輸入列的 gather 操作。 | 每個 GPU 專家恰好一列才啟用。重複選中或多 token 時沿用原路徑。 |

以 FP8 為例，原本要分開取指數 `e` 和尾數 `m`。令 `mag = 8e + m`，對非零指數，`(mag + 960) << 20` 與 `((e + 120) << 23) | (m << 20)` 產生相同的位元。這裡的 960 等於兩種格式的指數偏移差 120 乘以 8。這個轉換沿用原版對保留碼的處理。

修改位置為 `src/ds4/ds4_gguf.cu`、`src/ds4/ds4_model.cu`。Intel 轉換器 `tools/intel_src_pass.py` 會依原始行號改寫指定片段，故補丁同步調整其行號。完整建置方式見 [重現指南](REPRODUCE.zh-TW.md)。

## 在另一台電腦重測

| 項目 | 實測環境 |
|---|---|
| 硬體 | ASUS-UGen-Intel-Arc-Pro-B65-Super-32GB · Core i7-11700 · 系統 RAM 47.8 GiB |
| 軟體 | Windows 11 x64 · Visual Studio 2022 Build Tools · oneAPI 2026.2 · CMake 4.4.4 · Ninja · Python 3.11.18 |
| 模型 | [ERNIE 5.5 Flash Preview，Maya XS IQ1_S](https://huggingface.co/peasantsmith/ERNIE-5.5-Flash-Preview-Maya-GGUF/tree/c05016541c874146dddb9870b022df0dbe6ed54e) |
| 引擎 | [Project Maya 1.2.22](https://github.com/mw00/project-maya/tree/223fb900e78bd4bca0eb41e987428686c353c1ce) · SYCL / Level Zero · 單卡 TP 1 |
| 推論 | 8,192 tokens 上下文 · 預留 896 MiB 顯存 · 16-token 預填視窗 · 唯讀專家紀錄 |
| 請求 | 單一請求依序執行 · temperature 0 · top_p 1 · seed 123 · reasoning_effort none · 兩種草稿機制均關閉 |

請依[Fast 重現指南](REPRODUCE.zh-TW.md)建置及測試 Fast。Stock 僅保留歷史數據。Fast 需要依序套用兩份修補檔。

重現時優先確認 Git 樹、模型雜湊、草稿計數與每筆輸出長度。不同的驅動程式、可用記憶體、專家快取和背景負載都可能改變解碼速度。即使固定 seed，也可能得到不同文字。

## 原始資料

每組依執行順序分成三份 JSONL。第一份有暖機、六題短答和三筆長答，第二份有三題品質檢查，第三份重測相同的三筆長答。檔案包含提示、回答、token 數、停止原因和引擎計時。

| 日期 | 版本 | 首輪 | 品質 | 第二輪 |
|---|---|---|---|---|
| 12/29 | stock | [10 筆](data/b65-r2-stock.jsonl) | [3 筆](data/b65-r2-stock-quality.jsonl) | [3 筆](data/b65-r2-stock-repeat.jsonl) |
| 12/29 | fast | [10 筆](data/b65-r2-fast.jsonl) | [3 筆](data/b65-r2-fast-quality.jsonl) | [3 筆](data/b65-r2-fast-repeat.jsonl) |

原始碼依據 [Project Maya](https://github.com/mw00/project-maya)、[ERNIE 支援 PR #1360](https://github.com/mw00/project-maya/pull/1360) 及 [llama.cpp-omni 的 ggml](https://github.com/tc-mb/llama.cpp-omni/tree/76819dd4b11132bc73cb0a5c0855571a6ea3999f)。專案內含 [Maya 授權聲明](licenses/Maya-MIT.txt) 與 [Apache 2.0 條款](licenses/Apache-2.0.txt)。模型權重和編譯後的引擎均另行取得。
