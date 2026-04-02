# ScreenCast Pro — True Extended Monitor via Browser

Use your second laptop's browser as a real extended monitor.
Zero software needed on the second laptop.

---

## How it works

```
PRIMARY LAPTOP                          SECOND LAPTOP
──────────────────────────────────────  ─────────────────────
[Windows Display Settings]              [Browser]
  Monitor 1 = Laptop screen              http://192.168.x.x:5000
  Monitor 2 = Extended Display ─────────► shows Monitor 2 live

Mouse slides off right edge → enters Monitor 2 → appears on second laptop screen
```

---

## Step 1 — Configure your Extended Monitor (PRIMARY laptop only)

1. Ensure you have a second monitor recognized by Windows (e.g., using an HDMI dummy plug, or a physical output).
2. Open **Windows Display Settings**
3. Select your second monitor and set it to **Extend desktop** (not duplicate)
4. Arrange it: drag Monitor 2 to the right of Monitor 1 (or wherever you want)

> **Note:** Zero software is needed on the second laptop. Everything runs on the primary laptop.

---

## Step 2 — Install Python packages (PRIMARY laptop only)

```bash
pip install fastapi "uvicorn[standard]" mss Pillow pyautogui
```

---

## Step 3 — Run the server

```bash
python stream_server.py
```

Find your LAN IP first (run `ipconfig` on Windows, look for IPv4 under Wi-Fi):

---

## Step 4 — Open on second laptop

Open browser and go to:
```
http://192.168.1.8:5000      ← replace with your actual IP
```

Double-click the stream to go fullscreen. That's it.

---

## Usage

- Move your mouse to the **right edge** of your primary screen → it enters Monitor 2
- Whatever is on Monitor 2 appears live on the second laptop's browser
- Drag any app window to Monitor 2 from primary — it appears on the second laptop
- Use your primary laptop's mouse and keyboard normally — it just works

---

## CLI Options

```bash
python stream_server.py --monitor 2    # which monitor to stream
python stream_server.py --port 5005    # change port
python stream_server.py --fps 30       # frames per second
python stream_server.py --quality 75   # JPEG quality (higher = sharper, more bandwidth)
python stream_server.py --scale 0.75   # reduce resolution (saves bandwidth on slow Wi-Fi)
python stream_server.py --no-cursor    # hide cursor overlay
```

---

## Performance tuning

| Situation             | Command                                     |
|-----------------------|---------------------------------------------|
| Slow Wi-Fi            | `--fps 15 --quality 50 --scale 0.75`        |
| Fast LAN              | `--fps 30 --quality 80`                     |
| 4K monitor            | `--scale 0.5 --quality 65`                  |
| Very low latency      | `--fps 60 --quality 40`                     |

---

## Firewall (if second laptop can't connect)

Windows Defender Firewall → Advanced Settings → Inbound Rules → New Rule
→ Port → TCP → 5000 (or whatever port you chose) → Allow

---

## Troubleshooting

| Problem | Fix |
|---|---|
| Monitor 2 not showing in Display Settings | Ensure your HDMI dummy plug is connected or secondary display is detected |
| Can't connect from second laptop | Add firewall rule for the port |
| Laggy / choppy | Lower `--fps` and `--quality`, check Wi-Fi strength |
| Black screen on browser | Make sure something is on Monitor 2 (drag a window there) |
| Cursor not visible | Make sure `--no-cursor` flag is not set |
