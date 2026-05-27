#!/usr/bin/env python3
import argparse
import concurrent.futures
import json
import subprocess
import threading
import time
import urllib.parse
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


DEFAULT_HOST = "0.0.0.0"
DEFAULT_PORT = 7210
ADB = "adb"
SCREENSHOTS = {}
SCREENSHOTS_LOCK = threading.Lock()
SCREENSHOT_WORKERS = concurrent.futures.ThreadPoolExecutor(max_workers=4)
BROADCAST_WORKERS = concurrent.futures.ThreadPoolExecutor(max_workers=32)
PAUSE_SCREENSHOTS_UNTIL = 0


HTML = r"""<!doctype html>
<html>
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Android Farm Batch Control</title>
  <style>
    html, body { height: 100%; }
    body { background: #111827; color: #f9fafb; display: flex; flex-direction: column; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; margin: 0; overflow: hidden; }
    header { align-items: center; background: #030712; border-bottom: 1px solid #374151; display: flex; gap: 14px; padding: 8px 12px; z-index: 2; }
    h1 { font-size: 18px; margin: 0; }
    h3 { margin: 0 0 8px; }
    button, input { border: 0; border-radius: 8px; font-size: 13px; padding: 7px 9px; }
    button { background: #2563eb; color: white; cursor: pointer; margin: 2px; }
    button.secondary { background: #374151; }
    input { background: #1f2937; color: white; border: 1px solid #374151; width: 220px; }
    main { display: flex; flex: 1 1 auto; flex-direction: column; gap: 10px; min-height: 0; padding: 10px; }
    .grid { display: grid; flex: 1 1 auto; gap: 8px; grid-template-columns: repeat(10, minmax(72px, 1fr)); grid-template-rows: repeat(2, minmax(0, 1fr)); min-height: 0; }
    .phone { background: #030712; border: 2px solid #1f2937; border-radius: 12px; overflow: hidden; }
    .phone.selected { border-color: #60a5fa; }
    .phone-title { align-items: center; display: flex; font-size: 10px; justify-content: space-between; padding: 4px 6px; }
    .phone-title button { background: transparent; color: #bfdbfe; font-size: 10px; margin: 0; overflow: hidden; padding: 0; text-align: left; text-decoration: none; text-overflow: ellipsis; white-space: nowrap; }
    .phone-title button:hover { color: #ffffff; text-decoration: underline; }
    .mirror { background: #000; cursor: crosshair; display: block; height: calc(100% - 23px); object-fit: contain; width: 100%; }
    canvas.mirror { touch-action: none; }
    .bottom-panel { background: #030712; border-radius: 12px; display: grid; flex: 0 0 150px; gap: 12px; grid-template-columns: minmax(360px, .9fr) 1.1fr; min-height: 0; padding: 10px; }
    .controls { align-content: start; display: grid; gap: 8px; grid-template-columns: 1fr; }
    .control-row { display: flex; flex-wrap: wrap; gap: 4px; }
    .hint { color: #9ca3af; font-size: 13px; line-height: 1.4; }
    .toggle { align-items: center; display: flex; gap: 10px; }
    .switch { background: #374151; border-radius: 999px; height: 24px; position: relative; width: 48px; }
    .switch::after { background: white; border-radius: 50%; content: ""; height: 18px; left: 3px; position: absolute; top: 3px; transition: left .15s; width: 18px; }
    .switch.on { background: #16a34a; }
    .switch.on::after { left: 27px; }
    #log { background: #111827; border-radius: 8px; font-size: 12px; height: 108px; overflow: auto; padding: 8px; white-space: pre-wrap; }
    .status { color: #93c5fd; font-size: 13px; margin-left: auto; }
    body.phones-hidden .grid { display: none; }
    body.phones-hidden main { justify-content: flex-end; }
    body.phones-hidden .bottom-panel { flex: 0 0 170px; }
    @media (max-width: 1100px) {
      .grid { grid-template-columns: repeat(5, minmax(88px, 1fr)); grid-template-rows: repeat(4, minmax(0, 1fr)); }
      .bottom-panel { flex-basis: 170px; grid-template-columns: 1fr; }
      #log { height: 70px; }
    }
  </style>
</head>
<body>
  <header>
    <h1>Batch Control</h1>
    <div class="toggle">
      <div id="batchSwitch" class="switch on" onclick="toggleBatch()"></div>
      <strong id="modeLabel">Batch Control</strong>
    </div>
    <button id="hidePhonesButton" class="secondary" onclick="togglePhones()">Hide Phones</button>
    <button onclick="refresh()">Refresh Devices</button>
    <span id="status" class="status">Loading...</span>
  </header>

  <main>
    <section id="grid" class="grid"></section>

    <section class="bottom-panel">
      <div class="controls">
        <p class="hint">
          Gesture on any mirrored phone. Batch Control sends to every phone; Single Control sends only to the selected phone.
        </p>
        <div class="control-row">
          <button onclick="keyevent('HOME')">Home</button>
          <button onclick="keyevent('BACK')">Back</button>
          <button onclick="keyevent('APP_SWITCH')">Recents</button>
          <button onclick="keyevent('POWER')">Power</button>
          <button onclick="lockPortrait()">Lock Portrait</button>
          <input id="text" placeholder="Text to type">
          <button onclick="sendText()">Type</button>
        </div>
      </div>
      <div>
        <h3>Logs</h3>
        <div id="log"></div>
      </div>
    </section>
  </main>

  <script>
    let devices = [];
    let selectedSerial = new URLSearchParams(window.location.search).get('active') || null;
    let batchControl = true;
    let phonesVisible = true;
    let activeGesture = null;
    let streams = {};
    const FRAME_THROTTLE_MS = 100;
    const frameThrottle = {};

    function log(message) {
      const box = document.getElementById('log');
      box.textContent = `[${new Date().toLocaleTimeString()}] ${message}\n` + box.textContent;
    }

    function setStatus(message) {
      document.getElementById('status').textContent = message;
    }

    function toggleBatch() {
      batchControl = !batchControl;
      document.getElementById('batchSwitch').classList.toggle('on', batchControl);
      document.getElementById('modeLabel').textContent = batchControl ? 'Batch Control' : 'Single Control';
      log(batchControl ? 'Batch Control enabled' : 'Single Control enabled');
    }

    function select(serial) {
      selectedSerial = serial;
      document.querySelectorAll('.phone').forEach(card => {
        card.classList.toggle('selected', card.dataset.serial === serial);
      });
    }

    function deviceFor(serial) {
      return devices.find(device => device.serial === serial);
    }

    function togglePhones() {
      phonesVisible = !phonesVisible;
      document.body.classList.toggle('phones-hidden', !phonesVisible);
      document.getElementById('hidePhonesButton').textContent = phonesVisible ? 'Hide Phones' : 'Show Phones';

      if (phonesVisible) {
        renderGrid();
        log('Batch phone streams shown');
      }
      else {
        closeStreams();
        log('Batch phone streams hidden');
      }
    }

    function selectPhone(serial) {
      const index = devices.findIndex(device => device.serial === serial);
      if (index > 0) {
        const selected = devices.splice(index, 1)[0];
        devices.unshift(selected);
      }
      select(serial);
      renderGrid();
      window.parent.postMessage({
        type: 'androidfarm:control-device',
        serial
      }, '*');
      log(`Switched big screen to ${serial}`);
    }

    function pointFor(event, surface, device) {
      const rect = surface.getBoundingClientRect();
      const x = Math.max(0, Math.min(rect.width, event.clientX - rect.left));
      const y = Math.max(0, Math.min(rect.height, event.clientY - rect.top));
      return {
        x: Math.round(x / rect.width * (device.screen.width - 1)),
        y: Math.round(y / rect.height * (device.screen.height - 1))
      };
    }

    async function post(path, body) {
      const res = await fetch(path, {
        method: 'POST',
        headers: { 'content-type': 'application/json' },
        body: JSON.stringify(body)
      });
      const data = await res.json();
      const ok = data.ok ? 'ok' : 'failed';
      const targetCount = data.targets ? ` ${data.targets} phones` : '';
      log(`${ok}${targetCount}: ${data.command ? data.command.join(' ') : JSON.stringify(data)}`);
      return data;
    }

    function startGesture(event) {
      const surface = event.currentTarget;
      const serial = surface.dataset.serial;
      const device = deviceFor(serial);
      select(serial);
      surface.setPointerCapture(event.pointerId);
      activeGesture = {
        serial,
        start: pointFor(event, surface, device),
        last: pointFor(event, surface, device),
        startedAt: Date.now()
      };
    }

    function moveGesture(event) {
      if (!activeGesture) return;
      const surface = event.currentTarget;
      const device = deviceFor(activeGesture.serial);
      activeGesture.last = pointFor(event, surface, device);
    }

    async function endGesture() {
      if (!activeGesture) return;
      const gesture = activeGesture;
      activeGesture = null;
      post('/api/gesture', {
        serial: gesture.serial,
        batch: batchControl,
        from: gesture.start,
        to: gesture.last,
        duration: Math.max(50, Date.now() - gesture.startedAt)
      });
    }

    async function keyevent(key) {
      post('/api/keyevent', {
        serial: selectedSerial,
        batch: batchControl,
        key
      });
    }

    async function sendText() {
      const input = document.getElementById('text');
      post('/api/text', {
        serial: selectedSerial,
        batch: batchControl,
        text: input.value
      });
    }

    async function lockPortrait() {
      post('/api/portrait', {
        serial: selectedSerial,
        batch: batchControl
      });
    }

    function closeStreams() {
      Object.keys(streams).forEach(serial => {
        try {
          streams[serial].close();
        }
        catch (e) {}
      });
      streams = {};
    }

    function connectStream(canvas, device) {
      if (!device.display || !device.display.url) {
        return false;
      }

      const ctx = canvas.getContext('2d');
      const ws = new WebSocket(device.display.url);
      ws.binaryType = 'blob';
      streams[device.serial] = ws;

      function desiredSize() {
        const rect = canvas.getBoundingClientRect();
        return {
          width: Math.max(72, Math.min(device.screen.width, Math.round(rect.width))),
          height: Math.max(128, Math.min(device.screen.height, Math.round(rect.height)))
        };
      }

      ws.onopen = function() {
        const size = desiredSize();
        ws.send(`size ${size.width}x${size.height}`);
        ws.send('on');
      };

      ws.onmessage = function(message) {
        if (!(message.data instanceof Blob)) {
          return;
        }

        const now = Date.now();
        const lastDrawn = frameThrottle[device.serial] || 0;
        if (now - lastDrawn < FRAME_THROTTLE_MS) {
          return;
        }
        frameThrottle[device.serial] = now;

        const url = URL.createObjectURL(message.data);
        const img = new Image();
        img.onload = function() {
          const rect = canvas.getBoundingClientRect();
          canvas.width = Math.max(1, Math.round(rect.width));
          canvas.height = Math.max(1, Math.round(rect.height));
          ctx.imageSmoothingEnabled = true;
          ctx.clearRect(0, 0, canvas.width, canvas.height);

          let sourceWidth = img.width;
          let sourceHeight = img.height;
          let drawRotated = false;

          if (device.screen.height > device.screen.width && img.width > img.height) {
            drawRotated = true;
            sourceWidth = img.height;
            sourceHeight = img.width;
          }

          const scale = Math.min(canvas.width / sourceWidth, canvas.height / sourceHeight);
          const drawWidth = sourceWidth * scale;
          const drawHeight = sourceHeight * scale;
          const drawX = (canvas.width - drawWidth) / 2;
          const drawY = (canvas.height - drawHeight) / 2;

          if (drawRotated) {
            ctx.save();
            ctx.translate(drawX + drawWidth, drawY);
            ctx.rotate(Math.PI / 2);
            ctx.drawImage(img, 0, 0, img.width, img.height, 0, 0, drawHeight, drawWidth);
            ctx.restore();
          }
          else {
            ctx.drawImage(img, 0, 0, img.width, img.height, drawX, drawY, drawWidth, drawHeight);
          }

          URL.revokeObjectURL(url);
        };
        img.onerror = function() {
          URL.revokeObjectURL(url);
        };
        img.src = url;
      };

      ws.onclose = function() {
        if (streams[device.serial] === ws) {
          delete streams[device.serial];
        }
      };

      return true;
    }

    function renderGrid() {
      const grid = document.getElementById('grid');
      closeStreams();
      grid.textContent = '';
      if (!phonesVisible) {
        return;
      }
      devices.forEach(device => {
        const card = document.createElement('div');
        card.className = 'phone';
        card.dataset.serial = device.serial;

        const title = document.createElement('div');
        title.className = 'phone-title';
        const name = device.name || device.serial;
        title.innerHTML =
          `<button type="button" title="Move ${device.serial} to the front">${name}</button>` +
          `<small>${device.screen.width}x${device.screen.height}</small>`;
        title.querySelector('button').addEventListener('click', event => {
          event.stopPropagation();
          selectPhone(device.serial);
        });

        const surface = document.createElement('canvas');
        surface.className = 'mirror';
        surface.dataset.serial = device.serial;
        surface.addEventListener('pointerdown', startGesture);
        surface.addEventListener('pointermove', moveGesture);
        surface.addEventListener('pointerup', endGesture);
        surface.addEventListener('pointercancel', endGesture);

        card.appendChild(title);
        card.appendChild(surface);
        grid.appendChild(card);

        if (!connectStream(surface, device)) {
          const img = new Image();
          img.onload = function() {
            const ctx = surface.getContext('2d');
            surface.width = img.width;
            surface.height = img.height;
            ctx.drawImage(img, 0, 0, img.width, img.height);
          };
          img.src = `/api/screenshot?serial=${encodeURIComponent(device.serial)}&t=${Date.now()}`;
        }
      });
      if (devices.length && !selectedSerial) {
        select(devices[0].serial);
      }
      else if (selectedSerial) {
        select(selectedSerial);
      }
    }

    function refreshScreens() {
      // Live minicap streams update canvases directly. Screenshot fallback is only
      // used for devices that do not expose a stream URL.
    }

    async function refresh() {
      const res = await fetch('/api/devices');
      const data = await res.json();
      devices = data.devices;
      setStatus(`${devices.length} devices`);
      renderGrid();
    }

    window.addEventListener('message', event => {
      if (!event.data) {
        return;
      }
      if (event.data.type === 'androidfarm:active-serial' && event.data.serial) {
        select(event.data.serial);
        return;
      }
    });

    refresh().then(function() {
      window.parent.postMessage({ type: 'androidfarm:request-active' }, '*');
    });
  </script>
</body>
</html>
"""


