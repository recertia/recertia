// Reconstructed starting version — view-only client (ADR-0012)
// Higher-resolution instrumentation wall (4800x2000) with larger fonts;
// enlarged mesh; anisotropic filtering; higher-res station labels.

import { useEffect, useRef } from "react";
import * as THREE from "three";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";
import { STATIONS } from "./stations";
import { paintWall, WALL_W, WALL_H } from "./paint-wall";

function makeLabelTexture(text: string): THREE.CanvasTexture {
  const canvas = document.createElement("canvas");
  canvas.width = 512;
  canvas.height = 128;
  const ctx = canvas.getContext("2d")!;
  ctx.fillStyle = "#0f172a";
  ctx.fillRect(0, 0, 512, 128);
  ctx.strokeStyle = "#fbbf24";
  ctx.lineWidth = 8;
  ctx.strokeRect(4, 4, 504, 120);
  ctx.fillStyle = "#f8fafc";
  ctx.font = "bold 48px IBM Plex Sans, sans-serif";
  ctx.textAlign = "center";
  ctx.textBaseline = "middle";
  ctx.fillText(text, 256, 64);
  const texture = new THREE.CanvasTexture(canvas);
  texture.colorSpace = THREE.SRGBColorSpace;
  texture.anisotropy = 8;
  return texture;
}

export function FactoryCanvas() {
  const mount = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!mount.current) return;

    const scene = new THREE.Scene();
    scene.background = new THREE.Color(0x0b1220);
    scene.fog = new THREE.Fog(0x0b1220, 40, 80);

    const camera = new THREE.PerspectiveCamera(45, 1, 0.1, 200);
    // Starting camera — zoomed all the way out
    camera.position.set(0, 28, 36);

    const renderer = new THREE.WebGLRenderer({ antialias: true });
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    mount.current.appendChild(renderer.domElement);

    const controls = new OrbitControls(camera, renderer.domElement);
    controls.target.set(0, 3, -1.5);
    controls.minDistance = 8;
    controls.maxDistance = 60;
    controls.update();

    // Floor
    const floor = new THREE.Mesh(
      new THREE.PlaneGeometry(40, 20),
      new THREE.MeshStandardMaterial({ color: 0x1e293b, roughness: 0.9 })
    );
    floor.rotation.x = -Math.PI / 2;
    floor.receiveShadow = true;
    scene.add(floor);

    // Back wall / instrumentation board — higher resolution, max size
    const canvas = document.createElement("canvas");
    canvas.width = WALL_W;
    canvas.height = WALL_H;
    const ctx = canvas.getContext("2d")!;
    paintWall(ctx, STATIONS);

    const texture = new THREE.CanvasTexture(canvas);
    texture.colorSpace = THREE.SRGBColorSpace;
    texture.anisotropy = renderer.capabilities.getMaxAnisotropy();
    texture.minFilter = THREE.LinearFilter;
    texture.magFilter = THREE.LinearFilter;

    const wall = new THREE.Mesh(
      new THREE.PlaneGeometry(42, 17.5),
      new THREE.MeshBasicMaterial({ map: texture })
    );
    // Raised and sized to dominate the upper view when camera is zoomed out
    wall.position.set(0.2, 13.2, -5.6);
    wall.rotation.x = -0.03;
    scene.add(wall);

    // Simple station placeholders (main line) with higher-res labels
    STATIONS.forEach((s, i) => {
      const g = new THREE.Group();
      const body = new THREE.Mesh(
        new THREE.BoxGeometry(1.6, 1.2, 1.2),
        new THREE.MeshStandardMaterial({ color: 0x334155 })
      );
      g.add(body);
      const lamp = new THREE.Mesh(
        new THREE.SphereGeometry(0.15),
        new THREE.MeshStandardMaterial({
          color: s.health === "escalate" ? 0xef4444 : s.health === "watch" ? 0xf59e0b : 0x22c55e,
          emissive: s.health === "escalate" ? 0xef4444 : s.health === "watch" ? 0xf59e0b : 0x22c55e,
          emissiveIntensity: 0.6,
        })
      );
      lamp.position.y = 0.9;
      g.add(lamp);

      // Higher-res label above the box
      const labelTex = makeLabelTexture(s.id);
      const label = new THREE.Mesh(
        new THREE.PlaneGeometry(2.0, 0.5),
        new THREE.MeshBasicMaterial({ map: labelTex, transparent: true })
      );
      label.position.y = 1.65;
      g.add(label);

      g.position.set(-14.4 + i * 2.2, 0.6, 0);
      scene.add(g);
    });

    // Lights
    scene.add(new THREE.AmbientLight(0xffffff, 0.4));
    const dir = new THREE.DirectionalLight(0xffffff, 0.8);
    dir.position.set(10, 20, 10);
    scene.add(dir);

    const onResize = () => {
      if (!mount.current) return;
      const w = mount.current.clientWidth;
      const h = mount.current.clientHeight;
      camera.aspect = w / h;
      camera.updateProjectionMatrix();
      renderer.setSize(w, h);
    };
    onResize();
    window.addEventListener("resize", onResize);

    let raf = 0;
    const tick = () => {
      controls.update();
      renderer.render(scene, camera);
      raf = requestAnimationFrame(tick);
    };
    tick();

    return () => {
      cancelAnimationFrame(raf);
      window.removeEventListener("resize", onResize);
      renderer.dispose();
      mount.current?.removeChild(renderer.domElement);
    };
  }, []);

  return <div ref={mount} style={{ width: "100%", height: "100%", minHeight: 640 }} />;
}
