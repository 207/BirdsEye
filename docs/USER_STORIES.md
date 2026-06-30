# BirdsEye — product backlog (user stories)

Prioritized feature and bug work after Phase 1 (local RTSP + BirdNET + go2rtc + dashboard).

---

## Epic: Identity & access

### AUTH-1 — Sign in with OAuth

**As a** BirdsEye host,  
**I want** to sign in with Google or GitHub (OAuth),  
**So that** I don’t manage another password and can secure my dashboard.

**Acceptance criteria**

- Unauthenticated users cannot access BirdsEye dashboard or admin APIs.
- OAuth flow completes and creates or links a local user session.
- Session persists across browser restarts (configurable expiry).
- Logout clears session and revokes client-side tokens.

**Notes**

- BirdNET-Go already has optional Google/GitHub auth in its own UI; BirdsEye needs its own auth layer for the unified app.
- Decide: protect only BirdsEye, or also gate go2rtc/BirdNET proxies.

---

### AUTH-2 — Local admin / first-run setup

**As a** first-time installer,  
**I want** a simple way to claim the instance as owner,  
**So that** OAuth can be configured without leaving the stack wide open on first boot.

**Acceptance criteria**

- First visit prompts for setup token or “claim this instance” before OAuth is required.
- Document env vars for OAuth client IDs/secrets in README.

---

## Epic: Sharing your birdcam

### SHARE-1 — Invite viewers (read-only)

**As a** camera owner,  
**I want** to share a link or invite with family/friends,  
**So that** they can watch the live stream and see recent bird detections without editing my config.

**Acceptance criteria**

- Owner generates a share link or invites by email (OAuth identity).
- Viewers see: live stream (go2rtc embed/proxy), timeline of detections, species labels from BirdNET.
- Viewers cannot change thresholds, RTSP URLs, or delete clips.
- Share links can be revoked and optionally expire.

---

### SHARE-2 — Multi-tenant / multiple cameras (later)

**As a** user with two yards or a community feeder,  
**I want** multiple cameras under one account,  
**So that** each stream has its own timeline and share settings.

**Acceptance criteria**

- Deferred until SHARE-1 ships; capture in design so AUTH-1 doesn’t paint us into a corner.

---

## Epic: Detection quality (false positives)

### DETECT-1 — Confidence threshold slider (BirdsEye)

**As a** backyard birder,  
**I want** a slider for minimum confidence on the BirdsEye dashboard (or settings page),  
**So that** I can reduce false positives without editing YAML by hand.

**Acceptance criteria**

- Slider range matches BirdNET semantics (e.g. 0.5–0.95).
- Changing the slider updates what appears on the **BirdsEye timeline** and MQTT-driven events (filter client-side or sync to BirdNET threshold via API if available).
- Default matches current BirdNET `birdnet.threshold` on startup.
- Setting persists across restarts (DB or config file).

**Bug context**

- False positives at default sensitivity; user needs tunable cutoff without reopening BirdNET setup wizard.

**Technical notes**

- BirdNET-Go already exposes `birdnet.threshold` in `config/config.yaml` (currently `0.75`). Short-term: document tuning in BirdNET UI **Settings → BirdNET**. Medium-term: BirdsEye settings page + optional write-back to BirdNET API v2 settings.

---

### DETECT-2 — Hide / correct mislabels (later)

**As a** user,  
**I want** to mark a detection as wrong species or dismiss it,  
**So that** my timeline and stats reflect what I actually saw.

**Acceptance criteria**

- Dismiss hides event from BirdsEye timeline only (or optionally feeds back to BirdNET if API supports).
- Optional “correct species” override stored in BirdsEye DB.

---

## Epic: Onboarding & config

### CONFIG-1 — Location for species filtering ✅ (done in repo)

**As a** user in Arlington, VA,  
**I want** my coordinates set in BirdNET config,  
**So that** range filters and species lists match my area.

**Status:** Set in `config/config.yaml`:

- Latitude `38.8816`, longitude `-77.0910` (Arlington, Virginia)
- `locationconfigured: true`

**Acceptance criteria**

- After `docker compose restart birdnet-go`, BirdNET dashboard shows configured location and uses US mid-Atlantic range hints.

---

### CONFIG-2 — First-run wizard in BirdsEye (later)

**As a** new user,  
**I want** BirdsEye to walk me through RTSP URL, location, and threshold,  
**So that** I don’t depend on BirdNET’s popup or YAML editing.

**Acceptance criteria**

- Wizard sets go2rtc stream, BirdNET RTSP, lat/long, and initial threshold.
- Skippable if `config/config.yaml` already complete.

---

## Suggested implementation order

1. **CONFIG-1** — location (done); restart BirdNET-Go.
2. **DETECT-1** — confidence slider (quick win, reduces false positives pain).
3. **AUTH-1** + **AUTH-2** — before any public sharing.
4. **SHARE-1** — depends on auth.
5. **DETECT-2**, **SHARE-2**, **CONFIG-2** — polish / scale.

---

## Out of scope (Phase 2 from original plan)

- Image-based species ID (e.g. Birder on snapshots).
- Mobile native apps (responsive web first).
