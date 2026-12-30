# 在 Windows 11 上重現 ERNIE 的 B65 解碼測試

[English](REPRODUCE.md) · **繁體中文**

[回到測試報告](README.zh-TW.md) · [兩版建置腳本](reproduce.py) · [固定題目與請求](compare.py) · [計分與繪圖](analyze.py)

使用 `python analyze.py` 離線核對歷史比較。以下步驟在新目錄中只建置 Fast，無需 DSpark 權重。

## 1. 準備工具

安裝 Git、Python 3.11 x64、Visual Studio 2022 Build Tools 的 C++ 桌面工具與 Windows SDK、Intel oneAPI DPC++/C++ 編譯器、CMake、Ninja、支援 Level Zero 的 Intel 顯示驅動。實測工具版本見[報告](README.zh-TW.md)。使用短路徑，例如 `C:\b65`，確保該資料夾內可看到 `reproduce.py`。兩片模型約 65.32 GB，另需空間存放原始碼、索引、Fast 建置輸出和 SYCL 快取。

以下命令在 **Windows 命令提示字元（cmd.exe）** 中執行。先切換到本專案根目錄。若使用其他安裝路徑，請先設定 `VS2022INSTALLDIR` 和 `B65_ONEAPI`，分別指向 Visual Studio 根目錄及含有 `setvars.bat` 的 oneAPI 根目錄。

```bat
cd /d C:\b65
py -3.11 -m venv .venv
call intel-env.cmd
.venv\Scripts\python.exe -m pip install -r requirements.txt
```

[intel-env.cmd](intel-env.cmd) 預設選取 `level_zero:0`。用 `sycl-ls` 確認選到 B65。若列出其他裝置，可先在該視窗執行 `set "ONEAPI_DEVICE_SELECTOR="` 後再執行 `sycl-ls` 列出所有裝置，然後使用 `set "ONEAPI_DEVICE_SELECTOR=level_zero:1"` 等命令指定實際索引。引擎的 `--gpus 0` 表示篩選後的第一個裝置。新開的服務視窗需再次設定環境。

[requirements.txt](requirements.txt) 記錄測試環境安裝的套件版本。記下實際驅動和工具版本，方便比較不同機器的結果。

```bat
.venv\Scripts\python.exe --version
icx --version
cmake --version
ninja --version
powershell -NoProfile -Command "Get-CimInstance Win32_VideoController | Select-Object Name,DriverVersion"
```

## 2. 取得固定版本並編譯

```bat
.venv\Scripts\python.exe reproduce.py sources
.venv\Scripts\python.exe reproduce.py build
```

從 GitHub 取得指定版本至 `.work`，在同一個 Maya 工作樹依序套用兩份補丁，以 Ninja、icx、Release 和 `MAYA_ENABLE_SYCL=ON` 編譯 Fast。

