# ChronoTwin: Real-Time CCTV-to-3D Crowd Intelligence

> **"See the crowd before it becomes a crisis"**

ChronoTwin turns 2D surveillance video into a live, orbitable 3D digital twin for proactive crowd management.

---

## 🏛️ Architecture

```
                                  CAMERA FEED (RTSP / Video / Dataset)
                                                  │
                                                  ▼
                        ┌───────────────────────────────────────────────────┐
                        │              PRIVACY-BY-DESIGN EDGE               │
                        │  • Frames processed in memory and dropped         │
                        │  • YOLOv8n ONNX (person-only detection)           │
                        │  • Zero biometric/facial/pixel storage            │
                        └─────────────────────────┬─────────────────────────┘
                                                  │ (u, v) bottom-centre px
                                                  ▼
                        ┌───────────────────────────────────────────────────┐
                        │             HOMOGRAPHY PROJECTION                 │
                        │  • 4+ point RANSAC floor calibration              │
                        │  • Planar projection: (u, v) → (x, z) in metres   │
                        │  • Polygonal floor boundary verification          │
                        └─────────────────────────┬─────────────────────────┘
                                                  │ (x, z) metres
                                                  ▼
                        ┌───────────────────────────────────────────────────┐
                        │           KALMAN TRACKER & FORECAST               │
                        │  • State: [x, z, vx, vz] (constant velocity)      │
                        │  • Hungarian association with distance gating     │
                        │  • Occlusion coasting up to max_age               │
                        │  • Zone density (p/m²) + EMA inflow rate          │
                        │  • Time-To-Congestion (TTC) predictive countdown  │
                        └─────────────────────────┬─────────────────────────┘
                                                  │ WebSocket @ 20 Hz
                                                  ▼
                        ┌───────────────────────────────────────────────────┐
                        │            THREE.JS 3D DIGITAL TWIN               │
                        │  • InstancedMesh capsules (500+ agents @ 60 FPS)  │
                        │  • Dynamic zone color shift (Green→Amber→Red)     │
                        │  • Critical pulse animation + Density heatmap     │
                        │  • Glassmorphic HUD + Stress surge simulator      │
                        └───────────────────────────────────────────────────┘
```

---

## 📁 Repository Structure

```
chronotwin/
  backend/           (FastAPI, Python 3.11+)
    app/
      main.py        (FastAPI REST + 20 Hz WebSocket /ws/telemetry)
      config.py      (pydantic-settings configuration)
      schemas.py     (Pydantic schemas: TelemetryPacket, ZoneStatus, ModeRequest)
    vision/
      detector.py    (YOLOv8n ONNX person detector + pure-numpy NMS)
      homography.py  (cv2.findHomography RANSAC: (u,v) px → (x,z) metres)
      tracker.py     (Constant-velocity Kalman filter + Hungarian association)
    engine/
      zones.py       (Zone occupancy, density, EMA inflow, hysteresis, TTC)
      simulator.py   (Synthetic agent crowd simulator with /surge injection)
      replay.py      (Looping precomputed track streamer from data/)
      gen_replay.py  (Replay trajectory generator)
    tests/
      test_detector.py   (Preprocessing, NMS, bottom-centre foot extraction)
      test_homography.py (RANSAC calibration, boundary rejection)
      test_tracker.py    (ID stability, occlusion coasting, state vector)
      test_zones.py      (Status hysteresis, TTC calculation, confidence)
      test_api.py        (FastAPI health, metrics, mode switch, surge, WebSocket)
    Dockerfile       (Slim non-root Dockerfile for containerized deployment)
    requirements.txt (Pinned dependencies)
    .env.example     (Environment template)
  frontend/          (Vite + React + TypeScript + Three.js + Zustand)
    src/
      components/
        SceneViewer.tsx     (Three.js Canvas, OrbitControls, top-down rig)
        VenueScene.tsx      (Floor, walls, gates, pillars, zone tiles)
        PedestrianLayer.tsx (InstancedMesh capsules, interpolation, trails)
        DensityHeatmap.tsx  (Dynamic canvas overlay on venue floor)
        HUD.tsx             (Glassmorphic headcount, zone bars, TTC, alerts)
        ControlPanel.tsx    (Mode switcher, surge injector, display toggles)
      hooks/
        useTelemetrySocket.ts (WebSocket with exponential backoff)
      store/
        appStore.ts         (Zustand single-source-of-truth state)
      types/
        telemetry.ts        (TypeScript interfaces for packets & venue)
      App.tsx
      main.tsx
      index.css
    package.json
    tsconfig.json
    vercel.json      (Vercel SPA routing and security headers)
    .env.example
  data/
    venue_config.json   (Demo transit hub zones, gates, walls, pillars)
    calibration.json    (Camera-to-floor 6-point homography calibration)
    replay_tracks.json  (Precomputed 300-frame synthetic crowd replay dataset)
  notebooks/
    export_and_test.ipynb (Colab notebook for ONNX export & benchmark)
  README.md
```

---

## 🔒 Privacy by Design

- **Zero Frame Persistence:** Frames are held strictly in memory for bounding-box inference and immediately discarded.
- **No Biometrics:** Only the bottom-centre $(u, v)$ pixel coordinate is computed. No facial recognition, re-identification embeddings, or personal attributes exist anywhere in the pipeline.
- **Anonymized Metric Coordinates:** Only $(x, z)$ floor coordinates, velocities, and aggregate zone densities are transmitted over the wire.

---

## 🚀 Quickstart

### Backend Setup
```bash
cd chronotwin/backend
pip install -r requirements.txt

# Run full test suite (46 passed)
python -m pytest tests/ -v

# Run FastAPI server
python -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

### Frontend Setup
```bash
cd chronotwin/frontend
npm install
npm run build
npm run dev
```

Visit `http://localhost:5173` to interact with the 3D venue.

---

## 📐 Camera Calibration Guide

1. Identify 4 or more landmark coordinates on the floor plane in meters $(x_i, z_i)$.
2. Identify their pixel locations $(u_i, v_i)$ in camera view.
3. Edit `data/calibration.json`:
   ```json
   {
     "camera_id": "cam_01",
     "image_points": [[120, 820], [1800, 820], [1600, 400], [320, 400], [960, 1050], [960, 300]],
     "floor_points": [[2.0, 28.0], [28.0, 28.0], [25.0, 10.0], [5.0, 10.0], [15.0, 30.0], [15.0, 2.0]],
     "floor_polygon": [[0,0], [30,0], [30,30], [0,30]],
     "method": "RANSAC"
   }
   ```
4. The backend computes $H$ and projects person foot points $(u, v)$ to $(x, z)$, rejecting points outside `floor_polygon`.

---

## ⚠️ Honest Limitations

- **Single Camera Ground-Plane Assumption:** Assumes a planar floor. Slopes and stairs require multi-plane homographies.
- **Severe Occlusion:** Heavy crowds cause line-of-sight occlusion; the Kalman filter coasts tracks for `max_age` frames before pruning.
- **TTC is an Estimate:** Time-To-Congestion is computed via $TTC = \frac{Capacity - Occupancy}{Inflow}$ smoothed with an exponential moving average (EMA). It is a proactive indicator, not a definitive guarantee.
