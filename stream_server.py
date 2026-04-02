"""
ScreenCast Pro  ·  Extended Monitor Display
════════════════════════════════════════════
Streams a selected monitor to any browser on the LAN.
Cursor position is overlaid on the frame so it appears on the second screen.

Install (primary laptop only):
    pip install fastapi "uvicorn[standard]" mss Pillow pyautogui

Run:
    python stream_server.py            # auto-picks Monitor 2
    python stream_server.py --monitor 2
    python stream_server.py --port 5005

Open on second laptop browser:
    http://<PRIMARY-LAPTOP-IP>:<port>
"""

import io, time, threading, argparse, math, ctypes, signal, os, sys
from contextlib import asynccontextmanager

# Make process DPI-aware so mss captures at true resolution (not scaled)
try:
    ctypes.windll.shcore.SetProcessDpiAwareness(2)  # PROCESS_PER_MONITOR_DPI_AWARE
except Exception:
    pass

import mss
from PIL import Image, ImageDraw
import pyautogui
from fastapi import FastAPI
from fastapi.responses import StreamingResponse, HTMLResponse
import uvicorn

# ─────────────────────────────────────────────────────────────────────────────
#  Config
# ─────────────────────────────────────────────────────────────────────────────
cfg = {
    "monitor":  2,      # which monitor to stream (1=primary, 2=secondary…)
    "fps":      60,
    "quality":  65,     # JPEG quality 1–95
    "scale":    1.0,    # 0.75 = 75% resolution (saves bandwidth)
    "cursor":   True,   # overlay cursor on stream
}

latest_frame: bytes | None = None
frame_lock   = threading.Lock()
monitor_info: dict | None  = None   # populated at capture start
shutdown_event = threading.Event()   # signals threads to stop


# ─────────────────────────────────────────────────────────────────────────────
#  Force-quit on Ctrl+C — registered at module level so it works whether
#  launched via `python stream_server.py` OR `uvicorn stream_server:app …`
# ─────────────────────────────────────────────────────────────────────────────
def _force_quit(sig, frame):
    print("\n[INFO] Shutting down…")
    shutdown_event.set()
    threading.Timer(1.0, lambda: os._exit(0)).start()

signal.signal(signal.SIGINT, _force_quit)
try:
    signal.signal(signal.SIGBREAK, _force_quit)  # Windows Ctrl+Break
except AttributeError:
    pass


