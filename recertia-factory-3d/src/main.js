import * as THREE from 'three';
import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js';
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js';
import { CSS2DRenderer, CSS2DObject } from 'three/examples/jsm/renderers/CSS2DRenderer.js';

const container = document.getElementById('app');
const scene = new THREE.Scene();
scene.background = new THREE.Color(0x181c28);
scene.fog = new THREE.Fog(0x181c28, 38, 78);

const camera = new THREE.PerspectiveCamera(44, window.innerWidth / window.innerHeight, 0.1, 1000);
camera.position.set(20, 12, 24);

const renderer = new THREE.WebGLRenderer({ antialias: true });
renderer.setSize(window.innerWidth, window.innerHeight);
renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
renderer.shadowMap.enabled = true;
container.appendChild(renderer.domElement);

const labelRenderer = new CSS2DRenderer();
labelRenderer.setSize(window.innerWidth, window.innerHeight);
labelRenderer.domElement.style.position = 'absolute';
labelRenderer.domElement.style.top = '0px';
labelRenderer.domElement.style.pointerEvents = 'none';
container.appendChild(labelRenderer.domElement);

const controls = new OrbitControls(camera, renderer.domElement);
controls.enableDamping = true;
controls.maxPolarAngle = Math.PI / 2.03;
controls.minDistance = 9;
controls.maxDistance = 48;

scene.add(new THREE.AmbientLight(0xd8e0f0, 0.75));
const key = new THREE.DirectionalLight(0xffffff, 1.5);
key.position.set(18, 22, 12);
key.castShadow = true;
scene.add(key);
const fill = new THREE.DirectionalLight(0x98b0d0, 0.55);
fill.position.set(-10, 10, -2);
scene.add(fill);

const floor = new THREE.Mesh(
  new THREE.PlaneGeometry(56, 36),
  new THREE.MeshStandardMaterial({ color: 0x2a3142, roughness: 0.88 })
);
floor.rotation.x = -Math.PI / 2;
floor.receiveShadow = true;
scene.add(floor);

const pathStrip = new THREE.Mesh(
  new THREE.PlaneGeometry(40, 2.6),
  new THREE.MeshStandardMaterial({ color: 0x3a4a64, roughness: 0.65, metalness: 0.1, emissive: 0x1a2a40, emissiveIntensity: 0.15 })
);
pathStrip.rotation.x = -Math.PI / 2;
pathStrip.position.y = 0.015;
scene.add(pathStrip);

const loader = new GLTFLoader();
const clickables = [];
const animated = [];
let hoveredMesh = null;

const loadingDiv = document.createElement('div');
loadingDiv.style.cssText = `
  position: fixed; top: 50%; left: 50%; transform: translate(-50%, -50%);
  color: #f0f4fa; font-family: system-ui, sans-serif; font-size: 16px;
  background: rgba(32,38,52,0.88); padding: 12px 20px; border-radius: 8px;
  z-index: 50;
`;
loadingDiv.textContent = 'Loading factory…';
document.body.appendChild(loadingDiv);

function createLabel(text, position, isPlaneTitle = false) {
  const div = document.createElement('div');
  div.textContent = text;
  div.style.cssText = `
    color: ${isPlaneTitle ? '#c0d0e8' : '#f8fafc'};
    font-family: system-ui, -apple-system, sans-serif;
    font-size: ${isPlaneTitle ? '15px' : '13px'};
    font-weight: 600;
    background: rgba(32,38,52,0.84);
    padding: 3px 10px;
    border-radius: 5px;
    border: 1px solid ${isPlaneTitle ? '#5a6a84' : '#6a7a94'};
    white-space: nowrap;
    pointer-events: none;
    text-shadow: 0 1px 2px rgba(0,0,0,0.4);
  `;
  const label = new CSS2DObject(div);
  label.position.set(position[0], position[1], position[2]);
  scene.add(label);
  return label;
}

function loadModel(file, pos = [0, 0, 0], scale = 1, rotY = 0) {
  return new Promise((resolve) => {
    loader.load(
      `/models/${file}`,
      (gltf) => {
        const obj = gltf.scene;
        obj.position.set(pos[0], pos[1], pos[2]);
        obj.scale.setScalar(scale);
        obj.rotation.y = rotY;
        obj.traverse(c => {
          if (c.isMesh) {
            c.castShadow = true;
            c.receiveShadow = true;
            if (c.material && c.material.emissive) {
              c.material.emissiveIntensity = 0.06;
            }
          }
        });
        scene.add(obj);
        resolve(obj);
      },
      undefined,
      (err) => {
        console.warn('Failed to load', file, err);
        resolve(null);
      }
    );
  });
}