def run(args, check=True, binary=False, input_text=None):
    proc = subprocess.run(
        args,
        text=not binary,
        input=input_text,
        capture_output=True,
    )
    if check and proc.returncode != 0:
        stderr = proc.stderr if isinstance(proc.stderr, str) else proc.stderr.decode("utf-8", "ignore")
        stdout = proc.stdout if isinstance(proc.stdout, str) else proc.stdout.decode("utf-8", "ignore")
        message = stderr.strip() or stdout.strip()
        raise RuntimeError(message)
    return proc.stdout


def list_devices():
    output = run([ADB, "devices"])
    devices = []
    for line in output.splitlines()[1:]:
        parts = line.split()
        if len(parts) >= 2 and parts[1] == "device":
            devices.append(parts[0])
    return devices


def screen_size(serial):
    output = run([ADB, "-s", serial, "shell", "wm", "size"], check=False)
    for line in output.splitlines():
        if "Physical size:" in line:
            width, height = line.split(":", 1)[1].strip().split("x", 1)
            return {"width": int(width), "height": int(height)}
    return {"width": 1080, "height": 2220}


def capture_screenshot(serial):
    return run([ADB, "-s", serial, "exec-out", "screencap", "-p"], binary=True)


def refresh_screenshot_cache():
    devices = list_devices()

    def capture(serial):
        try:
            return serial, capture_screenshot(serial)
        except Exception:
            return serial, None

    futures = [SCREENSHOT_WORKERS.submit(capture, serial) for serial in devices]
    for future in concurrent.futures.as_completed(futures):
        serial, image = future.result()
        if image:
            with SCREENSHOTS_LOCK:
                SCREENSHOTS[serial] = image


