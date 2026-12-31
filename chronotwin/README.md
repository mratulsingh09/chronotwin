# ChronoTwin: Real-Time CCTV-to-3D Crowd Intelligence

> **"See the crowd before it becomes a crisis"**

ChronoTwin is an end-to-end edge-to-digital-twin platform that converts 2D surveillance video streams into a live, interactive, orbitable 3D digital twin for proactive crowd management.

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

## 🔒 Privacy by Design

- **Zero Frame Persistence:** Video frames are held exclusively in volatile RAM for bounding-box inference and immediately freed.
- **No Biometrics:** Only the bottom-centre $(u, v)$ pixel coordinate of detected pedestrians is extracted. No facial embeddings, no demographics, no visual identity features are ever stored, logged, or transmitted.
- **Anonymized Metric Coordinates:** Downstream WebSockets broadcast only abstract metric coordinates $(x, z)$, velocities, and zone aggregates.

---

## ⚡ Quickstart

### 1. Backend (FastAPI + Python 3.11+)

```bash
cd chronotwin/backend
pip install -r requirements.txt

# Run pytest verification suite (homography, tracker, hysteresis, detector)
python -m pytest tests/ -v

# Start FastAPI server on port 8000
python -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

### 2. Frontend (Vite + React + Three.js + TypeScript)

```bash
cd chronotwin/frontend
npm install
npm run dev
```

Open `http://localhost:5173` to view the 3D twin.

---

## 📐 Camera Calibration Guide

To project 2D image coordinates $(u, v)$ to metric ground plane coordinates $(x, z)$:

1. **Mark Ground Points:** Measure at least 4 ground control points on the physical floor in meters $(x_i, z_i)$, e.g., corners of a tile grid, gate thresholds, or pillars.
2. **Find Image Coordinates:** Note the corresponding pixel coordinates $(u_i, v_i)$ in the camera frame (using calibration tools or OpenCV `setMouseCallback`).
3. **Update `data/calibration.json`:**
   ```json
   {
     "camera_id": "cam_01",
     "image_width": 1920,
     "image_height": 1080,
     "image_points": [[120, 820], [1800, 820], [1600, 400], [320, 400]],
     "floor_points": [[2.0, 28.0], [28.0, 28.0], [25.0, 10.0], [5.0, 10.0]],
     "floor_polygon": [[0,0], [30,0], [30,30], [0,30]],
     "method": "RANSAC"
   }
   ```
4. The backend computes the $3 \times 3$ homography matrix $H$ via OpenCV RANSAC and filters points falling outside `floor_polygon`.

---

## 🎮 Operating Modes

Switch modes on the fly via the UI or `POST /mode`:

1. **REPLAY (Default Demo):** Streams pre-computed crowd movements from `data/replay_tracks.json` without needing a live video source.
2. **SIMULATOR:** Synthesizes stochastic agents wandering the venue. Test bottleneck capacity and zone warning thresholds by triggering surges via `POST /surge`.
3. **LIVE:** Executes the full vision pipeline: detection $\rightarrow$ homography $\rightarrow$ Kalman tracker.

---

## ⚠️ Honest Limitations & Assumptions

1. **Ground-Plane Assumption:** Homography assumes a flat floor. Slopes, multi-tier platforms, or stairs require multi-plane homographies or full 3D pose estimation.
2. **Single Camera Occlusion:** Dense crowds can cause severe visual occlusion. While the Kalman filter coasts occluded agents up to `max_age` frames, prolonged occlusion requires multi-camera re-identification.
3. **Estimates, Not Guarantees:** Time-to-Congestion (TTC) is a linear rate estimate based on exponential moving average (EMA) inflow. It assists crowd managers with early warning but does not model fluid-dynamic crowd turbulence or sudden behavioral panics.
