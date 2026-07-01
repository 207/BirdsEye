# BirdsEye (Phase 1)

Local-first stack: **BirdNET-Go** (species from **sound** via RTSP audio), **go2rtc** (live view + JPEG snapshots), **Mosquitto** (MQTT), and a small **BirdsEye** web dashboard (timeline + audio/frame correlation).

## Prerequisites

- [Docker](https://docs.docker.com/get-docker/) and Docker Compose v2
- Backyard camera RTSP URL (with **audio** enabled on the stream BirdNET uses)

## Validate your RTSP feed (before `compose up`)

Replace placeholders and run on the host (FFmpeg installed):

```bash
# Video + audio: confirm tracks exist (look for Audio: aac / pcm ...)
ffmpeg -rtsp_transport tcp -i "rtsp://USER:PASS@CAMERA_IP:554/PATH" -t 5 -f null -

# Playback test (optional)
ffplay -rtsp_transport tcp "rtsp://USER:PASS@CAMERA_IP:554/PATH"
```

If there is no audio track, enable microphone/audio on the camera firmware or substream and retest.

## Quick start

1. Copy environment template:
  ```bash
   copy .env.example .env
  ```
   On Linux/macOS: `cp .env.example .env`
2. Edit **`.env`**: set `GO2RTC_PUBLIC_URL` (usually `http://127.0.0.1:1984`).

3. Copy **`config/config.example.yaml`** → **`config/config.yaml`** and **`go2rtc/go2rtc.example.yaml`** → **`go2rtc/go2rtc.yaml`** on a fresh machine; edit RTSP URLs and passwords. Those files are **gitignored**.

4. Put the **same** RTSP URL in both **`config/config.yaml`** (`realtime.rtsp.streams`) and **`go2rtc/go2rtc.yaml`** (`streams.backyard`).

5. Start services:
  ```bash
   docker compose up -d
  ```
6. Open:
  - **BirdNET-Go** (tuning, spectrograms): [http://localhost:8080](http://localhost:8080) (or `BIRDNET_WEB_PORT`)
  - **go2rtc** (streams, links): [http://localhost:1984](http://localhost:1984)
  - **BirdsEye** dashboard: [http://localhost:3000](http://localhost:3000)

## Configuration notes

- **BirdNET-Go** reads `config/config.yaml` (mounted at `/config`). MQTT is pre-wired to the `mosquitto` service (`tcp://mosquitto:1883`, topic prefix `birdnet`). Finish setup in the BirdNET-Go UI if needed (locale, coordinates, thresholds).
- **Linux + sound card**: to capture from ALSA instead of RTSP, add the `devices: /dev/snd` mapping back to `birdnet-go` in `docker-compose.yml` (see commented block) and configure audio sources in BirdNET-Go.
- **Windows / macOS**: the default compose **does not** map `/dev/snd`; use **RTSP** as the audio source.
- **Snapshots**: BirdsEye pulls `GET /api/frame.jpeg?src=<stream>` from go2rtc on an interval. For H.264 cameras this returns a JPEG frame when go2rtc can decode one; if snapshots are empty, open go2rtc’s UI and verify the **Frame** link for your stream name.

### BirdNET-Go: “no audio” in the dashboard

- **Live listen / spectrogram** requires `security.publicaccess.liveaudio: true` in `config/config.yaml` (enabled in the example). Restart BirdNET-Go after changing config: `docker compose restart birdnet-go`.
- **Detections** need actual bird sounds near the mic; check logs for `pipeline stats` — if `max_confidence` is below `threshold` (default 0.75), lower threshold in the BirdNET UI or play a bird call near the camera to test.
- Set **latitude/longitude** in BirdNET settings (not `0,0`) so species filtering matches your area.
- RTSP **does** carry audio on the Reolink sub stream (AAC); the analysis pipeline uses **Stream 1** from `realtime.rtsp.streams`.

## Project layout


| Path                 | Purpose                                           |
| -------------------- | ------------------------------------------------- |
| `docker-compose.yml` | Mosquitto, go2rtc, BirdNET-Go, BirdsEye app       |
| `.env.example`       | Copy to `.env`; RTSP and stream name              |
| `config/config.yaml` | BirdNET-Go: RTSP URLs, MQTT broker                |
| `go2rtc/go2rtc.yaml` | go2rtc stream definitions                         |
| `app/`               | FastAPI dashboard + MQTT client + snapshot worker |
| `data/birdnet/`      | BirdNET-Go data (clips, DB)                       |
| `data/snapshots/`    | JPEGs saved by BirdsEye                           |


## API (BirdsEye)

- `GET /api/health` — MQTT connection status, snapshot dir (unauthenticated)
- `GET /api/detections?limit=200` — recent BirdNET MQTT events (JSON)
- `GET /api/snapshots` — list snapshot files with timestamps
- `GET /api/snapshots/file/{name}` — serve one JPEG
- `GET /api/timeline?window_seconds=45` — detections paired with nearest snapshot in the time window

## Remote Access

BirdsEye runs on your local network by default. If you want to access it from your phone or outside your home network, you have several options:

### Option 1: Tailscale (Recommended for Personal Use)

**Tailscale creates a private VPN network between your devices.** No port forwarding, no public exposure, works anywhere.

**Setup (5 minutes):**

1. Install Tailscale on your server:

   **Windows:**
   - Download installer from https://tailscale.com/download/windows
   - Run the installer
   - Sign in when prompted
   
   **Linux/macOS:**
   ```bash
   curl -fsSL https://tailscale.com/install.sh | sh
   sudo tailscale up
   ```

2. Install Tailscale on your phone/laptop (from app store or https://tailscale.com/download)

3. Access BirdsEye using your server's Tailscale IP:
   
   **Windows (PowerShell):**
   ```powershell
   # Find your server's Tailscale IP
   tailscale ip -4
   # Example output: 100.101.102.103
   ```
   
   **Linux/macOS:**
   ```bash
   tailscale ip -4
   ```
   
   **Access from phone:** `http://100.101.102.103:3000`

**Benefits:**
- ✅ Private and secure (only your devices can connect)
- ✅ No router configuration needed
- ✅ Works through any firewall/NAT
- ✅ Free for personal use (up to 100 devices)
- ✅ No authentication required (network-level security)

### Option 2: Cloudflare Tunnel (For Public Sharing)

**Cloudflare Tunnel exposes your server to the internet with a public URL.** Use this if you want to share with others.

**⚠️ Important: Enable authentication first!** See "Authentication" section below.

**Setup:**

1. Create a Cloudflare account (free) at https://dash.cloudflare.com

2. Install cloudflared:

   **Windows:**
   - Download from https://github.com/cloudflare/cloudflared/releases/latest
   - Look for `cloudflared-windows-amd64.exe`
   - Rename to `cloudflared.exe` and move to a folder in your PATH
   
   **Linux:**
   ```bash
   curl -L https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-amd64 -o cloudflared
   chmod +x cloudflared
   sudo mv cloudflared /usr/local/bin/
   ```

3. Create a tunnel:
   
   **Windows (PowerShell):**
   ```powershell
   cloudflared tunnel login
   cloudflared tunnel create birdseye
   ```
   
   **Linux:**
   ```bash
   cloudflared tunnel login
   cloudflared tunnel create birdseye
   ```

4. Add to `docker-compose.yml`:
   ```yaml
   cloudflared:
     image: cloudflare/cloudflared:latest
     command: tunnel run
     environment:
       - TUNNEL_TOKEN=your-token-here
     restart: unless-stopped
   ```

5. Configure tunnel to point to BirdsEye (port 3000)

**Access via:** `https://yourdomain.com` or `https://birdseye.yourdomain.com`

### Option 3: Port Forwarding + Dynamic DNS (Traditional)

Forward port 3000 on your router to your server's local IP. Use DuckDNS or No-IP for a friendly URL.

**⚠️ Requires authentication enabled!**

## Authentication

By default, BirdsEye has **no authentication** and is accessible to anyone on your local network. This is fine for Tailscale (private VPN), but **you must enable authentication** before exposing to the public internet.

### Enable HTTP Basic Auth

1. Edit `.env`:
   ```bash
   AUTH_ENABLED=true
   AUTH_USERNAME=your-username
   AUTH_PASSWORD=your-secure-password
   ```

2. Restart BirdsEye:
   ```bash
   docker compose restart birdseye
   ```

3. Now all endpoints (except `/api/health`) require username/password

**Browser behavior:** You'll see a login prompt when visiting the dashboard.

**Security notes:**
- `/api/health` remains unauthenticated for monitoring
- Use a strong password if exposing publicly
- Consider OAuth (Google/GitHub login) for sharing with multiple people (future feature)

## License

BirdNET model weights are subject to **BirdNET** (CC-BY-NC) terms; use accordingly for non-commercial/personal projects.