def screenshot_cache_loop():
    global PAUSE_SCREENSHOTS_UNTIL
    while True:
        if time.time() < PAUSE_SCREENSHOTS_UNTIL:
            time.sleep(0.25)
            continue
        refresh_screenshot_cache()
        time.sleep(1.5)


def device_payload():
    devices = list_devices()
    stf_devices = stf_device_payload()
    if stf_devices:
        known = {device["serial"] for device in stf_devices}
        missing = [serial for serial in devices if serial not in known]
        return stf_devices + [
            {
                "serial": serial,
                "name": serial,
                "screen": screen_size(serial),
                "display": None,
            }
            for serial in missing
        ]

    return [
        {
            "serial": serial,
            "name": serial,
            "screen": screen_size(serial),
            "display": None,
        }
        for serial in devices
    ]


def stf_device_payload():
    script = r"""
const r = require('rethinkdb')
r.connect({host: 'rethinkdb', port: 28015}, function(err, conn) {
  if (err) {
    console.error(err.message)
    process.exit(1)
  }
  r.db('stf').table('devices')
    .filter({present: true})
    .run(conn, function(err, cursor) {
      if (err) {
        console.error(err.message)
        process.exit(1)
      }
      cursor.toArray(function(err, rows) {
        if (err) {
          console.error(err.message)
          process.exit(1)
        }
        console.log(JSON.stringify(rows.map(function(device) {
          var display = device.display || {}
          return {
            serial: device.serial,
            name: device.enhancedName || device.name || device.model || device.serial,
            screen: {
              width: display.width || 1080,
              height: display.height || 2220
            },
            display: {
              url: display.url || null,
              width: display.width || 1080,
              height: display.height || 2220,
              rotation: display.rotation || 0
            }
          }
        })))
        conn.close()
      })
    })
})
"""
    try:
        output = run(
            ["docker", "exec", "-i", "androidfarm-stf", "node", "-"],
            check=True,
            input_text=script,
        )
        return json.loads(output)
    except Exception:
        return None


