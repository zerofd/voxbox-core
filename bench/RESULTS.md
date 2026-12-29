# voxbox CPU Benchmark Results

- **Timestamp (UTC):** 2026-12-12T18:40:33.373353+00:00
- **Mode:** full (online)
- **System RAM Snapshot:** 2456.9 MiB available / 15903.8 MiB total (19066.8 MiB unrelated host swap in use; 0.0 MB per-process VmSwap)
- **Warm RSS Budget Target:** <= 650 MB

## Individual Speech Components

| Component | Status | Load (ms) | Cold (ms) | Warm p50 (ms) | RTF | Warm RSS (MB) | Peak HWM (MB) | Notes |
|---|---|---:|---:|---:|---:|---:|---:|---|
| silero_vad | ok | 17.6 | 21.03 | 20.4 | 0.0037 | 77.74 | 77.74 |  |
| alkove_focus_cue | ok | 51.77 | 1436.6 | 1394.67 | 0.2001 | 76.2 | 79.86 | enrolled=True, voiced=512 |
| smart_turn_v3_2 | ok | 50.61 | 93.01 | 77.7 | 0.0258 | 130.02 | 130.02 | comp=0.9768, inc=0.027 |
| moonshine_tiny | ok | 281.07 | 182.24 | 166.69 | 0.0299 | 133.22 | 214.54 | streaming short=55.3ms |
| moonshine_small | ok | 401.72 | 392.76 | 401.89 | 0.0733 | 160.67 | 461.25 |  |
| streaming_en_zipformer | ok | 1640.87 | 303.73 | 251.44 | 0.0455 | 187.86 | 187.86 |  |
| parakeet_tdt_v2_int8 | ok | 3426.6 | 309.94 | 301.24 | 0.0538 | 1094.55 | 1094.55 |  |
| piper_en_gb | ok | 416.59 | 151.64 | 101.35 | 0.026 | 250.35 | 250.35 | TTFA=101.29ms |
| kokoro_onnx | ok | 959.97 | 1031.03 | 996.68 | 0.2451 | 622.14 | 622.14 | TTFA=996.68ms |
| pocket_tts_english_18m_2026-10 | ok | 3111.4 | 568.02 | 534.6 | 0.1815 | 551.24 | 601.59 | TTFA=42.83ms |
| pocket_tts_english_18m_2026-10_int8 | ok | 2887.36 | 632.88 | 546.32 | 0.1675 | 573.59 | 603.31 | TTFA=38.7ms |
| pocket_tts_english | ok | 3471.16 | 942.95 | 950.46 | 0.278 | 861.41 | 1022.08 | TTFA=100.57ms |

## Combined Warm Stack Combos (<= 650 MB Budget Check)

| Stack Combo | Status | Warm RSS (MB) | <= 650 MB Budget | Turn p50 (ms) | Notes |
|---|---|---:|:---:|---:|---|
| combo_lean_local_silero_smartturn_zipformer_piper | ok | 377.28 | PASS | 319.59 |  |
| combo_silero_smartturn_moonshine_small_piper | ok | 594.86 | PASS | 387.24 |  |
| combo_alkove_smartturn_moonshine_small_piper | ok | 636.18 | PASS | 778.45 |  |
| combo_silero_smartturn_moonshine_small_pocket_18m | ok | 1029.06 | FAIL | 376.58 |  |
| combo_alkove_smartturn_moonshine_small_pocket_18m | ok | 1032.73 | FAIL | 752.01 |  |

## LLM & Local HTTP Probes

| Endpoint | Status | TTFT / RTT (ms) | Notes |
|---|---|---:|---|
| sync_whisper | ok | 928.5 |  |
| or_pin | skipped | - | unconfigured |
| ollama | skipped | - | not_opted_in |
| cerebras | skipped | - | unconfigured |
| groq | skipped | - | unconfigured |

## Runtime Footprint Summary

- **Lowest-RSS Passing Stack (`<= 650 MB`):** 377.28 MB (`combo_lean_local_silero_smartturn_zipformer_piper`; note `Zipformer` can truncate trailing words on short clips as recorded in `bench/results.json`, while `combo_silero_smartturn_moonshine_small_piper` transcribes the full prompt cleanly at `594.86 MB`)
- **Per-Process Swap:** `0.0 MB` `VmSwap` across all benchmarked worker processes (host had `2,456.9 MiB` available RAM and `19,066.8 MiB` host swap used at capture time)
- **Cold Load Range:** `17.6–3,471.2 ms` per individual engine; `753.7–4,409.5 ms` per combined stack
- **Host Runtime Reference:** Node v24.22.1 empty floor: 43 MiB RSS
