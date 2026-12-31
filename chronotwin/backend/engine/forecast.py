"""Generate synthetic replay data for the demo.

Produces data/replay_tracks.json with ~300 frames of crowd movement
through the demo_station venue. Run once to seed the data directory.
"""
from __future__ import annotations

import json
import math
import random
import sys
from pathlib import Path

random.seed(42)

FLOOR_W = 30.0
FLOOR_D = 30.0
NUM_AGENTS = 25
NUM_FRAMES = 300
FPS = 10.0  # replay frames per second


def _make_agent(agent_id: int) -> dict:
    speed = random.uniform(0.3, 1.2)
    angle = random.uniform(0, 2 * math.pi)
    return {
        "id": agent_id,
        "x": random.uniform(1.0, FLOOR_W - 1.0),
        "z": random.uniform(1.0, FLOOR_D - 1.0),
        "vx": speed * math.cos(angle),
        "vz": speed * math.sin(angle),
    }


def _move(agent: dict, dt: float) -> None:
    agent["vx"] += random.gauss(0, 0.05)
    agent["vz"] += random.gauss(0, 0.05)
    speed = math.sqrt(agent["vx"] ** 2 + agent["vz"] ** 2)
    if speed > 1.5:
        agent["vx"] *= 1.5 / speed
        agent["vz"] *= 1.5 / speed

    agent["x"] += agent["vx"] * dt
    agent["z"] += agent["vz"] * dt

    margin = 1.0
    if agent["x"] < margin:
        agent["x"] = margin
        agent["vx"] = abs(agent["vx"])
    if agent["x"] > FLOOR_W - margin:
        agent["x"] = FLOOR_W - margin
        agent["vx"] = -abs(agent["vx"])
    if agent["z"] < margin:
        agent["z"] = margin
        agent["vz"] = abs(agent["vz"])
    if agent["z"] > FLOOR_D - margin:
        agent["z"] = FLOOR_D - margin
        agent["vz"] = -abs(agent["vz"])


def generate(output_path: Path) -> None:
    agents = [_make_agent(i + 1) for i in range(NUM_AGENTS)]
    dt = 1.0 / FPS
    frames = []

    for frame_idx in range(NUM_FRAMES):
        ts = frame_idx * dt

        # Surge between frames 100-150: add extra agents near gate_east
        if 100 <= frame_idx < 150 and frame_idx % 5 == 0:
            agents.append(_make_agent(len(agents) + 1))
            agents[-1]["x"] = 28.0 + random.gauss(0, 0.5)
            agents[-1]["z"] = 15.0 + random.gauss(0, 0.5)

        # Move all agents
        for a in agents:
            _move(a, dt)

        frames.append({
            "ts": round(ts, 3),
            "tracks": [
                {
                    "id": a["id"],
                    "x": round(a["x"], 3),
                    "z": round(a["z"], 3),
                    "vx": round(a["vx"], 3),
                    "vz": round(a["vz"], 3),
                }
                for a in agents
            ],
        })

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(frames, indent=None))
    print(f"Generated {len(frames)} frames → {output_path}")


if __name__ == "__main__":
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("data/replay_tracks.json")
    generate(out)
