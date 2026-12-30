# Reproduce the ERNIE B65 decode benchmark on Windows 11

**English** · [繁體中文](REPRODUCE.zh-TW.md)

[Benchmark report](README.md) · [Build helper](reproduce.py) · [Prompts and requests](compare.py) · [Scoring and charts](analyze.py)

Run `python analyze.py` to verify the archived comparison offline. Follow these steps to build Fast only in a fresh directory. No DSpark weights are required.

## 1. Prepare the tools

Install Git, Python 3.11 x64, Visual Studio 2022 Build Tools with Desktop development with C++ and the Windows SDK, Intel oneAPI DPC++/C++, CMake, Ninja and an Intel graphics driver with Level Zero support. See the [report](README.md) for tested versions. Use a short path such as `C:\b65` containing `reproduce.py`. Allow 65.32 GB for the two shards plus space for sources, indexes, one build and the SYCL cache.

Run these commands in **Windows Command Prompt (cmd.exe)** from the project root. For custom installations, set `VS2022INSTALLDIR` to the Visual Studio root and `B65_ONEAPI` to the oneAPI directory containing `setvars.bat` before starting.

```bat
cd /d C:\b65
py -3.11 -m venv .venv
call intel-env.cmd
.venv\Scripts\python.exe -m pip install -r requirements.txt
```

[intel-env.cmd](intel-env.cmd) selects `level_zero:0` by default. Confirm that `sycl-ls` shows the B65. If needed, run `set "ONEAPI_DEVICE_SELECTOR="` and then `sycl-ls` to list all devices. Select the actual index with a command such as `set "ONEAPI_DEVICE_SELECTOR=level_zero:1"`. The engine's `--gpus 0` selects the first visible device after filtering. Repeat the environment setup in each new server terminal.

[requirements.txt](requirements.txt) lists the installed package versions. Record the driver and tool versions on your machine for comparison.

```bat
.venv\Scripts\python.exe --version
icx --version
cmake --version
ninja --version
powershell -NoProfile -Command "Get-CimInstance Win32_VideoController | Select-Object Name,DriverVersion"
```

## 2. Fetch pinned sources and compile

```bat
.venv\Scripts\python.exe reproduce.py sources
.venv\Scripts\python.exe reproduce.py build
```

Fetch the pinned sources from GitHub into `.work`, apply both patches to one Maya tree and compile Fast with Ninja, icx, Release and `MAYA_ENABLE_SYCL=ON`.

| Component | Git commit or patch |
|---|---|
| Project Maya 1.2.22 | [223fb900e78bd4bca0eb41e987428686c353c1ce](https://github.com/mw00/project-maya/tree/223fb900e78bd4bca0eb41e987428686c353c1ce) |
| ggml source | [76819dd4b11132bc73cb0a5c0855571a6ea3999f](https://github.com/tc-mb/llama.cpp-omni/tree/76819dd4b11132bc73cb0a5c0855571a6ea3999f) |
| Step 1 | [ERNIE and B65 support](patches/01-ernie55-b65.patch) |
| Step 2 | [Decode optimizations](patches/02-decode.patch) |

The helper runs `git apply --check --index` before applying patches, then uses `git write-tree` to verify the following tree IDs. These identify the patched directory contents and differ from the base commit ID. The patches already incorporate the relevant PR changes. Preserve their line endings.

```text
step1 959db9bd951ac5499bde63244212c461b37a9625
fast  666f885e9a2b70b109cb2e9c010439aa635fc831
```

Expected binary `.work/build-fast/maya-ds4.exe`

## 3. Download and index the Maya XS weights

Download both shards from the [pinned Maya GGUF revision](https://huggingface.co/peasantsmith/ERNIE-5.5-Flash-Preview-Maya-GGUF/tree/c05016541c874146dddb9870b022df0dbe6ed54e). Match the filenames and SHA-256 hashes below. If you already have the weights, point `--model` to their directory.

| Shard | SHA-256 |
|---|---|
| [00001](https://huggingface.co/peasantsmith/ERNIE-5.5-Flash-Preview-Maya-GGUF/resolve/c05016541c874146dddb9870b022df0dbe6ed54e/ERNIE-5.5-Flash-Preview-Maya-XS-IQ1_S-00001-of-00002.gguf) | `98ef1f52630c848a2b23977a2e655ffdc54675d690e40d5d48290dc8daf403e4` |
| [00002](https://huggingface.co/peasantsmith/ERNIE-5.5-Flash-Preview-Maya-GGUF/resolve/c05016541c874146dddb9870b022df0dbe6ed54e/ERNIE-5.5-Flash-Preview-Maya-XS-IQ1_S-00002-of-00002.gguf) | `1af9e9b4a2669dffa572bd4cf526d71953e92555dd2237e9bf931d0be896f892` |

Use the following default layout. Keep other quantizations and draft weights out of this directory.

```text
models/
└── Maya-XS/
      ├── ERNIE-5.5-Flash-Preview-Maya-XS-IQ1_S-00001-of-00002.gguf
    └── ERNIE-5.5-Flash-Preview-Maya-XS-IQ1_S-00002-of-00002.gguf
```

```bat
.venv\Scripts\python.exe reproduce.py pack
```

The helper hashes each complete shard, then calls Maya's `tools/ds4/pack_ernie55.py` to write indexes, auxiliary weights and the tokenizer under `maya-ds4`. The engine reads the original GGUF files directly. The helper stops if `maya-ds4` already exists. Skip packing if you have a compatible index with valid paths. For an external directory, append an argument such as `--model "D:\models\Maya-XS"` to pack and every serve command.

## 4. Benchmark Fast

Free GPU memory and port 8098. Verify the selected device. The server checks the [read-only expert profile](data/expert-profile.bin) and loads Fast in terminal A.

~~~bat
.venv\Scripts\python.exe reproduce.py serve fast
~~~

**Terminal B** opens in the same project root. Wait for `ready` in terminal A, confirm that the API lists `ernie-5.5-flash-preview`, then run the fixed prompt sequence.

This compares your Fast run with archived Stock data. Hardware and load differences can affect the change.

~~~bat
cd /d C:\b65
curl.exe -fsS http://127.0.0.1:8098/v1/models
.venv\Scripts\python.exe reproduce.py bench fast01
.venv\Scripts\python.exe analyze.py --input experiments --reference-dir data --fast fast01 --out experiments\result01
~~~

First-run JIT took about 13 minutes here. Wait for the last Python answer, then press Ctrl+C in A. Use a new label each run.

## 5. Interpret results and troubleshoot

- **Check the settings.** Inspect `.work\fast.json` for arguments, paths and environment variables. Confirm `--dspark none`, `--suffix-draft 0`, `--cpu-threads 7`, `--tp 1` and `--profile-readonly`. Each response should have zero for both `draft_n` and `draft_n_accepted`.
- **Record actual placement.** Search `.work\fast.log` for `in VRAM` and `copied into RAM`. Some messages retain the CUDA0 label. Check `sycl-ls` and GPU activity to confirm the device. Record heavy paging when interpreting performance.
- **Check response lengths.** Each build runs three long prompts twice. Short answers and warm-up are excluded from timing. If the model stops early, the analyzer warns you. Keep the actual length and finish reason and report matched-length comparisons separately.
- **Review quality.** Alongside the six short answers, inspect `*-quality.jsonl` for complete rescheduling details, accurate lunar phases and order-preserving deduplication. Review generated code as text. The benchmark does not execute it.

## Validation scope

The published measurements came from the original hardware. The Fast-only packaging update has not been tested end to end on a fresh machine.
