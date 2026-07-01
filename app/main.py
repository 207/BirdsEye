import asyncio
import json
import logging
import os
import secrets
import time
from collections import deque
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path

import httpx
from aiomqtt import Client as MqttClient
from fastapi import Depends, FastAPI, HTTPException
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from fastapi.staticfiles import StaticFiles

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("birdseye")

DETECTIONS: deque[dict] = deque(maxlen=2000)
MQTT_CONNECTED = False
SNAPSHOT_DIR = Path(os.environ.get("SNAPSHOT_DIR", "./data/snapshots"))
GO2RTC_INTERNAL = os.environ.get("GO2RTC_INTERNAL_URL", "http://go2rtc:1984").rstrip("/")
GO2RTC_STREAM = os.environ.get("GO2RTC_STREAM", "backyard")
MQTT_HOST = os.environ.get("MQTT_HOST", "localhost")
MQTT_PORT = int(os.environ.get("MQTT_PORT", "1883"))
MQTT_PREFIX = os.environ.get("MQTT_TOPIC_PREFIX", "birdnet")
SNAPSHOT_INTERVAL = max(5, int(os.environ.get("SNAPSHOT_INTERVAL_SECONDS", "30")))
CORRELATION_WINDOW = max(5, int(os.environ.get("CORRELATION_WINDOW_SECONDS", "45")))
GO2RTC_PUBLIC_URL = os.environ.get("GO2RTC_PUBLIC_URL", "http://127.0.0.1:1984").rstrip("/")

# Auth configuration
AUTH_ENABLED = os.environ.get("AUTH_ENABLED", "false").lower() == "true"
AUTH_USERNAME = os.environ.get("AUTH_USERNAME", "birder")
AUTH_PASSWORD = os.environ.get("AUTH_PASSWORD", "changeme")

_static = Path(__file__).resolve().parent / "static"
security = HTTPBasic()


def verify_credentials(credentials: HTTPBasicCredentials = Depends(security)) -> str:
    """Verify HTTP Basic Auth credentials if AUTH_ENABLED is true."""
    if not AUTH_ENABLED:
        return "anonymous"
    
    correct_username = secrets.compare_digest(credentials.username, AUTH_USERNAME)
    correct_password = secrets.compare_digest(credentials.password, AUTH_PASSWORD)
    
    if not (correct_username and correct_password):
        raise HTTPException(
            status_code=401,
            detail="Incorrect username or password",
            headers={"WWW-Authenticate": "Basic"},
        )
    return credentials.username


def _parse_detection_ts(payload: dict) -> float | None:
    """BirdNET-Go MQTT JSON uses Date + Time (local) fields."""
    d = payload.get("Date") or payload.get("date")
    t = payload.get("Time") or payload.get("time")
    if not d or not t:
        return None
    try:
        if isinstance(t, str) and len(t.split(":")) == 2:
            t = f"{t}:00"
        dt = datetime.strptime(f"{d} {t}", "%Y-%m-%d %H:%M:%S")
        return dt.replace(tzinfo=timezone.utc).timestamp()
    except (ValueError, TypeError):
        try:
            return datetime.now(timezone.utc).timestamp()
        except Exception:
            return None


def _handle_mqtt_payload(topic: str, raw: bytes) -> None:
    text = raw.decode("utf-8", errors="replace").strip()
    if not text or text[0] not in "{[":
        return
    try:
        payload = json.loads(text)
    except json.JSONDecodeError:
        return
    if not isinstance(payload, dict):
        return
    if "CommonName" not in payload and "commonName" not in payload:
        return
    name = payload.get("CommonName") or payload.get("commonName")
    received = time.time()
    payload_ts = _parse_detection_ts(payload)
    d = payload.get("Date") or payload.get("date")
    tm = payload.get("Time") or payload.get("time")
    rec = {
        "ts": received,
        "payload_ts": payload_ts,
        "event_display": f"{d} {tm}" if d and tm else None,
        "iso": datetime.fromtimestamp(received, tz=timezone.utc).isoformat(),
        "common_name": name,
        "scientific_name": payload.get("ScientificName") or payload.get("scientificName"),
        "confidence": payload.get("Confidence") or payload.get("confidence"),
        "source": payload.get("Source") or payload.get("source"),
        "species_code": payload.get("SpeciesCode") or payload.get("speciesCode"),
        "topic": topic,
    }
    DETECTIONS.appendleft(rec)
    logger.info("detection: %s (%.2f)", name, float(rec["confidence"] or 0))


async def mqtt_loop(stop: asyncio.Event) -> None:
    global MQTT_CONNECTED
    while not stop.is_set():
        try:
            async with MqttClient(hostname=MQTT_HOST, port=MQTT_PORT) as client:
                await client.subscribe(f"{MQTT_PREFIX}/#")
                MQTT_CONNECTED = True
                logger.info("MQTT connected to %s:%s", MQTT_HOST, MQTT_PORT)
                async for message in client.messages:
                    if stop.is_set():
                        break
                    try:
                        _handle_mqtt_payload(str(message.topic), message.payload)
                    except Exception as e:
                        logger.warning("mqtt handler: %s", e)
        except asyncio.CancelledError:
            break
        except Exception as e:
            MQTT_CONNECTED = False
            logger.warning("MQTT disconnected: %s — retry in 5s", e)
            try:
                await asyncio.wait_for(stop.wait(), timeout=5.0)
            except asyncio.TimeoutError:
                pass
    MQTT_CONNECTED = False