const execStations = [
  { name: 'intake', x: -16 },
  { name: 'retrieve', x: -12 },
  { name: 'plan', x: -8 },
  { name: 'solve', x: -4 },
  { name: 'validate', x: 0 },
  { name: 'distill', x: 4 },
  { name: 'review', x: 8 },
  { name: 'store', x: 12 },
  { name: 'finalize', x: 16 }
];

async function buildLayers() {
  try {
    for (let i = 0; i < execStations.length - 1; i++) {
      const mid = (execStations[i].x + execStations[i + 1].x) / 2;
      await loadModel('conveyor-long.glb', [mid, 0, 0], 1.08);
    }

    for (const s of execStations) {
      const machine = await loadModel('machine.glb', [s.x, 0, 0], 1.4);
      if (machine) {
        machine.userData = { name: s.name, plane: 'execution' };
        clickables.push(machine);
      }
      const arm = await loadModel(Math.random() > 0.5 ? 'robot-arm-a.glb' : 'robot-arm-b.glb', [s.x + 1.1, 0, 1.3], 1.2);
      if (arm) animated.push({ obj: arm, type: 'arm', speed: 0.32 });
      createLabel(s.name, [s.x, 3.5, 0]);
      await loadModel('screen-panel-wide.glb', [s.x, 2.6, -0.25], 0.85);
    }

    await loadModel('conveyor-junction-t.glb', [-1, 0, 1.8], 1.12);
    await loadModel('hopper-square.glb', [-1, 0, 4.8], 1.35);
    createLabel('classify_failure', [-1, 2.9, 4.8]);
    await loadModel('piston-square.glb', [2.5, 0, 4.8], 1.25);
    createLabel('evolve', [2.5, 2.9, 4.8]);
    await loadModel('structure-yellow-medium.glb', [5.5, 0, 4.8], 1.55);
    createLabel('record_dead_end', [5.5, 3.2, 4.8]);
    await loadModel('warning-orange.glb', [5.5, 1.9, 5.5], 1.05);

    // Yellow safety + windows pulled into primary view
    await loadModel('structure-yellow-high.glb', [-9, 0, 3.2], 1.7);
    await loadModel('structure-yellow-medium.glb', [5, 0, 3.6], 1.8);
    await loadModel('structure-yellow-tall.glb', [11, 0, -1.8], 1.6);
    await loadModel('structure-yellow-short.glb', [-5, 0, 3.4], 1.6);
    await loadModel('structure-window-wide.glb', [7.5, 0, 3.4], 1.5);
    await loadModel('structure-window.glb', [10, 0, -2.5], 1.3);

    for (let i = 0; i < 3; i++) {
      const box = await loadModel('box-small.glb', [-14 + i * 3.5, 0.72, 0], 0.95);
      if (box) {
        box.userData.offset = i * 0.28;
        animated.push({ obj: box, type: 'workpiece', speed: 0.15 });
      }
    }

    const memZ = -5.8;
    await loadModel('structure-yellow-medium.glb', [-6, 0, memZ], 1.25);
    await loadModel('screen-hanging-wide.glb', [-1, 2.7, memZ], 1.05);
    await loadModel('pipe-large-long.glb', [3.5, 0.65, memZ], 1.15, Math.PI / 2);
    await loadModel('structure-window.glb', [7, 0, memZ], 1.2);
    createLabel('Memory Plane', [1, 4.4, memZ], true);
    const memCog = await loadModel('cog-c.glb', [-3.5, 1.25, memZ - 0.3], 1.15);
    if (memCog) animated.push({ obj: memCog, type: 'cog', speed: 0.14 });

    const impZ = -10;
    await loadModel('crane.glb', [4, 0, impZ], 1.2);
    await loadModel('catwalk-straight.glb', [-3, 0, impZ], 1.25);
    await loadModel('structure-yellow-tall.glb', [8.5, 0, impZ], 1.25);
    createLabel('Improvement Plane', [2.5, 5.2, impZ], true);
    const impCog = await loadModel('cog-e.glb', [1.5, 1.55, impZ], 1.05);
    if (impCog) animated.push({ obj: impCog, type: 'cog', speed: -0.12 });

    console.log('Factory loaded. Clickable stations:', clickables.length);
  } catch (e) {
    console.error('Build error', e);
  } finally {
    loadingDiv.remove();
  }
}

