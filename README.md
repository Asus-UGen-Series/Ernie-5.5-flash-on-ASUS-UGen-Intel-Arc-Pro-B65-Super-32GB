# ASUS-UGen-Intel-Arc-Pro-B65-Super-32GB

**English** · [繁體中文](README.zh-TW.md)

**ERNIE 5.5 Flash Preview · Single-GPU decode speed and response quality**

Windows 11　/　Project Maya 1.2.22　/　Intel oneAPI SYCL　/　Maya XS IQ1_S

Each build generated six 160-token responses on the same machine. The optimized build increased pooled decode throughput from **18.69 to 20.56 tok/s**, a **10.0% gain**. All 16 paired responses matched exactly, including warm-up, short answers and repeat runs. Both builds had DSpark and suffix drafting disabled.

![Pooled throughput across six requests rose from 18.69 to 20.56 tok/s.](assets/throughput.svg)

[Recalculate the results](#recalculate-the-results) · [Results by request](#results-by-request) · [How the optimizations work](#how-the-optimizations-work) · [Reproduction guide](REPRODUCE.md) · [Raw data](#raw-data)

## Recalculate the results

Download and extract the repository, then run this command from the directory containing this README. It uses only the Python 3.11+ standard library and works offline without a GPU or model weights.

```shell
python analyze.py
```

The script checks task order, matching requests, sampling settings and draft counts. It reads the recorded JSONL timings and regenerates the [CSV](assets/speed.csv), [throughput chart](assets/throughput.svg) and [per-request chart](assets/requests.svg). Expected output follows.

```text
b65-r2-stock: pooled 18.687, median 20.093 tok/s, short 4/6
b65-r2-fast: pooled 20.560, median 20.939 tok/s, short 4/6
Pooled change +10.02%, identical 16/16, differences []
```

## Results by request

On December 29, 2026, we loaded each build once and ran two rounds in the same server process per build. Each round covered a lighthouse story in Traditional Chinese, an explanation of lunar phases in English and a Python LRU cache. Open circles show Stock and green squares show Fast. The axis starts at 14 tok/s to highlight paired differences.

![All six requests were faster. Round two Python showed the largest gain, from 14.97 to 20.33 tok/s.](assets/requests.svg)

| Metric | Stock | Fast | Change |
|---|---:|---:|---:|
| Pooled decode speed | 18.69 tok/s | **20.56 tok/s** | +10.0% |
| Median across six requests | 20.09 tok/s | **20.94 tok/s** | +4.2% |
| Total decode time | 51.051 s | **46.401 s** | −4.650 s |
| Short answers correct | 4/6 | 4/6 | Unchanged |

**The second Python request had the largest effect.** It improved by 35.9%, from 14.97 to 20.33 tok/s. The headline result includes all six pairs. Excluding that pair, pooled speed rose from 19.66 to 20.61 tok/s, a 4.8% gain. Two rounds cannot establish a long-term average, and we did not isolate the contribution of each change.

### Measuring decode speed

Prompt processing produces the first output token. We therefore subtract one from each response length `n`. The engine reports decode time in milliseconds as `predicted_ms`.

```text
Request tok/s = 1000 × (n − 1) / predicted_ms
Pooled tok/s  = 1000 × Σ(n − 1) / Σ(predicted_ms)
Stock         = 1000 × 954 / 51051.0 = 18.687
Fast          = 1000 × 954 / 46400.8 = 20.560
```

Pooled speed uses total decode time. The median averages the two middle per-request speeds after sorting. Both exclude loading, first-run JIT compilation, prompt processing, warm-up and short answers. Each record also stores end-to-end latency in `wall`.

### Response quality

All 16 pairs matched exactly on December 29, including one warm-up, six short answers, three manually reviewed responses and six length-limited generations. **Matching answers can still be wrong.**

| Check | Findings for both builds |
|---|---|
| Short answers | Correct height ranking, order ID extraction, JSON sorting and average speed. |
| Arithmetic and code reasoning | Both missed the 17-unit coupon and answered 192 instead of 175. Both gave 25 for the Python sum of odd squares. The correct answer was 84. |
| Manual review | The notice retained both dates, times and the location. The lunar explanation distinguished illumination geometry from eclipses. The deduplication function kept the first occurrence of each item and included an assertion. |
| Long responses | With a 160-token cap, we compared speed and text equality only. We did not grade the completeness of truncated stories or LRU implementations. |

Both builds placed 9,247 experts on the GPU. Of 12,257 CPU experts, Stock copied 12,091 into RAM and Fast copied 11,973. The others used memory-mapped files.

## How the optimizations work

The two GGUF shards total about 65.32 GB. To fit a 32 GB card, Maya keeps some experts on the GPU and runs the rest on the CPU. Each mixture-of-experts layer selects 10 of 512 experts per token. Routing, dispatch and repeated data movement incur costs at each layer during single-token decoding.

**Stock** combines Project Maya with ERNIE support and B65 compatibility fixes. **Fast** adds the [decode patch](patches/02-decode.patch). Both use the same weights and expert count. This test used Intel SYCL without a new XMX-specific kernel.

| Path | Change | Conditions that preserve behavior |
|---|---|---|
| FP8 E4M3 unpacking | Rebase the seven magnitude bits together to form the FP32 bit pattern. | Magnitudes below 8 keep the original subnormal calculation. Restore the sign bit last, including negative zero. |
| Router matrix-vector products | Use `gemv_f32_pair` to launch both router products in one GPU kernel for a single token. | Keep the two score arrays separate. Multi-token inputs still use separate products. |
| CPU dispatch | Visit only selected experts and reuse thread-local buffers. | Sort by expert ID to preserve accumulation order. |
| GPU inputs | Share one latent vector across GPU experts to avoid gathering duplicate rows. | Enable only for a single token with one row per GPU expert. Repeated IDs or multiple tokens use the original path. |

For FP8, let `e` be the exponent, `m` the mantissa and `mag = 8e + m`. For nonzero exponents, `(mag + 960) << 20` gives the same bits as `((e + 120) << 23) | (m << 20)`. The constant 960 equals the exponent bias difference of 120 multiplied by 8. Reserved encodings retain the original behavior.

The changes are in `src/ds4/ds4_gguf.cu` and `src/ds4/ds4_model.cu`. The Intel translator in `tools/intel_src_pass.py` rewrites specific source lines, so the patch also updates its line references. See the [reproduction guide](REPRODUCE.md).

## Test environment

| Component | Tested configuration |
|---|---|
| Hardware | ASUS-UGen-Intel-Arc-Pro-B65-Super-32GB · Core i7-11700 · 47.8 GiB system RAM |
| Software | Windows 11 x64 · Visual Studio 2022 Build Tools · oneAPI 2026.2 · CMake 4.4.4 · Ninja · Python 3.11.18 |
| Model | [ERNIE 5.5 Flash Preview，Maya XS IQ1_S](https://huggingface.co/peasantsmith/ERNIE-5.5-Flash-Preview-Maya-GGUF/tree/c05016541c874146dddb9870b022df0dbe6ed54e) |
| Engine | [Project Maya 1.2.22](https://github.com/mw00/project-maya/tree/223fb900e78bd4bca0eb41e987428686c353c1ce) · SYCL / Level Zero · single GPU TP 1 |
| Inference | 8,192-token context · 896 MiB reserved VRAM · 16-token prefill windows · read-only expert profile |
| Requests | Serial · temperature 0 · top_p 1 · seed 123 · reasoning_effort none · both drafting mechanisms off |

Use the [Fast setup guide](REPRODUCE.md) to build and benchmark Fast. Stock appears only in archived results. Both patches are required to build Fast.

Check the Git trees, weight hashes, draft counts and response lengths first. Drivers, available memory, expert cache state and background load can affect speed. Text may vary even with a fixed seed.

## Raw data

Each run has three JSONL files in execution order. The first contains warm-up, six short answers and three long responses. The second contains three manual review tasks. The third repeats the long prompts. Records include prompts, answers, token counts, finish reasons and engine timings.

| Date | Build | First round | Review | Second round |
|---|---|---|---|---|
| 12/29 | stock | [10 records](data/b65-r2-stock.jsonl) | [3 records](data/b65-r2-stock-quality.jsonl) | [3 records](data/b65-r2-stock-repeat.jsonl) |
| 12/29 | fast | [10 records](data/b65-r2-fast.jsonl) | [3 records](data/b65-r2-fast-quality.jsonl) | [3 records](data/b65-r2-fast-repeat.jsonl) |

Sources include [Project Maya](https://github.com/mw00/project-maya), [ERNIE PR #1360](https://github.com/mw00/project-maya/pull/1360) and [ggml from llama.cpp-omni](https://github.com/tc-mb/llama.cpp-omni/tree/76819dd4b11132bc73cb0a5c0855571a6ea3999f). See the [Maya license](licenses/Maya-MIT.txt) and [Apache 2.0 terms](licenses/Apache-2.0.txt). Download weights and build the engine separately.