def target_devices(serial=None, batch=True):
    devices = list_devices()
    if batch:
        return devices
    if serial:
        return [serial]
    return devices[:1]


def broadcast(command, serial=None, batch=True):
    global PAUSE_SCREENSHOTS_UNTIL
    devices = target_devices(serial, batch)
    if not devices:
        return {"ok": False, "error": "No connected ADB devices", "devices": []}

    PAUSE_SCREENSHOTS_UNTIL = time.time() + 1.25

    def send(target_serial):
        proc = subprocess.run(
            [ADB, "-s", target_serial, "shell", *command],
            text=True,
            capture_output=True,
        )
        return {
            "serial": target_serial,
            "ok": proc.returncode == 0,
            "error": (proc.stderr.strip() or proc.stdout.strip()) if proc.returncode else "",
        }

    for target_serial in devices:
        BROADCAST_WORKERS.submit(send, target_serial)

    return {
        "ok": True,
        "mode": "batch" if batch else "single",
        "command": command,
        "targets": len(devices),
    }


def android_text(text):
    return urllib.parse.quote(text.replace(" ", "%s"), safe="%")


def portrait_lock_shell_argv():
    # Use "&&" through adb shell — not "sh -c" with ";". On device shell, semicolons
    # in -c strings are mishandled and only the last command runs, leaving
    # accelerometer_rotation enabled so phones can still rotate to landscape.
    return [
        "settings",
        "put",
        "system",
        "accelerometer_rotation",
        "0",
        "&&",
        "settings",
        "put",
        "system",
        "user_rotation",
        "0",
        "&&",
        "settings",
        "put",
        "secure",
        "accelerometer_rotation",
        "0",
        "&&",
        "settings",
        "put",
        "secure",
        "user_rotation",
        "0",
        "&&",
        "settings",
        "put",
        "system",
        "lock_screen_allow_rotation",
        "0",
    ]


