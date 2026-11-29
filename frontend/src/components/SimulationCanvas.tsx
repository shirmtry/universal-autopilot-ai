import { useEffect, useRef, useState } from "react";
import type { MapGeometry, TelemetryFrame } from "../types";

interface Bounds {
  minX: number;
  minY: number;
  maxX: number;
  maxY: number;
}

function normalizeBounds(raw: unknown): Bounds | null {
  if (!raw) return null;
  if (Array.isArray(raw) && raw.length >= 4) {
    return { minX: Number(raw[0]), minY: Number(raw[1]), maxX: Number(raw[2]), maxY: Number(raw[3]) };
  }
  const object = raw as Record<string, number>;
  if (typeof object.min_x === "number") {
    return { minX: object.min_x, minY: object.min_y, maxX: object.max_x, maxY: object.max_y };
  }
  return null;
}

const SIGNAL_COLORS: Record<string, string> = {
  green: "#34d399",
  yellow: "#fbbf24",
  red: "#f87171",
  amber: "#fbbf24",
};

export function SimulationCanvas({
  frame,
  map,
  egoSize = { length: 4.6, width: 1.85 },
  emptyLabel = "Awaiting telemetry",
}: {
  frame: TelemetryFrame | null;
  map: MapGeometry | null;
  egoSize?: { length: number; width: number };
  emptyLabel?: string;
}) {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const wrapRef = useRef<HTMLDivElement>(null);
  const [size, setSize] = useState({ width: 860, height: 460 });

  useEffect(() => {
    const node = wrapRef.current;
    if (!node) return;
    const observer = new ResizeObserver((entries) => {
      const rect = entries[0]?.contentRect;
      if (rect) setSize({ width: Math.max(320, rect.width), height: Math.max(280, rect.height) });
    });
    observer.observe(node);
    return () => observer.disconnect();
  }, []);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const dpr = window.devicePixelRatio || 1;
    canvas.width = Math.round(size.width * dpr);
    canvas.height = Math.round(size.height * dpr);
    const ctx = canvas.getContext("2d");
    if (!ctx) return;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    const { width, height } = size;

    const gradient = ctx.createLinearGradient(0, 0, width, height);
    gradient.addColorStop(0, "#070d17");
    gradient.addColorStop(1, "#0a1422");
    ctx.fillStyle = gradient;
    ctx.fillRect(0, 0, width, height);

    const mapMatches = map && (!frame || map.id === frame.map_id);
    const bounds = normalizeBounds(frame?.bounds) ?? normalizeBounds(map?.bounds);
    if (!bounds) {
      ctx.fillStyle = "#41546f";
      ctx.font = "13px 'Segoe UI', sans-serif";
      ctx.textAlign = "center";
      ctx.fillText(emptyLabel, width / 2, height / 2);
      return;
    }

    const pad = 34;
    const spanX = Math.max(1, bounds.maxX - bounds.minX);
    const spanY = Math.max(1, bounds.maxY - bounds.minY);
    const scale = Math.min((width - pad * 2) / spanX, (height - pad * 2) / spanY);
    const offsetX = (width - spanX * scale) / 2;
    const offsetY = (height - spanY * scale) / 2;
    const px = (x: number) => offsetX + (x - bounds.minX) * scale;
    const py = (y: number) => height - offsetY - (y - bounds.minY) * scale;

    // Grid
    const gridStep = spanX > 260 ? 50 : spanX > 120 ? 25 : 10;
    ctx.strokeStyle = "rgba(56, 90, 130, 0.18)";
    ctx.lineWidth = 1;
    ctx.font = "10px 'Consolas', monospace";
    ctx.fillStyle = "rgba(120, 150, 185, 0.5)";
    ctx.textAlign = "left";
    for (let x = Math.ceil(bounds.minX / gridStep) * gridStep; x <= bounds.maxX; x += gridStep) {
      ctx.beginPath();
      ctx.moveTo(px(x), py(bounds.minY));
      ctx.lineTo(px(x), py(bounds.maxY));
      ctx.stroke();
      ctx.fillText(`${x}m`, px(x) + 3, height - 8);
    }
    for (let y = Math.ceil(bounds.minY / gridStep) * gridStep; y <= bounds.maxY; y += gridStep) {
      ctx.beginPath();
      ctx.moveTo(px(bounds.minX), py(y));
      ctx.lineTo(px(bounds.maxX), py(y));
      ctx.stroke();
      ctx.fillText(`${y}m`, 4, py(y) - 3);
    }

    // Map lanes
    if (mapMatches && map) {
      map.lanes.forEach((lane) => {
        if (lane.points.length < 2) return;
        ctx.beginPath();
        lane.points.forEach((point, index) => {
          const x = px(point[0]);
          const y = py(point[1]);
          if (index === 0) ctx.moveTo(x, y);
          else ctx.lineTo(x, y);
        });
        ctx.strokeStyle = "#16243a";
        ctx.lineWidth = Math.max(6, lane.width * scale);
        ctx.lineJoin = "round";
        ctx.lineCap = "round";
        ctx.stroke();
        ctx.strokeStyle = "rgba(74, 118, 168, 0.34)";
        ctx.lineWidth = 1;
        ctx.setLineDash([6, 7]);
        ctx.stroke();
        ctx.setLineDash([]);
      });
      map.crosswalks.forEach((crosswalk) => {
        const [x, y] = crosswalk.center;
        const length = (crosswalk.size?.[0] ?? 4) * scale;
        const width = (crosswalk.size?.[1] ?? 6) * scale;
        ctx.save();
        ctx.translate(px(x), py(y));
        ctx.rotate(-(crosswalk.heading ?? 0));
        ctx.fillStyle = "rgba(200, 220, 250, 0.12)";
        ctx.fillRect(-length / 2, -width / 2, length, width);
        ctx.restore();
      });
      map.signs.forEach((sign) => {
        const [x, y] = sign.position;
        ctx.fillStyle = "#fbbf24";
        ctx.fillRect(px(x) - 3, py(y) - 3, 6, 6);
      });
    }

    // Route ahead
    const routeLine = frame?.route_line ?? [];
    if (routeLine.length > 1) {
      ctx.beginPath();
      routeLine.forEach((point, index) => {
        const x = px(point[0]);
        const y = py(point[1]);
        if (index === 0) ctx.moveTo(x, y);
        else ctx.lineTo(x, y);
      });
      ctx.strokeStyle = "rgba(34, 211, 238, 0.55)";
      ctx.lineWidth = 2;
      ctx.setLineDash([9, 7]);
      ctx.stroke();
      ctx.setLineDash([]);
    }

    // Ego future trajectory
    const egoFuture = frame?.prediction?.ego_future ?? [];
    if (egoFuture.length > 1) {
      ctx.beginPath();
      egoFuture.forEach((point, index) => {
        const x = px(point.x);
        const y = py(point.y);
        if (index === 0) ctx.moveTo(x, y);
        else ctx.lineTo(x, y);
      });
      ctx.strokeStyle = "rgba(34, 211, 238, 0.35)";
      ctx.lineWidth = 2;
      ctx.setLineDash([3, 5]);
      ctx.stroke();
      ctx.setLineDash([]);
    }

    // Signals
    const signalPositions = new Map<string, { x: number; y: number }>();
    if (mapMatches && map) {
      map.traffic_lights.forEach((light) => {
        const lane = map.lanes.find((item) => item.id === light.lanes[0]);
        if (!lane || lane.points.length === 0) return;
        const [x, y] = lane.points[Math.max(0, lane.points.length - 1)];
        signalPositions.set(light.id, { x, y });
      });
    }

    // Actors
    if (frame) {
      frame.actors.forEach((actor) => {
        ctx.save();
        ctx.translate(px(actor.x), py(actor.y));
        ctx.rotate(-actor.heading);
        if (actor.kind === "pedestrian") {
          ctx.beginPath();
          ctx.arc(0, 0, Math.max(3, 0.5 * scale), 0, Math.PI * 2);
          ctx.fillStyle = actor.color ?? "#f472b6";
          ctx.fill();
        } else {
          const length = Math.max(6, actor.length * scale);
          const width = Math.max(4, actor.width * scale);
          ctx.fillStyle = actor.kind === "obstacle" ? "#f87171" : actor.color ?? "#94a3b8";
          ctx.globalAlpha = 0.9;
          ctx.fillRect(-length / 2, -width / 2, length, width);
          ctx.globalAlpha = 1;
          ctx.strokeStyle = "rgba(7, 13, 23, 0.9)";
          ctx.lineWidth = 1;
          ctx.strokeRect(-length / 2, -width / 2, length, width);
        }
        ctx.restore();
      });
    }

    // Signals overlay
    if (frame) {
      frame.signals.forEach((signal) => {
        const position = signalPositions.get(signal.id);
        if (!position) return;
        const color = SIGNAL_COLORS[signal.state.toLowerCase()] ?? "#94a3b8";
        const x = px(position.x);
        const y = py(position.y);
        ctx.beginPath();
        ctx.arc(x, y, 6, 0, Math.PI * 2);
        ctx.fillStyle = color;
        ctx.shadowColor = color;
        ctx.shadowBlur = 10;
        ctx.fill();
        ctx.shadowBlur = 0;
        ctx.strokeStyle = "rgba(220, 240, 255, 0.5)";
        ctx.lineWidth = 1;
        ctx.stroke();
      });
    }

    // Perception tracks
    if (frame) {
      ctx.strokeStyle = "rgba(251, 191, 36, 0.7)";
      ctx.lineWidth = 1;
      frame.perception.tracks.forEach((track) => {
        const x = px(track.x);
        const y = py(track.y);
        ctx.beginPath();
        ctx.arc(x, y, 5, 0, Math.PI * 2);
        ctx.stroke();
        ctx.beginPath();
        ctx.moveTo(x - 7, y);
        ctx.lineTo(x + 7, y);
        ctx.moveTo(x, y - 7);
        ctx.lineTo(x, y + 7);
        ctx.stroke();
      });
    }

    // Predicted conflicts
    if (frame) {
      const actorById = new Map(frame.actors.map((actor) => [actor.id, actor]));
      frame.prediction.conflicts.forEach((conflict) => {
        const actor = actorById.get(conflict.track_id);
        if (!actor) return;
        const x = px(actor.x);
        const y = py(actor.y);
        const radius = 12 + conflict.risk * 16;
        ctx.beginPath();
        ctx.arc(x, y, radius, 0, Math.PI * 2);
        ctx.strokeStyle = conflict.risk >= 0.6 ? "rgba(248, 113, 113, 0.85)" : "rgba(251, 191, 36, 0.7)";
        ctx.lineWidth = 1.5;
        ctx.setLineDash([4, 4]);
        ctx.stroke();
        ctx.setLineDash([]);
        ctx.fillStyle = conflict.risk >= 0.6 ? "#f87171" : "#fbbf24";
        ctx.font = "10px 'Consolas', monospace";
        ctx.textAlign = "center";
        ctx.fillText(`${(conflict.risk * 100).toFixed(0)}%`, x, y - radius - 4);
      });
    }

    // Planned target point
    if (frame?.planning?.target_point && Array.isArray(frame.planning.target_point)) {
      const [tx, ty] = frame.planning.target_point;
      const x = px(tx);
      const y = py(ty);
      ctx.strokeStyle = "rgba(224, 242, 254, 0.8)";
      ctx.lineWidth = 1.4;
      ctx.beginPath();
      ctx.moveTo(x - 6, y);
      ctx.lineTo(x + 6, y);
      ctx.moveTo(x, y - 6);
      ctx.lineTo(x, y + 6);
      ctx.stroke();
    }

    // Ego
    if (frame?.ego) {
      const x = px(frame.ego.x);
      const y = py(frame.ego.y);
      const length = Math.max(10, egoSize.length * scale);
      const width = Math.max(6, egoSize.width * scale);
      ctx.save();
      ctx.translate(x, y);
      ctx.rotate(-frame.ego.heading);
      ctx.shadowColor = "rgba(34, 211, 238, 0.9)";
      ctx.shadowBlur = 16;
      ctx.fillStyle = "#22d3ee";
      ctx.fillRect(-length / 2, -width / 2, length, width);
      ctx.shadowBlur = 0;
      ctx.fillStyle = "#051018";
      ctx.fillRect(length / 2 - length * 0.22, -width / 2 + 1.5, length * 0.16, width - 3);
      ctx.strokeStyle = "#c8f7ff";
      ctx.lineWidth = 1;
      ctx.strokeRect(-length / 2, -width / 2, length, width);
      ctx.restore();
    }

    // Scale bar
    const barMeters = Math.max(5, Math.round((70 / scale) / 5) * 5);
    const barPx = barMeters * scale;
    ctx.strokeStyle = "rgba(180, 210, 240, 0.65)";
    ctx.lineWidth = 1.5;
    ctx.beginPath();
    ctx.moveTo(width - 24 - barPx, height - 22);
    ctx.lineTo(width - 24, height - 22);
    ctx.moveTo(width - 24 - barPx, height - 27);
    ctx.lineTo(width - 24 - barPx, height - 17);
    ctx.moveTo(width - 24, height - 27);
    ctx.lineTo(width - 24, height - 17);
    ctx.stroke();
    ctx.fillStyle = "rgba(180, 210, 240, 0.75)";
    ctx.font = "10px 'Consolas', monospace";
    ctx.textAlign = "right";
    ctx.fillText(`${barMeters} m`, width - 24, height - 30);
  }, [frame, map, size, egoSize, emptyLabel]);

  return (
    <div className="canvas-wrap" ref={wrapRef}>
      <canvas ref={canvasRef} style={{ width: size.width, height: size.height }} aria-label="Simulation world view" />
      {!frame && (
        <div className="canvas-overlay">
          <span>{emptyLabel}</span>
        </div>
      )}
      {frame && (
        <div className="canvas-hud">
          <span className="hud-chip">{frame.map_name}</span>
          <span className="hud-chip hud-time">t = {frame.sim_time.toFixed(1)} s</span>
          <span className="hud-chip">tick {frame.tick}</span>
          <span className={`hud-chip ${frame.safety.emergency_active ? "hud-danger" : ""}`}>
            {frame.safety.emergency_active ? "EMERGENCY" : "NOMINAL"}
          </span>
        </div>
      )}
    </div>
  );
}