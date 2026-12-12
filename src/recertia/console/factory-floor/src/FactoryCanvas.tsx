// Reconstructed starting version — view-only client (ADR-0012)
// Higher-res canvas (5120x2048) for board graphics + CSS2DRenderer for crisp text overlays.
// Factory floor lowered so it sits lower on screen.

import { useEffect, useRef } from "react";
import * as THREE from "three";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";
import { CSS2DRenderer, CSS2DObject } from "three/examples/jsm/renderers/CSS2DRenderer.js";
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
    camera.position.set(0, 22, 38); // slightly lower camera to drop the floor on screen

    const renderer = new THREE.WebGLRenderer({ antialias: true });
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    mount.current.appendChild(renderer.domElement);

    const cssRenderer = new CSS2DRenderer();
    cssRenderer.setSize(mount.current.clientWidth, mount.current.clientHeight);
    cssRenderer.domElement.style.position = "absolute";
    cssRenderer.domElement.style.top = "0";
    cssRenderer.domElement.style.pointerEvents = "none";
    mount.current.appendChild(cssRenderer.domElement);

    const controls = new OrbitControls(camera, renderer.domElement);
    controls.target.set(0, 0, -2); // lower target so floor sits lower
    controls.minDistance = 8;
    controls.maxDistance = 60;
    controls.update();

    // Floor — lowered
    const floor = new THREE.Mesh(
      new THREE.PlaneGeometry(48, 24),
      new THREE.MeshStandardMaterial({ color: 0x1e293b, roughness: 0.9 })
    );
    floor.rotation.x = -Math.PI / 2;
    floor.position.y = -2;
    floor.receiveShadow = true;
    scene.add(floor);

    // Back wall graphics (canvas texture, no text)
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
      new THREE.PlaneGeometry(44, 17.6),
      new THREE.MeshBasicMaterial({ map: texture })
    );
    wall.position.set(0.2, 10.5, -6.2);
    wall.rotation.x = -0.02;
    scene.add(wall);

    // CSS2D overlays for crisp large text on the wall
    const titleDiv = document.createElement("div");
    titleDiv.textContent = "Instrumentation";
    titleDiv.style.fontSize = "48px";
    titleDiv.style.fontWeight = "700";
    titleDiv.style.color = "#f8fafc";
    titleDiv.style.fontFamily = "system-ui, sans-serif";
    titleDiv.style.textShadow = "0 2px 8px rgba(0,0,0,0.6)";
    const titleLabel = new CSS2DObject(titleDiv);
    titleLabel.position.set(0, 16.5, -6.1);
    scene.add(titleLabel);

    const subDiv = document.createElement("div");
    subDiv.textContent = "BACK WALL · SAMPLE · CARDS DO NOT MOVE";
    subDiv.style.fontSize = "18px";
    subDiv.style.color = "#94a3b8";
    subDiv.style.fontFamily = "system-ui, sans-serif";
    const subLabel = new CSS2DObject(subDiv);
    subLabel.position.set(0, 15.2, -6.1);
    scene.add(subLabel);

    const summaryDiv = document.createElement("div");
    summaryDiv.textContent = "Escalate 2   Watch 4   Ok 9   ·   soak 2/4   ·   canaries held";
    summaryDiv.style.fontSize = "22px";
    summaryDiv.style.color = "#f8fafc";
    summaryDiv.style.fontFamily = "system-ui, sans-serif";
    summaryDiv.style.background = "rgba(30,41,59,0.85)";
    summaryDiv.style.padding = "8px 16px";
    summaryDiv.style.borderRadius = "6px";
    const summaryLabel = new CSS2DObject(summaryDiv);
    summaryLabel.position.set(0, 13.4, -6.0);
    scene.add(summaryLabel);

    // Card labels via CSS2D (positioned roughly over the cards)
    STATIONS.forEach((s, i) => {
      const col = i % 5;
      const row = Math.floor(i / 5);
      const x = -16 + col * 8.0;
      const y = 8.2 - row * 3.2;
      const cardDiv = document.createElement("div");
      cardDiv.innerHTML = `<div style="font-weight:700;font-size:22px;color:${s.health === "escalate" ? "#ef4444" : s.health === "watch" ? "#f59e0b" : "#22c55e"}">${s.id}</div><div style="font-size:14px;color:#cbd5e1;margin-top:4px">${s.metrics.failureClass}</div>`;
      cardDiv.style.fontFamily = "system-ui, sans-serif";
      cardDiv.style.background = "rgba(15,23,42,0.75)";
      cardDiv.style.padding = "6px 10px";
      cardDiv.style.borderRadius = "4px";
      cardDiv.style.textAlign = "left";
      cardDiv.style.minWidth = "140px";
      const cardLabel = new CSS2DObject(cardDiv);
      cardLabel.position.set(x, y, -5.9);
      scene.add(cardLabel);
    });

    // Station boxes (lowered with the floor) with labels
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

      const labelTex = makeLabelTexture(s.id);
      const label = new THREE.Mesh(
        new THREE.PlaneGeometry(2.0, 0.5),
        new THREE.MeshBasicMaterial({ map: labelTex, transparent: true })
      );
      label.position.y = 1.65;
      g.add(label);

      g.position.set(-14.4 + i * 2.2, -1.4, 0); // lowered with floor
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
      cssRenderer.setSize(w, h);
    };
    onResize();
    window.addEventListener("resize", onResize);

    let raf = 0;
    const tick = () => {
      controls.update();
      renderer.render(scene, camera);
      cssRenderer.render(scene, camera);
      raf = requestAnimationFrame(tick);
    };
    tick();

    return () => {
      cancelAnimationFrame(raf);
      window.removeEventListener("resize", onResize);
      renderer.dispose();
      mount.current?.removeChild(renderer.domElement);
      mount.current?.removeChild(cssRenderer.domElement);
    };
  }, []);

  return <div ref={mount} style={{ width: "100%", height: "100%", minHeight: 640, position: "relative" }} />;
}