# ─────────────────────────────────────────────────────────────────────────────
#  Cursor drawing
# ─────────────────────────────────────────────────────────────────────────────
def draw_cursor(img: Image.Image, cx: int, cy: int) -> Image.Image:
    """Draw a Windows-style arrow cursor at (cx, cy) on the image."""
    img = img.copy()
    d   = ImageDraw.Draw(img)

    size = max(10, int(img.width * 0.012))   # scale cursor with resolution

    # Arrow shape — 7 points
    pts = [
        (cx,            cy),
        (cx,            cy + size),
        (cx + size*3//8, cy + size*6//8),
        (cx + size*5//8, cy + size),
        (cx + size*7//8, cy + size*7//8),
        (cx + size*5//8, cy + size*5//8),
        (cx + size,      cy + size*3//8),
    ]

    # White fill + black outline
    d.polygon(pts, fill=(255, 255, 255), outline=(0, 0, 0))
    return img


# ─────────────────────────────────────────────────────────────────────────────
#  Capture thread
# ─────────────────────────────────────────────────────────────────────────────
def capture_loop():
    global latest_frame, monitor_info

    with mss.mss() as sct:
        monitors = sct.monitors
        mon_id   = cfg["monitor"]

        if mon_id >= len(monitors):
            print(f"[WARN] Monitor {mon_id} not found — available: 1..{len(monitors)-1}. Falling back to 1.")
            mon_id = 1

        region = dict(monitors[mon_id])
        monitor_info = region
        print(f"[INFO] Streaming Monitor {mon_id}: {region['width']}×{region['height']} at {region['left']},{region['top']}")

        interval = 1.0 / cfg["fps"]

        while not shutdown_event.is_set():
            t0 = time.time()
            try:
                # ── Grab frame ──────────────────────────────────────────────
                raw = sct.grab(region)
                img = Image.frombytes("RGB", raw.size, raw.rgb)

                # ── Scale ───────────────────────────────────────────────────
                sc = cfg["scale"]
                if sc != 1.0:
                    img = img.resize(
                        (int(img.width * sc), int(img.height * sc)),
                        Image.LANCZOS,
                    )

                # ── Cursor overlay ──────────────────────────────────────────
                if cfg["cursor"]:
                    mx, my = pyautogui.position()
                    rl, rt = region["left"], region["top"]
                    rw, rh = region["width"], region["height"]

                    # Is cursor inside this monitor's region?
                    if rl <= mx < rl + rw and rt <= my < rt + rh:
                        # Map to image coords (accounting for scale)
                        cx = int((mx - rl) / rw * img.width)
                        cy = int((my - rt) / rh * img.height)
                        img = draw_cursor(img, cx, cy)

                # ── Encode ──────────────────────────────────────────────────
                buf = io.BytesIO()
                img.save(buf, "JPEG", quality=cfg["quality"])
                buf.seek(0)

                with frame_lock:
                    latest_frame = buf.read()

            except Exception as e:
                print(f"[CAPTURE] {e}")
                time.sleep(0.1)

            elapsed = time.time() - t0
            wait    = interval - elapsed
            if wait > 0:
                time.sleep(wait)


# ─────────────────────────────────────────────────────────────────────────────
#  MJPEG generator
# ─────────────────────────────────────────────────────────────────────────────
def mjpeg_stream():
    while not shutdown_event.is_set():
        with frame_lock:
            frame = latest_frame
        if frame is None:
            if shutdown_event.wait(0.01):
                return
            continue
        yield (
            b"--frame\r\n"
            b"Content-Type: image/jpeg\r\n\r\n"
            + frame
            + b"\r\n"
        )


# ─────────────────────────────────────────────────────────────────────────────
#  Frontend  (fullscreen viewer — fills entire screen)
# ─────────────────────────────────────────────────────────────────────────────
HTML = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width,initial-scale=1,user-scalable=no">
<title>Display {mon}</title>
<style>
  @import url('https://fonts.googleapis.com/css2?family=Geist+Mono:wght@400;500&display=swap');

  :root {{
    --accent: #3b82f6;
    --green:  #22c55e;
    --red:    #ef4444;
    --amber:  #f59e0b;
    --mono:   'Geist Mono', monospace;
  }}

  *, *::before, *::after {{ box-sizing: border-box; margin: 0; padding: 0; }}

  html, body {{
    width: 100%; height: 100%;
    background: #000;
    overflow: hidden;
    font-family: var(--mono);
  }}

  /* ── Stream fills the ENTIRE viewport — stretched to fit ── */
  #stream {{
    position: fixed;
    top: 0; left: 0;
    width: 100vw;
    height: 100vh;
    object-fit: contain;
    background: #000;
  }}

  /* ── Minimal HUD — top-right corner, fades out ── */
  #hud {{
    position: fixed;
    top: 12px;
    right: 14px;
    display: flex;
    align-items: center;
    gap: 8px;
    background: rgba(0,0,0,.75);
    border: 1px solid rgba(255,255,255,.1);
    border-radius: 6px;
    padding: 5px 10px;
    font-size: 10px;
    letter-spacing: .08em;
    color: rgba(255,255,255,.5);
    backdrop-filter: blur(6px);
    transition: opacity .4s;
    pointer-events: none;
    z-index: 99;
  }}
  #hud.hidden {{ opacity: 0; }}

  .hud-dot {{
    width: 6px; height: 6px;
    border-radius: 50%;
    background: var(--green);
    box-shadow: 0 0 6px var(--green);
    animation: pulse 2s ease-in-out infinite;
  }}
  .hud-dot.err {{ background: var(--red); box-shadow: 0 0 6px var(--red); animation: none; }}
  @keyframes pulse {{ 0%,100%{{opacity:1}} 50%{{opacity:.25}} }}

  #fps-val {{ color: rgba(255,255,255,.85); }}

  /* ── Resolution mismatch banner ── */
  #res-banner {{
    position: fixed;
    top: 50px;
    left: 50%;
    transform: translateX(-50%);
    background: rgba(245, 158, 11, .92);
    color: #000;
    border-radius: 8px;
    padding: 10px 20px;
    font-size: 12px;
    letter-spacing: .05em;
    font-weight: 500;
    text-align: center;
    z-index: 100;
    backdrop-filter: blur(6px);
    transition: opacity .5s;
    pointer-events: none;
    max-width: 90vw;
    line-height: 1.6;
  }}
  #res-banner.hidden {{ opacity: 0; pointer-events: none; }}

  /* ── Fullscreen prompt overlay ── */
  #fs-prompt {{
    position: fixed;
    inset: 0;
    background: rgba(0,0,0,.88);
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    z-index: 200;
    cursor: pointer;
    transition: opacity .3s;
  }}
  #fs-prompt.hidden {{ opacity: 0; pointer-events: none; }}
  #fs-prompt h2 {{
    color: #fff;
    font-size: 22px;
    font-weight: 500;
    letter-spacing: .1em;
    margin-bottom: 8px;
  }}
  #fs-prompt p {{
    color: rgba(255,255,255,.5);
    font-size: 12px;
    letter-spacing: .08em;
  }}

  /* ── Double-click hint ── */
  #hint {{
    position: fixed;
    bottom: 18px;
    left: 50%;
    transform: translateX(-50%);
    background: rgba(0,0,0,.7);
    border: 1px solid rgba(255,255,255,.08);
    border-radius: 6px;
    padding: 6px 14px;
    font-size: 10px;
    letter-spacing: .1em;
    color: rgba(255,255,255,.4);
    backdrop-filter: blur(4px);
    transition: opacity .5s;
    pointer-events: none;
    z-index: 99;
  }}
  #hint.hidden {{ opacity: 0; }}
