"""Synthetic agent simulator for stress-testing bottlenecks.

Agents navigate a simple floor using random-walk + drift toward exits.
A POST /surge command injects agents near a gate with a given intensity
and duration, exercising the zone warning/critical pipeline without
needing real video.
"""
from __future__ import annotations

import logging
import math
import random
import time
from dataclasses import dataclass, field
from typing import Optional

import numpy as np

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Agent
# ---------------------------------------------------------------------------

@dataclass
class SimAgent:
    id: int
    x: float
    z: float
    vx: float = 0.0
    vz: float = 0.0
    created_at: float = field(default_factory=time.time)
    lifetime: float = 60.0  # seconds


# ---------------------------------------------------------------------------
# Surge request
# ---------------------------------------------------------------------------

@dataclass
class SurgeEvent:
    gate_id: str
    gate_x: float
    gate_z: float
    intensity: float   # agents per second
    duration: float    # seconds
    started_at: float = field(default_factory=time.time)
    spawned: float = 0.0  # fractional agents spawned so far


# ---------------------------------------------------------------------------
# Simulator
# ---------------------------------------------------------------------------

class Simulator:
    """
    Maintains a population of synthetic pedestrian agents.

    Parameters
    ----------
    venue_config:
        Parsed venue config dict (see data/venue_config.json).
    max_agents:
        Hard cap on simultaneous agents.
    base_spawn_rate:
        Background agents injected per second (before any surge).
    """

    def __init__(
        self,
        venue_config: dict,
        max_agents: int = 300,
        base_spawn_rate: float = 2.0,
    ) -> None:
        self._venue = venue_config
        self._max_agents = max_agents
        self._base_rate = base_spawn_rate
        self._agents: list[SimAgent] = []
        self._surges: list[SurgeEvent] = []
        self._id_counter = 0
        self._last_tick = time.time()

        # Parse floor bounds
        fw = float(venue_config.get("floor_width_m", 40.0))
        fd = float(venue_config.get("floor_depth_m", 30.0))
        self._floor_w = fw
        self._floor_d = fd

        # Parse gates for surge injection points
        self._gates: dict[str, tuple[float, float]] = {}
        for g in venue_config.get("gates", []):
            pos = g["position"]
            self._gates[g["id"]] = (float(pos[0]), float(pos[1]))

    # ------------------------------------------------------------------

    def add_surge(
        self, gate_id: str, intensity: float, duration: float
    ) -> bool:
        """Inject a surge at the given gate. Returns True if gate found."""
        if gate_id not in self._gates:
            logger.warning("Unknown gate_id: %s", gate_id)
            return False
        gx, gz = self._gates[gate_id]
        self._surges.append(
            SurgeEvent(
                gate_id=gate_id,
                gate_x=gx,
                gate_z=gz,
                intensity=intensity * 20,  # scale: 0-1 → 0-20 agents/s
                duration=duration,
            )
        )
        logger.info(
            "Surge at %s: %.1f agents/s for %.1f s", gate_id, intensity * 20, duration
        )
        return True

    def tick(self) -> list[tuple[int, float, float, float, float]]:
        """
        Advance simulation by one time step.

        Returns list of (id, x, z, vx, vz) for all living agents.
        """
        now = time.time()
        dt = now - self._last_tick
        self._last_tick = now

        # Remove expired agents
        self._agents = [a for a in self._agents if now - a.created_at < a.lifetime]

        # Expire finished surges
        active_surges = []
        for surge in self._surges:
            if now - surge.started_at < surge.duration:
                active_surges.append(surge)
        self._surges = active_surges

        # Spawn background agents
        if len(self._agents) < self._max_agents:
            bg_spawn = self._base_rate * dt
            if random.random() < bg_spawn - int(bg_spawn):
                bg_spawn = int(bg_spawn) + 1
            else:
                bg_spawn = int(bg_spawn)
            for _ in range(int(bg_spawn)):
                self._spawn_random()

        # Spawn surge agents
        for surge in self._surges:
            to_spawn = surge.intensity * dt + (surge.spawned % 1.0)
            n = int(to_spawn)
            surge.spawned += surge.intensity * dt
            for _ in range(min(n, self._max_agents - len(self._agents))):
                self._spawn_at(surge.gate_x, surge.gate_z)

        # Move agents
        for agent in self._agents:
            self._move(agent, dt)

        return [
            (a.id, a.x, a.z, a.vx, a.vz)
            for a in self._agents
        ]

    # ------------------------------------------------------------------

    def _spawn_random(self) -> None:
        x = random.uniform(0, self._floor_w * 0.75)
        z = random.uniform(0, self._floor_d)
        self._spawn_at(x, z)

    def _spawn_at(self, gx: float, gz: float) -> None:
        if len(self._agents) >= self._max_agents:
            return
        self._id_counter += 1
        speed = random.uniform(0.5, 1.5)
        angle = random.uniform(0, 2 * math.pi)
        self._agents.append(
            SimAgent(
                id=self._id_counter,
                x=gx + random.gauss(0, 0.5),
                z=gz + random.gauss(0, 0.5),
                vx=speed * math.cos(angle),
                vz=speed * math.sin(angle),
                lifetime=random.uniform(30, 90),
            )
        )

    def _move(self, agent: SimAgent, dt: float) -> None:
        """Random walk with soft boundary reflection."""
        # Add small random jitter
        agent.vx += random.gauss(0, 0.1)
        agent.vz += random.gauss(0, 0.1)
        # Speed limit
        speed = math.sqrt(agent.vx ** 2 + agent.vz ** 2)
        if speed > 2.0:
            agent.vx *= 2.0 / speed
            agent.vz *= 2.0 / speed

        agent.x += agent.vx * dt
        agent.z += agent.vz * dt

        # Soft boundary clamp and reflect
        margin = 1.0
        if agent.x < margin:
            agent.x = margin
            agent.vx = abs(agent.vx)
        if agent.x > self._floor_w - margin:
            agent.x = self._floor_w - margin
            agent.vx = -abs(agent.vx)
        if agent.z < margin:
            agent.z = margin
            agent.vz = abs(agent.vz)
        if agent.z > self._floor_d - margin:
            agent.z = self._floor_d - margin
            agent.vz = -abs(agent.vz)
