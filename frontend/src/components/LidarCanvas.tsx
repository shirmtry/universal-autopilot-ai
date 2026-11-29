import { useEffect, useRef } from "react";
import type { V3Cluster, V3Track } from "../types_v3";

const GROUND_Z = -1.4;

export function LidarCanvas({
  points,
  clusters,
  tracks,
  rangeM = 80,
  className = "",
}: {
  points: number[][];
  clusters: V3Cluster[];
  tracks: V3Track[];
  rangeM?: number;
  className?: string;
}) {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const wrapRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    const canvas = canvasRef.current;
    const wrap = wrapRef.current;
    if (!canvas || !wrap) return;

    const draw = () => {
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      const width = wrap.clientWidth || 520;
      const height = wrap.clientHeight || 360;
      canvas.width = Math.floor(width * dpr);
      canvas.height = Math.floor(height * dpr);
      canvas.style.width = `${width}px`;
      canvas.style.height = `${height}px`;
      const ctx = canvas.getContext("2d");
      if (!ctx) return;
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      ctx.clearRect(0, 0, width, height);

      const cx = width / 2;
      const cy = height - 26;
      const scale = Math.min(width, height) / (rangeM * 1.15);

      ctx.fillStyle = "#0b1220";
      ctx.fillRect(0, 0, width, height);

      // Range rings and forward axis.
      ctx.strokeStyle = "#1e293b";
      ctx.lineWidth = 1;
      for (let ring = 20; ring <= rangeM; ring += 20) {
        ctx.beginPath();
        ctx.arc(cx, cy, ring * scale, 0, Math.PI * 2);
        ctx.stroke();
      }
      ctx.strokeStyle = "#334155";
      ctx.beginPath();
      ctx.moveTo(cx, cy);
      ctx.lineTo(cx, cy - rangeM * scale);
      ctx.stroke();

      // Scene points (ego frame: x forward, y left).
      points.forEach((point) => {
        const [x, y, z] = point;
        const ground = Number(z) <= GROUND_Z;
        const px = cx - Number(y) * scale;
        const py = cy - Number(x) * scale;
        ctx.fillStyle = ground ? "rgba(100, 116, 139, 0.35)" : "rgba(34, 211, 238, 0.9)";
        ctx.fillRect(px, py, ground ? 1.5 : 2.2, ground ? 1.5 : 2.2);
      });

      clusters.forEach((cluster) => {
        const px = cx - cluster.y * scale;
        const py = cy - cluster.x * scale;
        ctx.strokeStyle = "#fbbf24";
        ctx.lineWidth = 1.4;
        const radius = Math.max(6, Math.max(cluster.extent[0], cluster.extent[1]) * scale * 0.5);
        ctx.beginPath();
        ctx.arc(px, py, radius, 0, Math.PI * 2);
        ctx.stroke();
        ctx.fillStyle = "#fde68a";
        ctx.font = "10px ui-monospace, monospace";
        ctx.fillText(cluster.label, px + radius + 3, py - 2);
      });

      tracks.forEach((track) => {
        const px = cx - track.y * scale;
        const py = cy - track.x * scale;
        ctx.fillStyle = "#818cf8";
        ctx.fillRect(px - 3, py - 3, 6, 6);
        ctx.strokeStyle = "rgba(129, 140, 248, 0.5)";
        ctx.beginPath();
        ctx.moveTo(px, py);
        ctx.lineTo(px - track.vy * 4, py - track.vx * 4);
        ctx.stroke();
      });

      // Ego marker.
      ctx.fillStyle = "#22d3ee";
      ctx.beginPath();
      ctx.moveTo(cx, cy - 8);
      ctx.lineTo(cx - 5, cy + 4);
      ctx.lineTo(cx + 5, cy + 4);
      ctx.closePath();
      ctx.fill();

      ctx.fillStyle = "#64748b";
      ctx.font = "10px ui-monospace, monospace";
      ctx.fillText(`${rangeM} m`, cx + 6, 16);
      ctx.fillText("forward", cx + 6, cy - rangeM * scale + 4);
    };

    draw();
    const observer = new ResizeObserver(draw);
    observer.observe(wrap);
    return () => observer.disconnect();
  }, [points, clusters, tracks, rangeM]);

  return (
    <div ref={wrapRef} className={`lidar-canvas ${className}`}>
      <canvas ref={canvasRef} aria-label="LiDAR point cloud, ego frame" role="img" />
    </div>
  );
}