</style>
</head>
<body>

<img id="stream" src="/stream" alt="">

<div id="hud">
  <div class="hud-dot" id="dot"></div>
  <span>MONITOR {mon}</span>
  <span>&middot;</span>
  <span id="fps-val">&mdash;</span>
  <span>FPS</span>
  <span>&middot;</span>
  <span>SRC {w}&times;{h}</span>
  <span>&middot;</span>
  <span id="viewer-res"></span>
</div>

<div id="res-banner" class="hidden"></div>

<div id="fs-prompt">
  <h2>&#9654; CLICK TO GO FULLSCREEN</h2>
  <p>STREAM WILL FILL YOUR ENTIRE SCREEN</p>
</div>

<div id="hint" class="hidden">DOUBLE-CLICK TO TOGGLE FULLSCREEN</div>

<script>
  const img       = document.getElementById("stream");
  const dot       = document.getElementById("dot");
  const hud       = document.getElementById("hud");
  const hint      = document.getElementById("hint");
  const fsPrompt  = document.getElementById("fs-prompt");
  const resBanner = document.getElementById("res-banner");

  // ── Viewer resolution detection ───────────────────────────────────────
  const vw = screen.width;
  const vh = screen.height;
  document.getElementById("viewer-res").textContent = "VIEWER " + vw + "×" + vh;

  // Check for resolution mismatch
  const srcW = {w};
  const srcH = {h};
  if (srcW !== vw || srcH !== vh) {{
    resBanner.classList.remove("hidden");
    resBanner.innerHTML =
      "⚠ RESOLUTION MISMATCH — Source: " + srcW + "×" + srcH +
      " · Viewer: " + vw + "×" + vh +
      "<br>Set your virtual monitor to <b>" + vw + "×" + vh + "</b> in Display Settings for pixel-perfect quality";
    // Auto-hide after 12 seconds
    setTimeout(function() {{ resBanner.classList.add("hidden"); }}, 12000);
  }}

  // ── Fullscreen on first click ──────────────────────────────────────────
  fsPrompt.addEventListener("click", function() {{
    document.documentElement.requestFullscreen().catch(function() {{}});
    fsPrompt.classList.add("hidden");
    hint.classList.remove("hidden");
    setTimeout(function() {{ hint.classList.add("hidden"); }}, 4000);
  }});

  // ── FPS counter ────────────────────────────────────────────────────────
  var frames = 0, last = performance.now();
  img.addEventListener("load", function() {{
    frames++;
    var now = performance.now();
    if (now - last >= 1000) {{
      document.getElementById("fps-val").textContent = frames;
      frames = 0; last = now;
      dot.className = "hud-dot";
    }}
  }});

  img.addEventListener("error", function() {{
    dot.className = "hud-dot err";
    setTimeout(function() {{ img.src = "/stream?" + Date.now(); }}, 2000);
  }});

  // ── HUD auto-hide after 5 s ─────────────────────────────────────────────
  setTimeout(function() {{ hud.classList.add("hidden"); }}, 5000);

  // Reveal HUD on mouse move
  var hideTimer;
  document.addEventListener("mousemove", function() {{
    hud.classList.remove("hidden");
    clearTimeout(hideTimer);
    hideTimer = setTimeout(function() {{ hud.classList.add("hidden"); }}, 3000);
  }});

  // ── Fullscreen on double-click ──────────────────────────────────────────
  document.addEventListener("dblclick", function() {{
    if (!document.fullscreenElement)
      document.documentElement.requestFullscreen().catch(function() {{}});
    else
      document.exitFullscreen();
  }});

  // Prevent context menu
  document.addEventListener("contextmenu", function(e) {{ e.preventDefault(); }});