buildLayers();

let time = 0;
function updateMotion() {
  time += 0.016;
  animated.forEach(item => {
    if (!item.obj) return;
    if (item.type === 'workpiece') {
      const p = (Math.sin(time * item.speed + (item.obj.userData.offset || 0)) + 1) / 2;
      item.obj.position.x = -14 + p * 32;
      item.obj.position.y = 0.72 + Math.sin(time * 1.4) * 0.02;
    } else if (item.type === 'arm') {
      item.obj.rotation.y = Math.sin(time * item.speed) * 0.55;
    } else if (item.type === 'cog') {
      item.obj.rotation.y += item.speed * 0.01;
    }
  });
}

const panel = document.createElement('div');
panel.style.cssText = `
  position: fixed; top: 16px; right: 16px; width: 330px;
  background: rgba(32,38,52,0.97); color: #f0f4fa;
  border: 1px solid #5a6578; border-radius: 12px; padding: 0;
  font-family: system-ui, -apple-system, sans-serif; font-size: 14px;
  display: none; z-index: 40; backdrop-filter: blur(10px);
  box-shadow: 0 8px 24px rgba(0,0,0,0.28);
`;
document.body.appendChild(panel);

const raycaster = new THREE.Raycaster();
const mouse = new THREE.Vector2();

function setHover(obj) {
  if (hoveredMesh && hoveredMesh !== obj) {
    hoveredMesh.traverse(c => {
      if (c.isMesh && c.material && c.material.emissive) {
        c.material.emissiveIntensity = 0.06;
      }
    });
  }
  hoveredMesh = obj;
  if (obj) {
    obj.traverse(c => {
      if (c.isMesh && c.material && c.material.emissive) {
        c.material.emissiveIntensity = 0.45;
      }
    });
  }
  renderer.domElement.style.cursor = obj ? 'pointer' : 'grab';
}

renderer.domElement.addEventListener('pointermove', (e) => {
  mouse.x = (e.clientX / window.innerWidth) * 2 - 1;
  mouse.y = -(e.clientY / window.innerHeight) * 2 + 1;
  raycaster.setFromCamera(mouse, camera);
  const hits = raycaster.intersectObjects(clickables, true);
  if (hits.length) {
    let target = hits[0].object;
    while (target && !clickables.includes(target)) {
      target = target.parent;
    }
    setHover(target);
  } else {
    setHover(null);
  }
});

renderer.domElement.addEventListener('click', (e) => {
  mouse.x = (e.clientX / window.innerWidth) * 2 - 1;
  mouse.y = -(e.clientY / window.innerHeight) * 2 + 1;
  raycaster.setFromCamera(mouse, camera);
  const hits = raycaster.intersectObjects(clickables, true);
  if (hits.length) {
    let data = hits[0].object.userData;
    let p = hits[0].object.parent;
    while (p && !data.name) { data = p.userData; p = p.parent; }
    panel.style.display = 'block';
    panel.innerHTML = `
      <div style="height:4px;background:#4d9fff;border-radius:12px 12px 0 0;"></div>
      <div style="padding:16px;">
        <div style="font-size:17px;font-weight:600;">${data.name}</div>
        <div style="color:#b0c0d8;font-size:13px;margin:2px 0 12px;">Execution plane</div>
        <div style="font-size:13px;line-height:1.55;color:#e0e8f4;">
          <strong>Soak gate</strong> — counted weeks / tabletop<br>
          <strong>Causal lift</strong> — incremental vs control<br>
          <strong>Canary</strong> — recent pass rate<br>
          <strong>FailureClass</strong> — taxonomy + escalate<br>
          <strong>Activity / Cost</strong> — tokens, latency, spend<br>
          <strong>Library health</strong> — skill / fact status
        </div>
        <div style="margin-top:12px;font-size:12px;color:#98a8c0;">Client of headless core (ADR-0012)</div>
      </div>
    `;
  } else {
    panel.style.display = 'none';
  }
});

function animate() {
  requestAnimationFrame(animate);
  updateMotion();
  controls.update();
  renderer.render(scene, camera);
  labelRenderer.render(scene, camera);
}
animate();

window.addEventListener('resize', () => {
  camera.aspect = window.innerWidth / window.innerHeight;
  camera.updateProjectionMatrix();
  renderer.setSize(window.innerWidth, window.innerHeight);
  labelRenderer.setSize(window.innerWidth, window.innerHeight);
});