import { useEffect, useRef } from "react";
import * as THREE from "three";
import type { MapGeometry } from "../types";
import type { V3SimulationFrame } from "../types_v3";

export type Scene3DMode = "chase" | "top";

interface SceneState {
  frame: V3SimulationFrame | null;
  map: MapGeometry | null;
  mode: Scene3DMode;
}

const ACTOR_COLORS: Record<string, number> = {
  vehicle: 0x38bdf8,
  pedestrian: 0xfbbf24,
  cyclist: 0x34d399,
  obstacle: 0xf87171,
};

const EGO_COLOR = 0x22d3ee;

function actorColor(kind: string): number {
  return ACTOR_COLORS[kind] ?? 0x818cf8;
}

function toScene(x: number, y: number): [number, number] {
  // World +y maps to three -z so the driving direction reads as "forward".
  return [x, -y];
}

export function Scene3D({
  frame,
  map,
  mode = "chase",
  className = "",
}: {
  frame: V3SimulationFrame | null;
  map: MapGeometry | null;
  mode?: Scene3DMode;
  className?: string;
}) {
  const hostRef = useRef<HTMLDivElement | null>(null);
  const stateRef = useRef<SceneState>({ frame, map, mode });
  stateRef.current = { frame, map, mode };

  useEffect(() => {
    const host = hostRef.current;
    if (!host) return;

    const scene = new THREE.Scene();
    scene.background = new THREE.Color(0x0b1220);
    scene.fog = new THREE.Fog(0x0b1220, 90, 260);

    const camera = new THREE.PerspectiveCamera(55, 1, 0.1, 1000);
    camera.position.set(14, 12, 18);

    const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: false });
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    renderer.setSize(host.clientWidth || 640, host.clientHeight || 360, false);
    renderer.domElement.setAttribute("aria-hidden", "true");
    host.appendChild(renderer.domElement);

    const ambient = new THREE.HemisphereLight(0xbfdbfe, 0x0b1220, 1.1);
    scene.add(ambient);
    const sun = new THREE.DirectionalLight(0xffffff, 1.6);
    sun.position.set(40, 70, 25);
    scene.add(sun);

    const ground = new THREE.Mesh(
      new THREE.PlaneGeometry(600, 600),
      new THREE.MeshStandardMaterial({ color: 0x0f172a, roughness: 1, metalness: 0 }),
    );
    ground.rotation.x = -Math.PI / 2;
    ground.position.y = -0.02;
    scene.add(ground);

    const grid = new THREE.GridHelper(600, 120, 0x1e293b, 0x172033);
    scene.add(grid);

    const laneGroup = new THREE.Group();
    scene.add(laneGroup);

    const egoGroup = new THREE.Group();
    scene.add(egoGroup);
    const egoMesh = new THREE.Mesh(
      new THREE.BoxGeometry(4.4, 1.5, 1.9),
      new THREE.MeshStandardMaterial({
        color: EGO_COLOR,
        emissive: 0x0e7490,
        emissiveIntensity: 0.6,
        roughness: 0.4,
      }),
    );
    egoMesh.position.y = 0.75;
    egoGroup.add(egoMesh);
    const egoNose = new THREE.Mesh(
      new THREE.ConeGeometry(0.35, 0.9, 12),
      new THREE.MeshStandardMaterial({ color: 0xe0f2fe, emissive: 0x22d3ee, emissiveIntensity: 0.8 }),
    );
    egoNose.rotation.z = -Math.PI / 2;
    egoNose.position.set(2.6, 0.75, 0);
    egoGroup.add(egoNose);

    const actorGroup = new THREE.Group();
    scene.add(actorGroup);
    const actorMeshes = new Map<string, THREE.Mesh>();

    let lastFrameId = -1;
    let lastMapId: string | null = null;
    const camPos = new THREE.Vector3(14, 12, 18);
    const lookTarget = new THREE.Vector3(0, 0, 0);

    const buildLanes = (geometry: MapGeometry | null) => {
      while (laneGroup.children.length > 0) {
        const child = laneGroup.children.pop() as THREE.Line;
        child.geometry.dispose();
        (child.material as THREE.Material).dispose();
      }
      if (!geometry) return;
      geometry.lanes.forEach((lane, index) => {
        if (lane.points.length < 2) return;
        const vertices: number[] = [];
        lane.points.forEach(([x, y]) => {
          const [sx, sz] = toScene(x, y);
          vertices.push(sx, 0.03, sz);
        });
        const points = new THREE.BufferGeometry();
        points.setAttribute("position", new THREE.Float32BufferAttribute(vertices, 3));
        const material = new THREE.LineBasicMaterial({
          color: index % 2 === 0 ? 0x334155 : 0x1f2937,
        });
        laneGroup.add(new THREE.Line(points, material));
      });
    };

    const updateActors = (current: V3SimulationFrame | null) => {
      const seen = new Set<string>();
      if (current) {
        current.actors.forEach((actor) => {
          seen.add(actor.id);
          const length = actor.length ?? 4;
          const width = actor.width ?? 1.8;
          let mesh = actorMeshes.get(actor.id);
          if (!mesh) {
            mesh = new THREE.Mesh(
              new THREE.BoxGeometry(length, 1.4, width),
              new THREE.MeshStandardMaterial({ color: actorColor(actor.kind), roughness: 0.6 }),
            );
            mesh.userData.size = { length, width };
            actorGroup.add(mesh);
            actorMeshes.set(actor.id, mesh);
          }
          const size = mesh.userData.size as { length: number; width: number };
          if (Math.abs(size.length - length) > 0.05 || Math.abs(size.width - width) > 0.05) {
            mesh.geometry.dispose();
            mesh.geometry = new THREE.BoxGeometry(length, 1.4, width);
            mesh.userData.size = { length, width };
          }
          const [sx, sz] = toScene(actor.x, actor.y);
          mesh.position.set(sx, 0.7, sz);
          mesh.rotation.y = actor.heading;
        });
      }
      actorMeshes.forEach((mesh, id) => {
        if (!seen.has(id)) {
          actorGroup.remove(mesh);
          mesh.geometry.dispose();
          (mesh.material as THREE.Material).dispose();
          actorMeshes.delete(id);
        }
      });
    };

    const resize = () => {
      const width = host.clientWidth || 640;
      const height = host.clientHeight || 360;
      renderer.setSize(width, height, false);
      camera.aspect = width / height;
      camera.updateProjectionMatrix();
    };

    const observer = new ResizeObserver(resize);
    observer.observe(host);

    let raf = 0;
    const animate = () => {
      raf = window.requestAnimationFrame(animate);
      const state = stateRef.current;
      const current = state.frame;

      if (current && current.frame_id !== lastFrameId) {
        lastFrameId = current.frame_id;
        const [sx, sz] = toScene(Number(current.ego.x), Number(current.ego.y));
        egoGroup.position.set(sx, 0, sz);
        egoGroup.rotation.y = Number(current.ego.heading) || 0;
        updateActors(current);
      }
      if (state.map?.id !== lastMapId) {
        lastMapId = state.map?.id ?? null;
        buildLanes(state.map);
      } else if (!state.map && lastMapId !== null) {
        lastMapId = null;
        buildLanes(null);
      }

      const focus = egoGroup.position;
      if (state.mode === "top") {
        camera.up.set(0, 0, -1);
        const goal = new THREE.Vector3(focus.x, 70, focus.z + 0.01);
        camPos.lerp(goal, 0.2);
        camera.position.copy(camPos);
        lookTarget.lerp(new THREE.Vector3(focus.x, 0, focus.z), 0.3);
        camera.lookAt(lookTarget);
      } else {
        camera.up.set(0, 1, 0);
        const heading = Number(state.frame?.ego.heading) || 0;
        const back = 13;
        const goal = new THREE.Vector3(
          focus.x - Math.cos(heading) * back,
          7.5,
          focus.z + Math.sin(heading) * back,
        );
        camPos.lerp(goal, 0.12);
        camera.position.copy(camPos);
        lookTarget.lerp(
          new THREE.Vector3(focus.x + Math.cos(heading) * 3, 1, focus.z - Math.sin(heading) * 3),
          0.3,
        );
        camera.lookAt(lookTarget);
      }

      renderer.render(scene, camera);
    };
    animate();

    return () => {
      window.cancelAnimationFrame(raf);
      observer.disconnect();
      actorMeshes.forEach((mesh) => {
        mesh.geometry.dispose();
        (mesh.material as THREE.Material).dispose();
      });
      actorMeshes.clear();
      laneGroup.children.forEach((child) => {
        const line = child as THREE.Line;
        line.geometry.dispose();
        (line.material as THREE.Material).dispose();
      });
      egoMesh.geometry.dispose();
      (egoMesh.material as THREE.Material).dispose();
      egoNose.geometry.dispose();
      (egoNose.material as THREE.Material).dispose();
      ground.geometry.dispose();
      (ground.material as THREE.Material).dispose();
      renderer.dispose();
      if (renderer.domElement.parentNode === host) host.removeChild(renderer.domElement);
    };
  }, []);

  return <div ref={hostRef} className={`scene3d ${className}`} data-testid="scene3d-host" />;
}