async def snapshot_loop(stop: asyncio.Event) -> None:
    SNAPSHOT_DIR.mkdir(parents=True, exist_ok=True)
    async with httpx.AsyncClient(timeout=30.0) as http:
        while not stop.is_set():
            try:
                url = f"{GO2RTC_INTERNAL}/api/frame.jpeg"
                r = await http.get(url, params={"src": GO2RTC_STREAM})
                if r.status_code == 200 and r.content[:2] == b"\xff\xd8":
                    fn = f"{int(time.time())}.jpg"
                    path = SNAPSHOT_DIR / fn
                    path.write_bytes(r.content)
                    logger.debug("snapshot %s (%s bytes)", fn, len(r.content))
                else:
                    logger.debug("snapshot skip: status=%s len=%s", r.status_code, len(r.content))
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.warning("snapshot error: %s", e)
            try:
                await asyncio.wait_for(stop.wait(), timeout=float(SNAPSHOT_INTERVAL))
            except asyncio.TimeoutError:
                pass


@asynccontextmanager
async def lifespan(app: FastAPI):
    stop = asyncio.Event()
    mqtt_task = asyncio.create_task(mqtt_loop(stop))
    snap_task = asyncio.create_task(snapshot_loop(stop))
    yield
    stop.set()
    mqtt_task.cancel()
    snap_task.cancel()
    await asyncio.gather(mqtt_task, snap_task, return_exceptions=True)


app = FastAPI(title="BirdsEye", lifespan=lifespan)
app.mount("/assets", StaticFiles(directory=str(_static)), name="assets")

logger.info("BirdsEye starting - AUTH_ENABLED: %s", AUTH_ENABLED)
if AUTH_ENABLED:
    logger.info("Authentication enabled for user: %s", AUTH_USERNAME)
else:
    logger.warning("Authentication DISABLED - all endpoints publicly accessible")


@app.get("/api/health")
async def health():
    return {
        "mqtt_connected": MQTT_CONNECTED,
        "snapshots_dir": str(SNAPSHOT_DIR),
        "detection_count": len(DETECTIONS),
        "auth_enabled": AUTH_ENABLED,
    }


@app.get("/api/config")
async def api_config(user: str = Depends(verify_credentials)):
    return {
        "go2rtc_public_url": GO2RTC_PUBLIC_URL,
        "go2rtc_stream": GO2RTC_STREAM,
        "correlation_window_seconds": CORRELATION_WINDOW,
    }


@app.get("/api/detections")
async def api_detections(limit: int = 200, user: str = Depends(verify_credentials)):
    lim = max(1, min(limit, 2000))
    return list(DETECTIONS)[:lim]


@app.get("/api/snapshots")
async def api_snapshots(user: str = Depends(verify_credentials)):
    SNAPSHOT_DIR.mkdir(parents=True, exist_ok=True)
    out = []
    for p in sorted(SNAPSHOT_DIR.glob("*.jpg"), key=lambda x: x.stat().st_mtime, reverse=True):
        st = p.stat()
        out.append(
            {
                "name": p.name,
                "ts": st.st_mtime,
                "iso": datetime.fromtimestamp(st.st_mtime, tz=timezone.utc).isoformat(),
            }
        )
    return out[:500]


@app.get("/api/snapshots/file/{name}")
async def api_snapshot_file(name: str, user: str = Depends(verify_credentials)):
    if "/" in name or ".." in name:
        raise HTTPException(status_code=400, detail="invalid name")
    path = SNAPSHOT_DIR / name
    if not path.is_file() or path.suffix.lower() not in (".jpg", ".jpeg"):
        raise HTTPException(status_code=404, detail="not found")
    return FileResponse(path, media_type="image/jpeg")


@app.get("/api/timeline")
async def api_timeline(window_seconds: int | None = None, user: str = Depends(verify_credentials)):
    w = float(window_seconds if window_seconds is not None else CORRELATION_WINDOW)
    snaps = await api_snapshots(user=user)
    snap_ts_list = [(s["ts"], s["name"]) for s in snaps]
    items = []
    seen = set()
    for det in list(DETECTIONS):
        key = (det["ts"], det.get("common_name"))
        if key in seen:
            continue
        seen.add(key)
        best = None
        best_dt = None
        for st, name in snap_ts_list:
            dt = abs(st - det["ts"])
            if dt <= w and (best_dt is None or dt < best_dt):
                best = name
                best_dt = dt
        items.append(
            {
                **det,
                "snapshot": best,
                "snapshot_delta_seconds": round(best_dt, 2) if best_dt is not None else None,
            }
        )
    return {"window_seconds": w, "items": items[:300]}


@app.get("/", response_class=HTMLResponse)
async def index(user: str = Depends(verify_credentials)):
    html_path = _static / "index.html"
    if html_path.is_file():
        return html_path.read_text(encoding="utf-8")
    return "<html><body>Missing static/index.html</body></html>"
