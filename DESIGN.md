# Design Notes — voxbox-core

I built `voxbox-core` around one hard constraint: full-duplex, interruptible voice on a plain desktop CPU (`<= 650 MB` warm RSS, zero CUDA GPU) where memory writes, vector queries, and tool calls cannot stall live audio frames.

Component diagrams live in [docs/architecture.md](docs/architecture.md) and raw `voxbox bench` tables are in [docs/benchmarks.md](docs/benchmarks.md). Below is how the runtime ended up shaped this way, what broke while building it, and what I deliberately left out.

## Runtime Layout

- **Preemptive `FrameBus` (`voxbox/protocol/bus.py`, `voxbox/protocol/frames.py`):** Audio and text frames queue behind control frames, while `InterruptionFrame` jumps ahead at `SYSTEM_PRIORITY = 10`, drops queued TTS audio atomically (`last_flushed_count`), and flips an `AbortSignal` so downstream LLM and TTS streams stop emitting stale speech within a millisecond. Rich UI cards travel on a separate `DashBus` so large payloads never jitter audio pacing.
- **Single-writer SQLite FTS5 + subprocess `sqlite-vec` (`voxbox/memory/writer.py`, `voxbox/memory/vec_worker.py`, `voxbox/memory/wal.py`):** SQLite WAL mode allows concurrent readers alongside one writer, so every write funnels through a single writer thread that commits up to 64 queued operations per `BEGIN IMMEDIATE` batch and runs bounded `TRUNCATE -> PASSIVE` checkpoints (`journal_size_limit = 64 MiB`). Vector KNN runs out-of-process in `vec_worker.py` with a hard `30 s` kill timer and automatic fallback to FTS5-only ranking.
- **Public core vs. private overlay (`VOXBOX_OVERLAY_DIR`, `voxbox/mcp/`):** Personal tools, calendars, and private vocabulary stay outside this repository behind an MCP v2 overlay boundary. Built-in packs (`timers`, `web_search`, `safe_shell`, `notes`, `geo_interface`) go through the same approval and audit middleware.

## Bugs That Shaped the Runtime

### AnyIO cancel-scope bleed on WebSocket disconnect (`voxbox/protocol/ws_session.py`)

When a phone or browser client dropped mid-turn, AnyIO cancelled the session task group right as teardown started. Unshielded `await` calls inside cleanup — flushing durable thread state and closing the socket — were cancelled immediately by the outer scope, silently dropping final transcript writes and showing up as flaky failures in `test_thread_persistence_and_forget`.

I wrapped teardown persistence in `anyio.CancelScope(shield=True)` with a bounded cleanup deadline and drained in-flight WebSocket replies before closing.

### `sqlite-vec` stalls and runaway WAL growth (`voxbox/memory/wal.py`, `voxbox/memory/vec_worker.py`)

Running `sqlite-vec` in-process tied the voice daemon directly to C-extension failure modes: a slow KNN scan, corrupt index, or interrupted prepare could freeze or crash audio handling. While digging into interrupted queries, I hit the NULL-dereference segfault on `sqlite3_interrupt()` reported by `@j-modernc-org` in `asg017/sqlite-vec#395` and submitted a regression-tested fix in [asg017/sqlite-vec#397](https://github.com/asg017/sqlite-vec/pull/397). Separately, long-lived read transactions blocked SQLite's automatic WAL checkpoints, letting `-wal` files grow without bound.

I moved all `sqlite-vec` execution into `vec_worker.py` (isolated OS process, `30 s` hard kill, fallback to FTS5) and added periodic `PASSIVE` plus opportunistic `TRUNCATE` checkpoints capped at `64 MiB` on the single-writer thread.

### Kernel swapping ONNX weights out from under an idle daemon

On a 16 GiB Linux desktop with browsers and editors open, the kernel pages out idle ONNX weights (`Zipformer`, `SmartTurn v3.2`, `Piper`) even when daemon RSS sits well under `650 MB`. On the next wake word, faulting those weights back off disk turns a `320 ms` warm turn into a multi-second pause.

I kept the default stack inside `380–600 MB` using quantized ONNX models (`Silero v4` + `SmartTurn v3.2` + `Zipformer`/`Moonshine Small` + `Piper`) and shipped [`systemd/voxbox.service`](systemd/voxbox.service) with `MemoryLow=768M` and `OOMScoreAdjust=-200` so the kernel keeps resident voice pages in RAM.

## What I Rejected

- **PyTorch / `Pocket-TTS 18M` as the default TTS engine:** `Pocket-TTS` sounds good and lands at a comparable turn p50 (`376.58 ms`), but importing PyTorch into the resident daemon pushed warm RSS to `1029.06 MB` — well over the `<= 650 MB` desktop budget. I kept it opt-in (`--extra pocket`) and left `Piper` ONNX as the default (`377.28 MB` with `Zipformer`).
- **Pure-Python / desktop DSP acoustic echo cancellation:** Ad-hoc AEC on uncalibrated desktop speakers and cheap desk mics added jitter and still leaked echo. Instead of shipping flaky desktop AEC without hardware reference clocks, the daemon uses explicit transcript-overlap echo gating (`voxbox/audio/echo.py`) and leaves hardware AEC to clients that actually have it (Android `AcousticEchoCanceler`) or headphones.
- **In-process `sqlite-vec`:** Keeping vector search in-process saves ~1–2 ms per lookup, which is noise inside a `320 ms` speech turn, while exposing live audio to C-extension stalls and segfaults. Subprocess isolation guarantees memory trouble degrades cleanly to FTS5 instead of killing the voice loop.
