# Design Notes — voxbox-core

`voxbox-core` is built around a strict constraint: full-duplex, interruptible voice interaction on an ordinary desktop CPU (`<= 650 MB` warm RSS, zero CUDA GPU) where memory writes, vector lookups, or tool calls can never stall live audio frames.

See [docs/architecture.md](docs/architecture.md) for component diagrams and [docs/benchmarks.md](docs/benchmarks.md) for raw `voxbox bench` tables. This note documents the core design decisions, three real bugs that drove the current runtime, and the tradeoffs we rejected.

## Why This Shape

1. **Preemptive `FrameBus` (`voxbox/protocol/bus.py`, `voxbox/protocol/frames.py`)**
   Normal audio/text chunks queue behind control frames, while `InterruptionFrame` enters at `SYSTEM_PRIORITY = 10`, flushes queued TTS audio frames atomically (`last_flushed_count`), and flips an `AbortSignal` so downstream LLM/TTS generators stop producing stale speech within a millisecond. Rich UI cards travel on a separate `DashBus` so dashboard payloads never block audio pacing.
2. **Single-writer SQLite FTS5 + subprocess `sqlite-vec` (`voxbox/memory/writer.py`, `voxbox/memory/vec_worker.py`, `voxbox/memory/wal.py`)**
   SQLite allows concurrent readers alongside one writer in WAL mode, so all mutations funnel through a single writer thread that batches up to 64 queued ops per `BEGIN IMMEDIATE` transaction and runs bounded `TRUNCATE -> PASSIVE` checkpoints (`journal_size_limit = 64 MiB`). Vector search runs in a separate `sqlite-vec` child process with a hard `30 s` kill deadline and automatic fallback to FTS5-only ranking.
3. **Public core vs. private overlay (`VOXBOX_OVERLAY_DIR`, `voxbox/mcp/`)**
   Personal tools, calendars, and private vocabulary live outside this repository behind an MCP v2 overlay boundary. Built-in packs (`timers`, `web_search`, `safe_shell`, `notes`, `geo_interface`) run through the same approval and audit middleware.

## Three Hardest Bugs

### 1. AnyIO cancel-scope bleed during WebSocket session teardown (`voxbox/protocol/ws_session.py`)

When a mobile or web voice client disconnected abruptly while a turn was mid-flight, AnyIO cancelled the session's task group and simultaneously entered cleanup. Unshielded `await` calls inside teardown (flushing durable thread state and closing the session cleanly) were immediately cancelled by the outer scope, dropping final transcript writes and leaving flaky cleanup failures in `test_thread_persistence_and_forget`.

**Fix:** Wrapped teardown persistence in a shielded cancel scope (`anyio.CancelScope(shield=True)`) with a bounded cleanup deadline and settled in-flight WebSocket replies before close.

### 2. Unbounded WAL growth and vector-query stalls blocking voice turns (`voxbox/memory/wal.py`, `voxbox/memory/vec_worker.py`)

Running `sqlite-vec` in-process meant a corrupted index, slow KNN scan, or interrupted prepare inside the C extension could stall or crash the Python voice daemon (for instance, the NULL-dereference segfault on `sqlite3_interrupt()` reported by `@j-modernc-org` in `asg017/sqlite-vec#395`, for which we opened regression-tested PR [asg017/sqlite-vec#397](https://github.com/asg017/sqlite-vec/pull/397)). Meanwhile, long-lived read transactions prevented automatic WAL checkpointing, letting `-wal` files grow unbounded on disk.

**Fix:** Moved all `sqlite-vec` execution into `vec_worker.py` (separate OS process, 30 s hard kill, graceful fallback to FTS5) and added periodic `PASSIVE` + opportunistic `TRUNCATE` checkpoints capped at `64 MiB` on the single-writer thread.

### 3. Paging ONNX weights to swap destroying CPU latency

On a 16 GiB Linux desktop running browsers and dev tools, idle ONNX models (`Zipformer`, `SmartTurn v3.2`, `Piper`) get swapped out by the kernel even when total RSS is well below 650 MB. On the next wake word, page-faulting weights back off disk stretched a 320 ms warm turn to several seconds.

**Fix:** Kept default stack RSS under `380–600 MB` by choosing quantized ONNX models (`Silero v4` + `SmartTurn v3.2` + `Zipformer`/`Moonshine Small` + `Piper`) and shipping a `systemd/voxbox.service` unit with `MemoryLow=768M` and `OOMScoreAdjust=-200` so the kernel protects active voice pages first.

## Rejected Alternatives & Tradeoffs

- **PyTorch / `Pocket-TTS 18M` as the default TTS engine:**
  `Pocket-TTS` sounds good and has comparable turn p50 (`376.58 ms`), but pulling PyTorch into the resident daemon pushed warm RSS to `1029.06 MB` — failing the `<= 650 MB` CPU desktop budget. It remains an explicit opt-in (`--extra pocket`), while `Piper` ONNX stays the default (`377.28 MB` with Zipformer).
- **DSP acoustic echo cancellation (AEC3) in Python:**
  Pure-Python or ad-hoc desktop mic AEC added jitter and still failed when speakers sat next to cheap desk mics. Rather than pretending desktop AEC works reliably without hardware reference clocks, the daemon uses explicit transcript-overlap echo gating (`voxbox/audio/echo.py`) and relies on client-side hardware `AcousticEchoCanceler` (Android) or headphones for true full-duplex.
- **In-process `sqlite-vec` for zero IPC overhead:**
  Saves ~1–2 ms per retrieval call, but couples C-extension crash and stall modes directly to live audio stability. Subprocess isolation costs negligible latency compared to a 320 ms speech turn and guarantees memory failures degrade to FTS5 instead of taking down the voice loop.
