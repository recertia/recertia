// Reconstructed starting version — view-only client (ADR-0012)
// Camera starts zoomed all the way out. Board raised so it sits under the Factory floor title.

import { useEffect, useRef } from "react";
import * as THREE from "three";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";
import { STATIONS } from "./stations";
import { paintWall, WALL_W, WALL_H, wallHits } from "./paint-wall";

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

    // Back wall / instrumentation board (CanvasTexture)
    const canvas = document.createElement("canvas");
    canvas.width = WALL_W;
    canvas.height = WALL_H;
    const ctx = canvas.getContext("2d")!;
    paintWall(ctx, STATIONS);

    const texture = new THREE.CanvasTexture(canvas);
    texture.colorSpace = THREE.SRGBColorSpace;

    const wall = new THREE.Mesh(
      new THREE.PlaneGeometry(22, 7.9),
      new THREE.MeshBasicMaterial({ map: texture })
    );
    // Raised so it sits under the Factory floor title when camera is zoomed out
    wall.position.set(0.4, 11.5, -5.8);
    wall.rotation.x = -0.06;
    scene.add(wall);

    // Simple station placeholders (main line)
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
