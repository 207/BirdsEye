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

- `GET /api/health` — MQTT connection status, snapshot dir
- `GET /api/detections?limit=200` — recent BirdNET MQTT events (JSON)
- `GET /api/snapshots` — list snapshot files with timestamps
- `GET /api/snapshots/file/{name}` — serve one JPEG
- `GET /api/timeline?window_seconds=45` — detections paired with nearest snapshot in the time window

## License

BirdNET model weights are subject to **BirdNET** (CC-BY-NC) terms; use accordingly for non-commercial/personal projects.