def apply_portrait_lock(serial=None, batch=True):
    return broadcast(portrait_lock_shell_argv(), serial, batch)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        return

    def send_bytes(self, payload, content_type, status=200):
        self.send_response(status)
        self.send_header("access-control-allow-origin", "*")
        self.send_header("content-type", content_type)
        self.send_header("content-length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def send_json(self, payload, status=200):
        self.send_bytes(json.dumps(payload).encode(), "application/json", status)

    def read_json(self):
        length = int(self.headers.get("content-length", "0"))
        if not length:
            return {}
        return json.loads(self.rfile.read(length))

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path == "/":
            self.send_bytes(HTML.encode(), "text/html; charset=utf-8")
            return

        if parsed.path == "/api/devices":
            self.send_json({"devices": device_payload()})
            return

        if parsed.path == "/api/screenshot":
            params = urllib.parse.parse_qs(parsed.query)
            serial = params.get("serial", [""])[0]
            if not serial:
                self.send_json({"ok": False, "error": "Missing serial"}, status=400)
                return
            with SCREENSHOTS_LOCK:
                image = SCREENSHOTS.get(serial)
            if not image:
                image = capture_screenshot(serial)
            self.send_bytes(image, "image/png")
            return

        self.send_error(404)

    def do_POST(self):
        try:
            payload = self.read_json()
            serial = payload.get("serial")
            batch = bool(payload.get("batch", True))

            if self.path == "/api/gesture":
                start = payload["from"]
                end = payload["to"]
                duration = max(50, min(int(payload.get("duration", 100)), 3000))
                moved = abs(end["x"] - start["x"]) > 20 or abs(end["y"] - start["y"]) > 20
                if moved or duration >= 650:
                    command = [
                        "input",
                        "swipe",
                        str(start["x"]),
                        str(start["y"]),
                        str(end["x"]),
                        str(end["y"]),
                        str(duration),
                    ]
                else:
                    command = ["input", "tap", str(end["x"]), str(end["y"])]
                self.send_json(broadcast(command, serial, batch))
                apply_portrait_lock(serial, batch)
                return

            if self.path == "/api/keyevent":
                self.send_json(broadcast(["input", "keyevent", payload["key"]], serial, batch))
                return

            if self.path == "/api/text":
                self.send_json(
                    broadcast(["input", "text", android_text(payload.get("text", ""))], serial, batch)
                )
                return

            if self.path == "/api/portrait":
                self.send_json(apply_portrait_lock(serial, batch))
                return

            self.send_error(404)
        except Exception as exc:
            self.send_json({"ok": False, "error": str(exc)}, status=500)


def main():
    parser = argparse.ArgumentParser(description="Android farm batch control web panel")
    parser.add_argument("--host", default=DEFAULT_HOST)
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    parser.add_argument("--no-open", action="store_true")
    args = parser.parse_args()

    server = ThreadingHTTPServer((args.host, args.port), Handler)
    local_url = f"http://127.0.0.1:{args.port}"
    print(f"Group Control is running at {local_url}")
    print("Press Ctrl+C to stop.")
    threading.Thread(target=screenshot_cache_loop, daemon=True).start()
    if not args.no_open:
        webbrowser.open(local_url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping Group Control...")


if __name__ == "__main__":
    main()
