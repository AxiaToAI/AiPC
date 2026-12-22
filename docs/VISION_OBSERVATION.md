# Foreground observation (1.2)

`vision_caps()` is a metadata-only check: no capture and no window titles.
`observe_foreground(duration_ms=600, target_fps=60, max_frames=2, max_edge=640)`
is a short, user-present observation of **one selected Windows window**. This
is not continuous video input or a claim that a model reasons at 60 FPS.

1. With the visible AiPC selection banner up, focus your own test window and
   press F8. Escape, no selection, or closing a dialog shares nothing.
2. Check the named window and duration in the local dialog and choose
   **Capture once**. Switching windows during capture, a title change or AiPC
   panic discards the burst. A visible banner remains on screen during capture.
3. Review each selected frame in the second dialog. Only **Share reviewed
   frames** releases them to the connected client/model. Model-provider
   retention and token billing are determined by that client/provider. Do
   not capture conversations, secrets, other people's content or material you
   do not intend to send. Local window-title safety rules are not content
   recognition; operator review matters.
4. MCP consumers receive native JPEG image blocks, not tokenized base64 text.
   Prefer semantic tools for navigation or providers without image input.

Limits are enforced before opening a dialog: 100–2,000 ms, target 1–120 Hz,
1–3 selected frames, 128–768 pixels on the longest edge, source window up to
4,096 × 2,160 pixels in area. Frame selection labels are relative to the
capture start; there is no hidden recording, screen enumeration, microphone,
automatic publish or background stream. Dashboard or client overlays should
present *capture* and *model* rates separately. Capture sampling can repeat
unchanged display frames; it is not a measurement of unique display refreshes.

**Requirements:** interactive Windows, Tk, Pillow with
[HWND capture](https://pillow.readthedocs.io/en/stable/reference/ImageGrab.html#PIL.ImageGrab.grab)
(11.2.1 or later). Older Pillow/Python distributions may still run other AiPC
tools but this one returns a structured reason; it never falls back to copying
the entire display. Windows security, capture-protected apps, an unusable or
hung app, a locked desktop, high DPI and graphics-surface support can all
affect the outcome; don't substitute another capture method if it is blocked.

**Outputs:** metadata contains requested FPS, measured local samples /
elapsed capture time, frame counts (sampled, changed and selected), per-image
dimensions, JPEG bytes and capture-relative timestamps. No exact token estimate:
image tokenization depends on model and provider. Tool errors expose reason
codes, not application titles or raw exceptions. `model_fps` is null.

**Measured vs not measured:** in a local Linux *synthetic* test with 1920×1080
Pillow-generated RGB images, two-second bursts targeting 60 Hz sampled 117
static images (one output) and 118 images with a moving patch (two outputs).
This checks sampling and deduplication, not real Windows capture or model
throughput. To validate a machine: use a benign moving drawing in the
foreground, capture 2 seconds at 60 and 120, compare measured local FPS and
timestamps, then verify foreground loss, cancel, and panic with no output
released. No per-machine FPS guarantee.

`tests/test_vision_v12.py` exercises slow backends, cumulative/local changes,
deadlines, frame budgets, denied consent/review, protected scope and panic
without reading the host screen.

### Reproducing the processing benchmark

Run `python -m tools.bench_vision --repeats 8 --paced` from the checkout.
The input is generated in RAM. The first four cases use a virtual **scheduler
clock** so full input-buffer copies, keyframe selection, final antialiased
downsizing and JPEG packing can be timed without counting intentional sleeps.
The timings themselves use real clocks. The extra paced case includes waits.
Neither benchmark captures the Windows desktop, calls a model or opens a dialog.

In a Linux A/B run (Python 3.12.16; Pillow 13; same inputs; eight alternating
runs; median elapsed milliseconds per 120 samples):

| Synthetic 1080p case | Previous | Optimized | Selected before/after |
|---|---:|---:|---|
| Still UI, up to 2 outputs | 122 | 90 | 1 / 1 |
| Moving panel, up to 1 output | 165 | 111 | 1 / 1 |
| Moving panel, up to 2 outputs | 173 | 131 | 2 / 2 |
| Moving panel, up to 3 outputs | 360 | 186 | 3 / 3 |

The selected timestamps matched. In the last case the three JPEGs totaled
75,325 bytes before and 73,559 after; dimensions and JPEG settings remained the
same. The change detector now skips work on identical sample grids and derives
the existing thresholds from one histogram. Short-lived middle candidates do
not repeatedly pay for an expensive rescale. The faster two-stage antialiased
shrink is not pixel-identical (about 40 dB PSNR on this fixture); always use
the local preview to review the actual result. Timing and compression depend
on the source and hardware.