| 用途 | Git 提交或檔案 |
|---|---|
| Project Maya 1.2.22 | [223fb900e78bd4bca0eb41e987428686c353c1ce](https://github.com/mw00/project-maya/tree/223fb900e78bd4bca0eb41e987428686c353c1ce) |
| ggml 來源 | [76819dd4b11132bc73cb0a5c0855571a6ea3999f](https://github.com/tc-mb/llama.cpp-omni/tree/76819dd4b11132bc73cb0a5c0855571a6ea3999f) |
| 第一步 | [ERNIE 與 B65 支援](patches/01-ernie55-b65.patch) |
| 第二步 | [解碼優化](patches/02-decode.patch) |

腳本以 `git apply --check --index` 檢查後套用，透過 `git write-tree` 核對下列 Git 樹物件 ID。它們代表已套用修補檔的目錄內容，與起始提交 ID 不同。毋須另外合併 PR。請保留兩份修補檔原始換行格式。

```text
step1 959db9bd951ac5499bde63244212c461b37a9625
fast  666f885e9a2b70b109cb2e9c010439aa635fc831
```

預期執行檔 `.work/build-fast/maya-ds4.exe`

## 3. 取得 Maya XS 權重並建立索引

從 [Maya GGUF 的固定版本](https://huggingface.co/peasantsmith/ERNIE-5.5-Flash-Preview-Maya-GGUF/tree/c05016541c874146dddb9870b022df0dbe6ed54e) 下載下面兩片，檔名及 SHA-256 必須相符。既有模型可直接以 `--model` 指定路徑，毋須重複下載。

| 分片 | SHA-256 |
|---|---|
| [00001](https://huggingface.co/peasantsmith/ERNIE-5.5-Flash-Preview-Maya-GGUF/resolve/c05016541c874146dddb9870b022df0dbe6ed54e/ERNIE-5.5-Flash-Preview-Maya-XS-IQ1_S-00001-of-00002.gguf) | `98ef1f52630c848a2b23977a2e655ffdc54675d690e40d5d48290dc8daf403e4` |
| [00002](https://huggingface.co/peasantsmith/ERNIE-5.5-Flash-Preview-Maya-GGUF/resolve/c05016541c874146dddb9870b022df0dbe6ed54e/ERNIE-5.5-Flash-Preview-Maya-XS-IQ1_S-00002-of-00002.gguf) | `1af9e9b4a2669dffa572bd4cf526d71953e92555dd2237e9bf931d0be896f892` |

預設路徑如下。請勿把其他量化大小或草稿分片放入這個目錄。

```text
models/
└── Maya-XS/
    ├── ERNIE-5.5-Flash-Preview-Maya-XS-IQ1_S-00001-of-00002.gguf
    └── ERNIE-5.5-Flash-Preview-Maya-XS-IQ1_S-00002-of-00002.gguf
```

```bat
.venv\Scripts\python.exe reproduce.py pack
```

腳本會讀取完整分片驗證 SHA-256，然後呼叫 Maya 的 `tools/ds4/pack_ernie55.py` 產生 `maya-ds4` 下的索引、輔助權重和 tokenizer。引擎直接讀取原有 GGUF。為保護已有資料，若已存在 `maya-ds4`，腳本會停止。已有同版本且路徑正確的索引可以略過 pack。外部模型目錄需在 pack 和每次 serve 指令末尾都加上例如 `--model "D:\models\Maya-XS"`。

## 4. 重測 Fast

先釋出 GPU 記憶體及 8098 埠，確認裝置。視窗 A 的服務會驗證[唯讀專家紀錄](data/expert-profile.bin)並載入 Fast。

~~~bat
.venv\Scripts\python.exe reproduce.py serve fast
~~~

**視窗 B** 在相同專案根目錄開啟。等視窗 A 出現 `ready`，先確認 API 顯示 `ernie-5.5-flash-preview`，再執行固定題序。

新結果與歷史 Stock 比較，硬體與負載差異也會影響增幅。

~~~bat
cd /d C:\b65
curl.exe -fsS http://127.0.0.1:8098/v1/models
.venv\Scripts\python.exe reproduce.py bench fast01
.venv\Scripts\python.exe analyze.py --input experiments --reference-dir data --fast fast01 --out experiments\result01
~~~

首次 JIT 曾耗時約 13 分鐘。等最後一題 Python 完成，再於 A 按 Ctrl+C。每次使用新標籤。

## 5. 判讀與排查

- **先檢查測試條件。** 原始命令列、權重路徑與環境參數保存在 `.work\fast.json`。檢查 `--dspark none`、`--suffix-draft 0`、`--cpu-threads 7`、`--tp 1`、`--profile-readonly`。兩版每筆的 `draft_n` 和 `draft_n_accepted` 都應為 0。
- **記錄實際分配。** 在 `.work\fast.log` 搜尋 `in VRAM` 和 `copied into RAM`。引擎部分日誌沿用 CUDA0 字樣。用 `sycl-ls` 和實際 GPU 使用量確認裝置。若有大量磁碟換頁，請記錄此狀態再解讀速度。
- **確認輸出長度。** 每版兩輪各三筆長答，短答和暖機不計速。若模型提前停止，分析程式會發出警告，請保留真實長度和停止原因，分開報告等長比較。
- **檢視文字品質。** 除了固定答案的 6 題分數，逐筆閱讀 `*-quality.jsonl`，檢查改期資訊是否完整、月相說明是否正確、去重函式是否保序。程式題只檢視輸出，不會在主機執行生成的程式。

## 驗證範圍

實測數據來自原測試機器。此次 Fast 單版發布流程尚未在全新電腦完成端到端驗證。