</script>
</body>
</html>
"""


# ─────────────────────────────────────────────────────────────────────────────
#  FastAPI
# ─────────────────────────────────────────────────────────────────────────────
@asynccontextmanager
async def lifespan(_app: FastAPI):
    t = threading.Thread(target=capture_loop, daemon=True)
    t.start()
    # Wait until first frame is ready
    for _ in range(50):
        if latest_frame:
            break
        time.sleep(0.1)
    yield
    # Shutdown — signal all threads to stop
    shutdown_event.set()

app = FastAPI(lifespan=lifespan)

@app.get("/", response_class=HTMLResponse)
async def index():
    mi = monitor_info or {}
    return HTML.format(
        mon=cfg["monitor"],
        w=mi.get("width",  "?"),
        h=mi.get("height", "?"),
    )

@app.get("/stream")
def stream():
    return StreamingResponse(
        mjpeg_stream(),
        media_type="multipart/x-mixed-replace; boundary=frame",
    )

@app.get("/api/monitors")
def get_monitors():
    with mss.mss() as sct:
        return {
            "monitors": [
                {"id": i, "width": m["width"], "height": m["height"],
                 "left": m["left"], "top": m["top"]}
                for i, m in enumerate(sct.monitors) if i > 0
            ]
        }


# ─────────────────────────────────────────────────────────────────────────────
#  Entry point
# ─────────────────────────────────────────────────────────────────────────────
def _force_quit(sig, frame):
    """Force-kill the process on second Ctrl+C or after 1 s."""
    print("\n[INFO] Shutting down…")
    shutdown_event.set()
    # Give 1 second for graceful cleanup, then force exit
    threading.Timer(1.0, lambda: os._exit(0)).start()


if __name__ == "__main__":
    p = argparse.ArgumentParser(description="ScreenCast Pro — Extended Monitor Display")
    p.add_argument("--monitor", type=int,   default=2,    help="Monitor to stream (default: 2)")
    p.add_argument("--port",    type=int,   default=5000, help="HTTP port (default: 5000)")
    p.add_argument("--fps",     type=int,   default=30,   help="Target FPS (default: 30)")
    p.add_argument("--quality", type=int,   default=65,   help="JPEG quality 1-95 (default: 65)")
    p.add_argument("--scale",   type=float, default=1.0,  help="Scale factor (default: 1.0)")
    p.add_argument("--no-cursor", action="store_true",    help="Disable cursor overlay")
    a = p.parse_args()

    cfg.update({
        "monitor": a.monitor,
        "fps":     a.fps,
        "quality": a.quality,
        "scale":   a.scale,
        "cursor":  not a.no_cursor,
    })

    print("─" * 50)
    print("  ScreenCast Pro  ·  Extended Monitor Display")
    print(f"  Streaming Monitor {a.monitor}  ·  {a.fps} FPS  ·  Q{a.quality}")
    print(f"  Open on second laptop → http://<YOUR-IP>:{a.port}")
    print("─" * 50)

    uvicorn.run(app, host="0.0.0.0", port=a.port, log_level="warning",
                timeout_graceful_shutdown=1)
