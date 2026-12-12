// View-only client (ADR-0012)
// High-res canvas background (5120x2048) with all wall text painted on the texture
// so labels are pixel-aligned with card graphics. Floor lowered in the viewport.

import { useEffect, useRef } from "react";
import * as THREE from "three";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";
import { CSS2DRenderer, CSS2DObject } from "three/examples/jsm/renderers/CSS2DRenderer.js";
import { STATIONS } from "./stations";
import { paintWall, WALL_W, WALL_H } from "./paint-wall";

export function FactoryCanvas() {
  const mount = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!mount.current) return;

    const scene = new THREE.Scene();
    scene.background = new THREE.Color(0x0b1220);
    scene.fog = new THREE.Fog(0x0b1220, 55, 120);

    // Camera lowered and aimed so the floor sits lower in the viewport
    const camera = new THREE.PerspectiveCamera(42, 1, 0.1, 300);
    camera.position.set(0, 14, 52);

    const renderer = new THREE.WebGLRenderer({ antialias: true, powerPreference: "high-performance" });
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    mount.current.appendChild(renderer.domElement);

    const labelRenderer = new CSS2DRenderer();
    labelRenderer.domElement.style.position = "absolute";
    labelRenderer.domElement.style.top = "0";
    labelRenderer.domElement.style.pointerEvents = "none";
    mount.current.appendChild(labelRenderer.domElement);

    const controls = new OrbitControls(camera, renderer.domElement);
    controls.target.set(0, 0.5, -4);
    controls.minDistance = 14;
    controls.maxDistance = 100;
    controls.update();

    // Floor
    const floor = new THREE.Mesh(
      new THREE.PlaneGeometry(60, 30),
      new THREE.MeshStandardMaterial({ color: 0x1e293b, roughness: 0.9 })
    );
    floor.rotation.x = -Math.PI / 2;
    floor.receiveShadow = true;
    scene.add(floor);

    // High-res canvas as wall background (graphics + all text)
    const canvas = document.createElement("canvas");
    canvas.width = WALL_W;
    canvas.height = WALL_H;
    const ctx = canvas.getContext("2d")!;
    paintWall(ctx, STATIONS);
    const texture = new THREE.CanvasTexture(canvas);
    texture.colorSpace = THREE.SRGBColorSpace;
    texture.needsUpdate = true;
    texture.anisotropy = Math.min(16, renderer.capabilities.getMaxAnisotropy());

    const wallW = 44;
    const wallH = 17.6;
    const wall = new THREE.Mesh(
      new THREE.PlaneGeometry(wallW, wallH),
      new THREE.MeshBasicMaterial({ map: texture })
    );
    // Lowered so the floor appears lower in the frame
    wall.position.set(0.5, 7.5, -7.5);
    wall.rotation.x = -0.01;
    scene.add(wall);

    // Floor station boxes with CSS2D labels (these are not on the wall)
    STATIONS.forEach((s, i) => {
      const g = new THREE.Group();
      const body = new THREE.Mesh(
        new THREE.BoxGeometry(1.9, 1.35, 1.35),
        new THREE.MeshStandardMaterial({ color: 0x334155 })
      );
      g.add(body);

      const lamp = new THREE.Mesh(
        new THREE.SphereGeometry(0.17),
        new THREE.MeshStandardMaterial({
          color: s.health === "escalate" ? 0xef4444 : s.health === "watch" ? 0xf59e0b : 0x22c55e,
          emissive: s.health === "escalate" ? 0xef4444 : s.health === "watch" ? 0xf59e0b : 0x22c55e,
          emissiveIntensity: 0.7,
        })
      );
      lamp.position.y = 1.0;
      g.add(lamp);

      const labelDiv = document.createElement("div");
      labelDiv.textContent = s.id;
      labelDiv.style.cssText = `
        color: #f8fafc;
        font-family: system-ui, sans-serif;
        font-size: 14px;
        font-weight: 700;
        background: rgba(15, 23, 42, 0.92);
        padding: 4px 10px;
        border-radius: 4px;
        border: 1px solid ${s.health === "escalate" ? "#ef4444" : s.health === "watch" ? "#f59e0b" : "#22c55e"};
        white-space: nowrap;
        pointer-events: none;
        text-transform: uppercase;
        letter-spacing: 0.03em;
      `;
      const label = new CSS2DObject(labelDiv);
      label.position.set(0, 1.6, 0);
      g.add(label);

      g.position.set(-17.5 + i * 2.35, 0.68, 0);
      scene.add(g);
    });

    scene.add(new THREE.AmbientLight(0xffffff, 0.5));
    const dir = new THREE.DirectionalLight(0xffffff, 0.9);
    dir.position.set(14, 26, 14);
    scene.add(dir);

    const onResize = () => {
      if (!mount.current) return;
      const w = mount.current.clientWidth;
      const h = mount.current.clientHeight;
      camera.aspect = w / h;
      camera.updateProjectionMatrix();
      renderer.setSize(w, h);
      labelRenderer.setSize(w, h);
    };
    onResize();
    window.addEventListener("resize", onResize);

    let raf = 0;
    const tick = () => {
      controls.update();
      renderer.render(scene, camera);
      labelRenderer.render(scene, camera);
      raf = requestAnimationFrame(tick);
    };
    tick();

    return () => {
      cancelAnimationFrame(raf);
      window.removeEventListener("resize", onResize);
      renderer.dispose();
      texture.dispose();
      if (mount.current) {
        mount.current.removeChild(renderer.domElement);
        mount.current.removeChild(labelRenderer.domElement);
      }
    };
  }, []);

  return <div ref={mount} style={{ width: "100%", height: "100%", minHeight: 640, position: "relative" }} />;
}
