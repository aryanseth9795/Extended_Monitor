# ScreenCast Pro

**Turn any browser on your local network into a seamless secondary monitor.**

ScreenCast Pro uses Python to stream a specific monitor's output to a web browser on another computer within your LAN. It features a high-performance MJPEG stream, cursor overlay, and automatic fullscreen support. This allows you to use a secondary laptop, tablet, or any device with a modern browser as a true extended monitor.

No third-party client software is needed on the receiving device!

## ✨ Features
- **Zero Client Install**: The receiver just needs a modern web browser.
- **True Extended Desktop**: Real-time screen capture of a Windows secondary monitor.
- **Customizable Performance**: Adjust FPS, quality, and scaling to suit your network speed.
- **Cursor Sync**: Overlays the Windows cursor natively onto the stream.
- **Immersive HTML Viewer**: Auto-stretches the stream to fill the browser, detects resolution mismatches, and features double-click to fullscreen.

## 🚀 Quick Start

### 1. Setup Your Windows Extended Monitor (Primary Laptop)
To stream an extended monitor, you must first have one configured in Windows. You can achieve this using an **HDMI dummy plug** or any recognized physical output.
1. Open **Windows Display Settings**.
2. Select your newly connected second monitor and choose **Extend desktop**.
3. Arrange Monitor 2 logically relative to your primary display.

### 2. Install Dependencies
You need Python installed. We recommend setting up a virtual environment.
```bash
pip install fastapi "uvicorn[standard]" mss Pillow pyautogui
```

### 3. Run the Server
Launch the server to begin broadcasting your secondary monitor.
```bash
python stream_server.py
```
*Note: Ensure your Windows Defender Firewall allows inbound traffic on port 5000.*

### 4. Connect the Client (Secondary Laptop/Tablet)
1. Find your Primary Laptop's local IP address (e.g., `192.168.1.5`).
2. Open a web browser on your secondary device and go to:
   ```
   http://<PRIMARY-LAPTOP-IP>:5000
   ```
3. Double-click the stream to go fullscreen and enjoy your extended display!

## ⚙️ Advanced Usage / CLI Options

You can completely customize the stream properties via command-line arguments:

```bash
python stream_server.py --monitor 2    # Select which monitor to stream
python stream_server.py --port 5005    # Change the HTTP server port
python stream_server.py --fps 30       # Target streaming frames per second
python stream_server.py --quality 75   # JPEG quality (1-95)
python stream_server.py --scale 0.75   # Reduce capture resolution size
python stream_server.py --no-cursor    # Disable the cursor overlay
```

See [SETUP.md](SETUP.md) for more troubleshooting steps and performance tuning.
