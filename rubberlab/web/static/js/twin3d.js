/**
 * RUBBERLAB — 4-Station Interactive Three.js 3D Digital Twin (Slice 4: P4-3D-Twin)
 * 100% Offline Vendored Three.js v0.170.0 ESM. Single WebGLRenderer owner + Canvas2D fallback.
 */
import * as THREE from "../vendor/three/three.module.min.js";
import { OrbitControls } from "../vendor/three/OrbitControls.js";

export const FAMILY_PALETTE = {
  EPDM: 0x38bdf8,
  SBR: 0x818cf8,
  RECYCLED_RUBBER: 0x10b981,
  PU_BINDER: 0xf59e0b,
  TPU: 0xec4899,
  PIGMENT: 0xf43f5e,
  FILLER: 0x94a3b8,
  CATALYST: 0xa855f7,
  ADDITIVE: 0x14b8a6,
};

const CAMERA_PRESETS = {
  overview: { pos: [5.4, 3.6, 6.2], target: [0, 0.2, 0] },
  mixer: { pos: [4.8, 3.1, 5.4], target: [0, 0.2, 0] },
  cutaway: { pos: [0.3, 1.4, 5.6], target: [0, 0.2, 0] },
  coating: { pos: [0.0, 1.8, 4.4], target: [0, 0.1, 0] },
  microscope: { pos: [0.0, 1.2, 3.2], target: [0, 0.1, 0] },
  press: { pos: [4.9, 2.7, 5.6], target: [0, 0.3, 0] },
  thermal: { pos: [0.2, 1.2, 5.2], target: [0, 0.2, 0] },
  specimen: { pos: [3.8, 2.6, 4.2], target: [0, 0.1, 0] },
};

const THERMAL_VERT = `
  varying vec3 vLocalPos;
  varying vec3 vNormal;
  void main() {
    vLocalPos = position;
    vNormal = normalize(normalMatrix * normal);
    gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
  }
`;

const THERMAL_FRAG = `
  uniform float uTempSurface;
  uniform float uTempCore;
  uniform float uHalfHeight;
  uniform float uCutX;
  varying vec3 vLocalPos;
  varying vec3 vNormal;

  vec3 tempColor(float tC) {
    float n = clamp((tC - 15.0) / 145.0, 0.0, 1.0);
    vec3 cold = vec3(0.14, 0.54, 0.92);
    vec3 mid  = vec3(0.96, 0.65, 0.12);
    vec3 hot  = vec3(0.95, 0.24, 0.34);
    if (n < 0.5) return mix(cold, mid, n * 2.0);
    return mix(mid, hot, (n - 0.5) * 2.0);
  }

  void main() {
    if (vLocalPos.x > uCutX) discard;
    float zNorm = clamp(abs(vLocalPos.y) / max(0.001, uHalfHeight), 0.0, 1.0);
    // Parabolic thermal profile: core at y=0, surfaces at y=+-uHalfHeight
    float tLocal = mix(uTempCore, uTempSurface, zNorm * zNorm);
    vec3 baseCol = tempColor(tLocal);
    float light = 0.62 + 0.38 * max(0.0, dot(normalize(vNormal), normalize(vec3(0.4, 0.8, 0.6))));
    gl_FragColor = vec4(baseCol * light, 1.0);
  }
`;

const SPECIMEN_FRAG = `
  uniform float uAlphaSurface;
  uniform float uAlphaCore;
  uniform float uVoidFrac;
  uniform float uHalfHeight;
  uniform float uCutX;
  varying vec3 vLocalPos;
  varying vec3 vNormal;

  void main() {
    if (vLocalPos.x > uCutX) discard;
    float zNorm = clamp(abs(vLocalPos.y) / max(0.001, uHalfHeight), 0.0, 1.0);
    float alpha = mix(uAlphaCore, uAlphaSurface, zNorm * zNorm);
    vec3 undercured = vec3(0.95, 0.58, 0.10);
    vec3 cured      = vec3(0.08, 0.76, 0.55);
    vec3 col = mix(undercured, cured, clamp(alpha, 0.0, 1.0));
    // Subtle granular texture from spatial hash
    float grain = fract(sin(dot(floor(vLocalPos * 26.0), vec3(12.9898, 78.233, 37.719))) * 43758.5453);
    if (grain < uVoidFrac * 0.35) {
      col *= 0.42;
    } else {
      col *= (0.88 + 0.24 * grain);
    }
    float light = 0.60 + 0.40 * max(0.0, dot(normalize(vNormal), normalize(vec3(0.5, 0.9, 0.5))));
    gl_FragColor = vec4(col * light, 1.0);
  }
`;

export class RubberlabTwin3D {
  constructor(options) {
    this.container = options.container;
    this.fallbackWrap = options.fallbackWrap;
    this.fallbackCanvas = options.fallbackCanvas;
    this.calloutContainer = options.calloutContainer;
    this.onPick = options.onPick || (() => {});

    this.station = "mixer";
    this.cutawayPct = 42;
    this.timeFrac = 1.0;
    this.state = null;
    this.simData = null;
    this.metrics = null;
    this.rendererMode = "3d";
    this.disposed = false;
    this.reducedMotion =
      typeof window !== "undefined" &&
      window.matchMedia &&
      window.matchMedia("(prefers-reduced-motion: reduce)").matches;

    this._rafId = null;
    this._clock = new THREE.Clock();
    this._raycaster = new THREE.Raycaster();
    this._pointer = new THREE.Vector2();
    this._pickables = [];
    this._clipPlane = new THREE.Plane(new THREE.Vector3(-1, 0, 0), 0.3);
    this._granuleSeeds = [];
    this._co2BubbleData = [];

    const params = new URLSearchParams(window.location.search);
    if (params.get("renderer") === "2d") {
      this._activate2DFallback("query ?renderer=2d");
      return;
    }

    try {
      this._initThree();
      window.__RUBBERLAB_RENDERER_MODE = "3d";
      window.__RUBBERLAB_ACTIVE_STATION = this.station;
      window.__RUBBERLAB_TWIN_READY = true;
    } catch (err) {
      console.warn("WebGL unavailable, falling back to Canvas2D:", err);
      this._activate2DFallback(String(err));
    }
  }

  _activate2DFallback(reason) {
    this.rendererMode = "2d";
    window.__RUBBERLAB_RENDERER_MODE = "2d";
    window.__RUBBERLAB_ACTIVE_STATION = this.station;
    window.__RUBBERLAB_TWIN_READY = true;
    if (this.container) {
      this.container.innerHTML = "";
      this.container.classList.add("hidden");
    }
    if (this.fallbackWrap) {
      this.fallbackWrap.classList.remove("hidden");
    }
    if (this.calloutContainer) {
      this.calloutContainer.innerHTML = `<div class="twin-callout"><span class="mono">2D Canvas Fallback</span> (${reason})</div>`;
    }
  }

  _initThree() {
    const width = Math.max(320, this.container.clientWidth || 760);
    const height = Math.max(260, this.container.clientHeight || 390);

    this.scene = new THREE.Scene();
    this.scene.background = new THREE.Color(0x070b11);
    this.scene.fog = new THREE.Fog(0x070b11, 14, 28);

    this.camera = new THREE.PerspectiveCamera(42, width / height, 0.1, 60);
    this.camera.position.set(...CAMERA_PRESETS.mixer.pos);

    this.renderer = new THREE.WebGLRenderer({
      antialias: true,
      powerPreference: "high-performance",
      preserveDrawingBuffer: true,
    });
    this.renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    this.renderer.setSize(width, height, false);
    this.renderer.localClippingEnabled = true;
    this.renderer.toneMapping = THREE.ACESFilmicToneMapping;
    this.renderer.toneMappingExposure = 1.12;

    this.container.innerHTML = "";
    this.renderer.domElement.style.width = "100%";
    this.renderer.domElement.style.height = "100%";
    this.renderer.domElement.style.display = "block";
    this.container.appendChild(this.renderer.domElement);
    if (this.fallbackWrap) this.fallbackWrap.classList.add("hidden");

    this.controls = new OrbitControls(this.camera, this.renderer.domElement);
    this.controls.enableDamping = true;
    this.controls.dampingFactor = 0.08;
    this.controls.maxDistance = 16;
    this.controls.minDistance = 2.0;
    this.controls.target.set(...CAMERA_PRESETS.mixer.target);

    // Industrial studio lighting
    this.scene.add(new THREE.AmbientLight(0xb8d0e8, 0.72));
    const keyLight = new THREE.DirectionalLight(0xffffff, 1.35);
    keyLight.position.set(6, 9, 7);
    this.scene.add(keyLight);
    const rimLight = new THREE.DirectionalLight(0x38bdf8, 0.65);
    rimLight.position.set(-6, 4, -5);
    this.scene.add(rimLight);
    const warmFill = new THREE.PointLight(0xf59e0b, 0.5, 16);
    warmFill.position.set(0, 3.2, 2.8);
    this.scene.add(warmFill);

    // Subtle floor reference grid
    const grid = new THREE.GridHelper(12, 24, 0x223044, 0x152030);
    grid.position.y = -1.65;
    this.scene.add(grid);

    this.stationGroups = {
      mixer: this._buildMixerStation(),
      coating: this._buildCoatingStation(),
      press: this._buildPressStation(),
      specimen: this._buildSpecimenStation(),
    };
    Object.values(this.stationGroups).forEach((g) => this.scene.add(g));
    this.setStation("mixer");

    this._onResize = () => {
      if (this.disposed || !this.container) return;
      const w = Math.max(320, this.container.clientWidth || 760);
      const h = Math.max(260, this.container.clientHeight || 390);
      this.camera.aspect = w / h;
      this.camera.updateProjectionMatrix();
      this.renderer.setSize(w, h, false);
    };
    window.addEventListener("resize", this._onResize);

    this._onClick = (ev) => this._handleCanvasClick(ev);
    this.renderer.domElement.addEventListener("click", this._onClick);

    this._onVisibility = () => {
      if (document.hidden) {
        if (this._rafId) cancelAnimationFrame(this._rafId);
        this._rafId = null;
      } else if (!this.disposed && !this._rafId) {
        this._clock.getDelta();
        this._animate();
      }
    };
    document.addEventListener("visibilitychange", this._onVisibility);

    this._animate();
  }

  _registerPickable(mesh, meta) {
    mesh.userData.pickMeta = meta;
    this._pickables.push(mesh);
  }

  /* ================= STATION 1: PADDLE / PLOUGHSHARE MIXER ================= */
  _buildMixerStation() {
    const group = new THREE.Group();

    // Semi-transparent steel drum with clipping cutaway
    const drumGeo = new THREE.CylinderGeometry(1.55, 1.55, 3.6, 40, 1, false);
    drumGeo.rotateZ(Math.PI / 2);
    const drumMat = new THREE.MeshStandardMaterial({
      color: 0x3b4d63,
      metalness: 0.72,
      roughness: 0.32,
      transparent: true,
      opacity: 0.42,
      side: THREE.DoubleSide,
      clippingPlanes: [this._clipPlane],
    });
    const drum = new THREE.Mesh(drumGeo, drumMat);
    drum.position.y = 0.2;
    group.add(drum);

    // End flanges
    const flangeGeo = new THREE.CylinderGeometry(1.68, 1.68, 0.14, 36);
    flangeGeo.rotateZ(Math.PI / 2);
    const flangeMat = new THREE.MeshStandardMaterial({ color: 0x253447, metalness: 0.8, roughness: 0.35 });
    const fL = new THREE.Mesh(flangeGeo, flangeMat);
    fL.position.set(-1.82, 0.2, 0);
    const fR = fL.clone();
    fR.position.x = 1.82;
    group.add(fL, fR);

    // Rotating paddle shaft assembly
    this._mixerShaft = new THREE.Group();
    this._mixerShaft.position.y = 0.2;
    const shaftGeo = new THREE.CylinderGeometry(0.14, 0.14, 3.9, 18);
    shaftGeo.rotateZ(Math.PI / 2);
    const shaftMat = new THREE.MeshStandardMaterial({ color: 0x94a3b8, metalness: 0.85, roughness: 0.22 });
    this._mixerShaft.add(new THREE.Mesh(shaftGeo, shaftMat));

    const paddleMat = new THREE.MeshStandardMaterial({ color: 0x64748b, metalness: 0.78, roughness: 0.28 });
    for (let i = 0; i < 6; i++) {
      const x = -1.35 + i * 0.54;
      const angle = i * (Math.PI / 3);
      const arm = new THREE.Mesh(new THREE.BoxGeometry(0.08, 1.15, 0.12), paddleMat);
      arm.position.set(x, Math.cos(angle) * 0.55, Math.sin(angle) * 0.55);
      arm.rotation.x = angle;
      const blade = new THREE.Mesh(new THREE.BoxGeometry(0.32, 0.26, 0.08), paddleMat);
      blade.position.set(x, Math.cos(angle) * 1.12, Math.sin(angle) * 1.12);
      blade.rotation.x = angle;
      blade.rotation.y = 0.35;
      this._mixerShaft.add(arm, blade);
    }
    group.add(this._mixerShaft);

    // InstancedMesh granules (2,600 particles sized by PSD, colored by stable family palette)
    const count = 2600;
    const granGeo = new THREE.IcosahedronGeometry(0.055, 0);
    const granMat = new THREE.MeshStandardMaterial({
      color: 0xffffff,
      roughness: 0.58,
      metalness: 0.08,
    });
    this._granules = new THREE.InstancedMesh(granGeo, granMat, count);
    this._granules.position.y = 0.2;
    const dummy = new THREE.Object3D();
    const color = new THREE.Color();
    this._granuleSeeds = [];
    for (let i = 0; i < count; i++) {
      // Deterministic pseudo-random distribution inside lower drum fill
      const s1 = Math.sin(i * 12.9898) * 43758.5453;
      const r1 = s1 - Math.floor(s1);
      const s2 = Math.sin(i * 78.233 + 1.7) * 24634.6345;
      const r2 = s2 - Math.floor(s2);
      const s3 = Math.sin(i * 39.425 + 4.1) * 19532.1234;
      const r3 = s3 - Math.floor(s3);

      const x = (r1 - 0.5) * 3.25;
      const theta = Math.PI + (r2 - 0.5) * Math.PI * 1.15;
      const rad = 0.32 + Math.sqrt(r3) * 1.08;
      const scale = 0.65 + (r2 * 0.75);
      this._granuleSeeds.push({ x, theta, rad, scale, fracRank: i / count });

      dummy.position.set(x, Math.cos(theta) * rad, Math.sin(theta) * rad);
      dummy.scale.setScalar(scale);
      dummy.updateMatrix();
      this._granules.setMatrixAt(i, dummy.matrix);
      color.setHex(i / count < 0.7 ? FAMILY_PALETTE.EPDM : FAMILY_PALETTE.SBR);
      this._granules.setColorAt(i, color);
    }
    this._granules.instanceMatrix.needsUpdate = true;
    this._granules.instanceColor.needsUpdate = true;
    this._registerPickable(this._granules, {
      station: "mixer",
      family: "EPDM",
      label: "EPDM / SBR Гранули в миксера",
      topic: "GRANULAR_MIXING",
    });
    group.add(this._granules);

    // Dynamic PU Binder Spray Cone
    const sprayGeo = new THREE.ConeGeometry(0.85, 1.55, 24, 1, true);
    const sprayMat = new THREE.MeshBasicMaterial({
      color: FAMILY_PALETTE.PU_BINDER,
      transparent: true,
      opacity: 0.28,
      side: THREE.DoubleSide,
      depthWrite: false,
    });
    this._sprayCone = new THREE.Mesh(sprayGeo, sprayMat);
    this._sprayCone.position.set(0, 0.95, 0);
    this._registerPickable(this._sprayCone, {
      station: "mixer",
      family: "PU_BINDER",
      label: "PU смола — дозираща дюза",
      topic: "COATING_WETTING",
    });
    group.add(this._sprayCone);

    // Clickable Sensor Probes (T_mix, Torque, Fill)
    const probeGeo = new THREE.SphereGeometry(0.14, 16, 16);
    const probeConfigs = [
      { pos: [-1.1, 1.85, 0.2], color: 0xf43f5e, label: "Сензор T_mix (температура след срязване)", family: "PU_BINDER", topic: "GRANULAR_MIXING" },
      { pos: [0.0, 1.92, 0.0], color: 0xf59e0b, label: "Сензор PU дюза (филм h_mean)", family: "PU_BINDER", topic: "COATING_WETTING" },
      { pos: [1.1, 1.85, 0.2], color: 0x38bdf8, label: "Сензор запълненост / Lacey индекс", family: "EPDM", topic: "GRANULAR_MIXING" },
    ];
    probeConfigs.forEach((cfg) => {
      const pMat = new THREE.MeshStandardMaterial({
        color: cfg.color,
        emissive: cfg.color,
        emissiveIntensity: 0.45,
        roughness: 0.2,
      });
      const probe = new THREE.Mesh(probeGeo, pMat);
      probe.position.set(...cfg.pos);
      this._registerPickable(probe, { station: "mixer", ...cfg });
      group.add(probe);
    });

    return group;
  }

  /* ================= STATION 2: WETTING MICROSCOPE & CO2 BUBBLES ================= */
  _buildCoatingStation() {
    const group = new THREE.Group();

    const gGeo = new THREE.IcosahedronGeometry(0.88, 3);
    const g1Mat = new THREE.MeshStandardMaterial({ color: FAMILY_PALETTE.EPDM, roughness: 0.72, metalness: 0.06 });
    const g2Mat = new THREE.MeshStandardMaterial({ color: FAMILY_PALETTE.SBR, roughness: 0.78, metalness: 0.05 });
    const g3Mat = new THREE.MeshStandardMaterial({ color: FAMILY_PALETTE.RECYCLED_RUBBER, roughness: 0.85, metalness: 0.05 });

    this._coatGranule1 = new THREE.Mesh(gGeo, g1Mat);
    this._coatGranule1.position.set(-0.96, -0.35, 0.1);
    this._coatGranule2 = new THREE.Mesh(gGeo, g2Mat);
    this._coatGranule2.position.set(0.96, -0.35, 0.1);
    this._coatGranule3 = new THREE.Mesh(gGeo, g3Mat);
    this._coatGranule3.position.set(0.0, 0.92, -0.2);

    this._registerPickable(this._coatGranule1, { station: "coating", family: "EPDM", label: "EPDM гранула (микроскоп)", topic: "COATING_WETTING" });
    this._registerPickable(this._coatGranule2, { station: "coating", family: "SBR", label: "SBR гранула (микроскоп)", topic: "COATING_WETTING" });
    this._registerPickable(this._coatGranule3, { station: "coating", family: "RECYCLED_RUBBER", label: "Рециклирана гранула", topic: "COATING_WETTING" });
    group.add(this._coatGranule1, this._coatGranule2, this._coatGranule3);

    // Translucent amber PU coating halos around granules
    const haloGeo = new THREE.SphereGeometry(0.96, 28, 28);
    const haloMat = new THREE.MeshPhysicalMaterial({
      color: FAMILY_PALETTE.PU_BINDER,
      transparent: true,
      opacity: 0.34,
      roughness: 0.18,
      metalness: 0.02,
      transmission: 0.2,
    });
    this._coatHalos = [this._coatGranule1, this._coatGranule2, this._coatGranule3].map((g) => {
      const h = new THREE.Mesh(haloGeo, haloMat);
      h.position.copy(g.position);
      group.add(h);
      return h;
    });

    // Liquid capillary meniscus bridges between touching granules
    const bridgeGeo = new THREE.CylinderGeometry(0.42, 0.42, 0.65, 24, 1, true);
    const bridgeMat = new THREE.MeshPhysicalMaterial({
      color: 0xf59e0b,
      emissive: 0x78350f,
      emissiveIntensity: 0.25,
      transparent: true,
      opacity: 0.72,
      roughness: 0.15,
      side: THREE.DoubleSide,
    });
    const b12 = new THREE.Mesh(bridgeGeo, bridgeMat);
    b12.position.set(0, -0.35, 0.1);
    b12.rotation.z = Math.PI / 2;

    const b13 = new THREE.Mesh(bridgeGeo, bridgeMat);
    b13.position.set(-0.48, 0.28, -0.05);
    b13.rotation.z = -0.62;

    const b23 = new THREE.Mesh(bridgeGeo, bridgeMat);
    b23.position.set(0.48, 0.28, -0.05);
    b23.rotation.z = 0.62;

    this._meniscusBridges = [b12, b13, b23];
    this._meniscusBridges.forEach((b) => {
      this._registerPickable(b, { station: "coating", family: "PU_BINDER", label: "PU капилярен мениск (h_mean)", topic: "COATING_WETTING" });
      group.add(b);
    });

    // CO2 micro-bubbles (STRICTLY visible ONLY when co2_blister_risk != LOW)
    const bubbleGeo = new THREE.SphereGeometry(0.085, 14, 14);
    const bubbleMat = new THREE.MeshPhysicalMaterial({
      color: 0xfda4af,
      emissive: 0xf43f5e,
      emissiveIntensity: 0.4,
      transparent: true,
      opacity: 0.78,
      roughness: 0.1,
    });
    this._co2BubblesGroup = new THREE.Group();
    this._co2BubbleData = [];
    for (let i = 0; i < 24; i++) {
      const m = new THREE.Mesh(bubbleGeo, bubbleMat);
      const bx = Math.sin(i * 2.4) * 1.15;
      const by = -0.6 + (i % 8) * 0.24;
      const bz = Math.cos(i * 1.9) * 0.75;
      m.position.set(bx, by, bz);
      m.scale.setScalar(0.55 + (i % 4) * 0.25);
      this._co2BubblesGroup.add(m);
      this._co2BubbleData.push({ mesh: m, baseX: bx, baseZ: bz, speed: 0.45 + (i % 5) * 0.14, phase: i * 0.7 });
    }
    this._co2BubblesGroup.visible = false;
    group.add(this._co2BubblesGroup);

    return group;
  }

  /* ================= STATION 3: HEATED HYDRAULIC PRESS THERMAL CUTAWAY ================= */
  _buildPressStation() {
    const group = new THREE.Group();

    // Hydraulic cylinder + chrome piston rod
    const cylMat = new THREE.MeshStandardMaterial({ color: 0x1e293b, metalness: 0.75, roughness: 0.35 });
    const cyl = new THREE.Mesh(new THREE.CylinderGeometry(0.62, 0.62, 1.35, 28), cylMat);
    cyl.position.set(0, 2.25, 0);
    group.add(cyl);

    const rodMat = new THREE.MeshStandardMaterial({ color: 0xdbeafe, metalness: 0.92, roughness: 0.14 });
    const rod = new THREE.Mesh(new THREE.CylinderGeometry(0.28, 0.28, 0.95, 24), rodMat);
    rod.position.set(0, 1.35, 0);
    group.add(rod);

    // 4 Tie-rods
    const tieGeo = new THREE.CylinderGeometry(0.09, 0.09, 3.2, 14);
    const tiePos = [[-1.95, -1.35], [1.95, -1.35], [-1.95, 1.35], [1.95, 1.35]];
    tiePos.forEach(([tx, tz]) => {
      const t = new THREE.Mesh(tieGeo, rodMat);
      t.position.set(tx, 0.2, tz);
      group.add(t);
    });

    // Upper & lower heated platens
    const platenGeo = new THREE.BoxGeometry(3.8, 0.34, 2.6);
    this._platenMat = new THREE.MeshStandardMaterial({
      color: 0xea580c,
      emissive: 0x7c2d12,
      emissiveIntensity: 0.35,
      metalness: 0.55,
      roughness: 0.35,
    });
    this._upperPlaten = new THREE.Mesh(platenGeo, this._platenMat);
    this._upperPlaten.position.set(0, 0.85, 0);
    this._lowerPlaten = new THREE.Mesh(platenGeo, this._platenMat);
    this._lowerPlaten.position.set(0, -0.85, 0);
    group.add(this._upperPlaten, this._lowerPlaten);

    // Cutaway steel mould frame
    const mouldMat = new THREE.MeshStandardMaterial({
      color: 0x475569,
      metalness: 0.7,
      roughness: 0.35,
      transparent: true,
      opacity: 0.55,
      clippingPlanes: [this._clipPlane],
    });
    const mould = new THREE.Mesh(new THREE.BoxGeometry(3.45, 1.32, 2.35), mouldMat);
    mould.position.set(0, 0, 0);
    group.add(mould);

    // Compressed rubber slab with custom 1D vertical thermal-gradient shader
    this._thermalUniforms = {
      uTempSurface: { value: 60.0 },
      uTempCore: { value: 38.0 },
      uHalfHeight: { value: 0.55 },
      uCutX: { value: 1.8 },
    };
    const slabMat = new THREE.ShaderMaterial({
      uniforms: this._thermalUniforms,
      vertexShader: THERMAL_VERT,
      fragmentShader: THERMAL_FRAG,
      side: THREE.DoubleSide,
    });
    this._pressSlab = new THREE.Mesh(new THREE.BoxGeometry(3.15, 1.1, 2.05), slabMat);
    this._registerPickable(this._pressSlab, {
      station: "press",
      family: "PU_BINDER",
      label: "Термичен профил на плочата (Engine 4 PDE)",
      topic: "THERMAL_PRESS",
    });
    group.add(this._pressSlab);

    return group;
  }

  /* ================= STATION 4: FINISHED TILE SPECIMEN & QC INSPECTOR ================= */
  _buildSpecimenStation() {
    const group = new THREE.Group();

    this._specimenUniforms = {
      uAlphaSurface: { value: 0.92 },
      uAlphaCore: { value: 0.74 },
      uVoidFrac: { value: 0.28 },
      uHalfHeight: { value: 0.45 },
      uCutX: { value: 1.8 },
    };
    const specMat = new THREE.ShaderMaterial({
      uniforms: this._specimenUniforms,
      vertexShader: THERMAL_VERT,
      fragmentShader: SPECIMEN_FRAG,
      side: THREE.DoubleSide,
    });
    this._specimenTile = new THREE.Mesh(new THREE.BoxGeometry(3.0, 0.9, 2.4), specMat);
    this._specimenTile.position.set(0, 0.1, 0);
    this._registerPickable(this._specimenTile, {
      station: "specimen",
      family: "EPDM",
      label: "Готова каучукова плоча — разрез α(z) и порьозност ε",
      topic: "PU_CURE_KINETICS",
    });
    group.add(this._specimenTile);

    // Subtle wire outline showing full un-sliced tile bounds
    const edges = new THREE.EdgesGeometry(new THREE.BoxGeometry(3.02, 0.92, 2.42));
    const wire = new THREE.LineSegments(edges, new THREE.LineBasicMaterial({ color: 0x38bdf8, transparent: true, opacity: 0.5 }));
    wire.position.set(0, 0.1, 0);
    group.add(wire);

    return group;
  }

  setStation(station) {
    if (!["mixer", "coating", "press", "specimen"].includes(station)) return;
    this.station = station;
    window.__RUBBERLAB_ACTIVE_STATION = station;
    if (this.rendererMode !== "3d") {
      this._renderCallouts();
      return;
    }
    Object.entries(this.stationGroups).forEach(([k, g]) => {
      g.visible = k === station;
    });
    this.applyCameraPreset(station);
    this._renderCallouts();
    this.renderer.render(this.scene, this.camera);
  }

  applyCameraPreset(presetName) {
    if (this.rendererMode !== "3d") return;
    const key = presetName === "reset" ? this.station : presetName;
    const p = CAMERA_PRESETS[key] || CAMERA_PRESETS.overview;
    this.camera.position.set(...p.pos);
    this.controls.target.set(...p.target);
    this.controls.update();
    this.renderer.render(this.scene, this.camera);
  }

  setCutaway(pct) {
    this.cutawayPct = Math.max(0, Math.min(100, Number(pct) || 0));
    // Map 0..100% -> clipping X from +1.95 (closed) to -1.55 (deep cutaway)
    const cutX = 1.95 - (this.cutawayPct / 100) * 3.5;
    this._clipPlane.constant = cutX;
    if (this._thermalUniforms) this._thermalUniforms.uCutX.value = Math.max(-1.2, cutX);
    if (this._specimenUniforms) this._specimenUniforms.uCutX.value = Math.max(-1.2, cutX);
    if (this.rendererMode === "3d" && this.renderer) {
      this.renderer.render(this.scene, this.camera);
    }
  }

  setTimeFraction(frac) {
    this.timeFrac = Math.max(0, Math.min(1, Number(frac)));
    this._applyDataToMeshes();
    this._renderCallouts();
    if (this.rendererMode === "3d" && this.renderer) {
      this.renderer.render(this.scene, this.camera);
    }
  }

  updateData(state, metrics, simData) {
    this.state = state;
    this.metrics = metrics;
    this.simData = simData;

    if (this.rendererMode === "2d") {
      if (window.RubberlabProcess2D && this.fallbackCanvas && state && metrics) {
        window.RubberlabProcess2D.renderProcess2D(this.fallbackCanvas, state, metrics);
      }
      this._renderCallouts();
      return;
    }

    this._applyDataToMeshes();
    this._renderCallouts();
    this.renderer.render(this.scene, this.camera);
  }

  _sampleSeries(arr, fallbackVal) {
    if (!Array.isArray(arr) || !arr.length) return fallbackVal;
    const idx = Math.min(arr.length - 1, Math.max(0, Math.round(this.timeFrac * (arr.length - 1))));
    return Number(arr[idx]);
  }

  _applyDataToMeshes() {
    if (!this.state || !this.metrics || this.rendererMode !== "3d") return;
    const stages = this.simData?.outputs?.stages || {};
    const thermal = stages.thermal_press?.outputs;
    const cure = stages.cure_kinetics?.outputs;
    const bed = stages.bed_balance?.outputs;
    const coat = stages.coating?.outputs;

    // 1. Mixer granule colors strictly by EPDM/SBR/PU ratio
    const epdmFrac = (this.state.epdmShare || 0) / 100;
    const col = new THREE.Color();
    for (let i = 0; i < this._granuleSeeds.length; i++) {
      const r = this._granuleSeeds[i].fracRank;
      if (r < epdmFrac * 0.9) col.setHex(FAMILY_PALETTE.EPDM);
      else if (r < 0.9) col.setHex(FAMILY_PALETTE.SBR);
      else col.setHex(FAMILY_PALETTE.PU_BINDER);
      this._granules.setColorAt(i, col);
    }
    this._granules.instanceColor.needsUpdate = true;

    // Spray cone opacity scales with h_mean
    const hMean = Number(coat?.h_mean_um ?? this.metrics.filmUm ?? 120);
    this._sprayCone.material.opacity = Math.max(0.12, Math.min(0.55, hMean / 320));

    // 2. Wetting microscope meniscus scale + strict CO2 bubble gating
    const meniscusScale = Math.max(0.45, Math.min(1.75, hMean / 130));
    this._meniscusBridges.forEach((b) => b.scale.set(meniscusScale, 1, meniscusScale));
    this._coatHalos.forEach((h) => h.scale.setScalar(1.0 + Math.min(0.18, hMean / 900)));

    const co2Risk = String(cure?.co2_hazard?.risk_level || this.metrics.co2Risk || "LOW").toUpperCase();
    const showCo2 = co2Risk !== "LOW";
    this._co2BubblesGroup.visible = showCo2;
    if (showCo2) {
      const isCrit = co2Risk.includes("CRITICAL");
      this._co2BubbleData.forEach((b, idx) => {
        b.mesh.visible = isCrit ? true : idx < 10;
      });
    }

    // 3. Heated Press thermal gradient shader driven by Engine 4 6-temp profile
    const tPlaten = this._sampleSeries(thermal?.temperatures?.platen_temp_C, this.state.platenTemp);
    const tSurf = this._sampleSeries(thermal?.temperatures?.product_surface_temp_C, this.metrics.surfaceTempC);
    const tCore = this._sampleSeries(thermal?.temperatures?.product_core_temp_C, this.metrics.coreTempC);
    this._thermalUniforms.uTempSurface.value = tSurf;
    this._thermalUniforms.uTempCore.value = tCore;

    const slabScaleY = Math.max(0.55, Math.min(1.25, (this.state.thickness || 30) / 36));
    this._pressSlab.scale.y = slabScaleY;
    this._upperPlaten.position.y = 0.55 * slabScaleY + 0.22;
    this._lowerPlaten.position.y = -(0.55 * slabScaleY + 0.22);

    const pNorm = Math.max(0, Math.min(1, (tPlaten - 20) / 140));
    this._platenMat.color.setRGB(0.28 + pNorm * 0.68, 0.36 - pNorm * 0.12, 0.45 - pNorm * 0.35);

    // 4. Specimen conversion & void fraction
    const aSurf = cure?.surface_alpha_series
      ? this._sampleSeries(cure.surface_alpha_series, this.metrics.surfaceCurePct / 100)
      : this._sampleSeries(cure?.alpha, this.metrics.surfaceCurePct / 100);
    const aCore = cure?.core_alpha_series
      ? this._sampleSeries(cure.core_alpha_series, this.metrics.coreCurePct / 100)
      : this._sampleSeries(cure?.alpha, this.metrics.coreCurePct / 100);
    this._specimenUniforms.uAlphaSurface.value = aSurf;
    this._specimenUniforms.uAlphaCore.value = aCore;
    this._specimenUniforms.uVoidFrac.value = Number(bed?.loose_bed_void_fraction ?? 0.35);
    this._specimenTile.scale.y = Math.max(0.55, Math.min(1.4, (this.state.thickness || 30) / 32));
  }

  _renderCallouts() {
    if (!this.calloutContainer || !this.state || !this.metrics) return;
    const stages = this.simData?.outputs?.stages || {};
    const thermal = stages.thermal_press?.outputs;
    const cure = stages.cure_kinetics?.outputs;
    const mixing = stages.mixing?.outputs;
    const coat = stages.coating?.outputs;

    const tPlaten = this._sampleSeries(thermal?.temperatures?.platen_temp_C, this.state.platenTemp);
    const tCore = this._sampleSeries(thermal?.temperatures?.product_core_temp_C, this.metrics.coreTempC);
    const pHyd = Number(thermal?.press_mechanics?.hydraulic_pressure_bar ?? this.state.hydPressure);
    const pTile = Number(thermal?.press_mechanics?.nominal_tile_pressure_mpa ?? this.metrics.tileMPa);
    const hMean = Number(coat?.h_mean_um ?? this.metrics.filmUm);
    const co2Risk = String(cure?.co2_hazard?.risk_level || this.metrics.co2Risk || "LOW");
    const tMix = Number(mixing?.final_mix_temp_C ?? (this.state.mixTemp + (this.metrics.shearHeatC || 0)));
    const lacey = Number(mixing?.lacey_index_final ?? 0.92);

    if (this.station === "mixer") {
      this.calloutContainer.innerHTML = `
        <div class="twin-callout"><span class="callout-k">Обороти:</span> <strong class="mono">${this.state.rpm} RPM</strong></div>
        <div class="twin-callout"><span class="callout-k">T_mix:</span> <strong class="mono">${tMix.toFixed(1)} °C</strong></div>
        <div class="twin-callout"><span class="callout-k">Lacey M(t):</span> <strong class="mono">${(lacey * 100).toFixed(1)}%</strong></div>
      `;
    } else if (this.station === "coating") {
      this.calloutContainer.innerHTML = `
        <div class="twin-callout"><span class="callout-k">Филм h_mean:</span> <strong class="mono">${hMean.toFixed(1)} µm</strong></div>
        <div class="twin-callout"><span class="callout-k">CO2 мехури:</span> <strong class="mono ${co2Risk !== "LOW" ? "text-danger" : "text-ok"}">${co2Risk}</strong></div>
      `;
    } else if (this.station === "press") {
      this.calloutContainer.innerHTML = `
        <div class="twin-callout"><span class="callout-k">P_hyd vs P_nom,tile:</span> <strong class="mono">${pHyd.toFixed(0)} bar ≠ ${pTile.toFixed(2)} MPa</strong></div>
        <div class="twin-callout"><span class="callout-k">T_platen vs T_core:</span> <strong class="mono">${tPlaten.toFixed(1)} °C → ${tCore.toFixed(1)} °C</strong></div>
      `;
    } else {
      const aCorePct = cure?.core_alpha_series
        ? this._sampleSeries(cure.core_alpha_series, 0) * 100
        : this._sampleSeries(cure?.alpha, this.metrics.coreCurePct / 100) * 100;
      this.calloutContainer.innerHTML = `
        <div class="twin-callout"><span class="callout-k">Ядро α(z):</span> <strong class="mono">${aCorePct.toFixed(0)}%</strong></div>
        <div class="twin-callout"><span class="callout-k">EN 1177 / ISO 37:</span> <strong class="mono text-warn">NOT_VALIDATED</strong></div>
      `;
    }
  }

  _handleCanvasClick(ev) {
    if (this.rendererMode !== "3d" || !this.renderer) return;
    const rect = this.renderer.domElement.getBoundingClientRect();
    this._pointer.x = ((ev.clientX - rect.left) / rect.width) * 2 - 1;
    this._pointer.y = -((ev.clientY - rect.top) / rect.height) * 2 + 1;
    this._raycaster.setFromCamera(this._pointer, this.camera);
    const activePickables = this._pickables.filter((obj) => obj.userData.pickMeta?.station === this.station);
    const hits = this._raycaster.intersectObjects(activePickables, false);
    if (hits.length > 0 && hits[0].object.userData.pickMeta) {
      this.onPick(hits[0].object.userData.pickMeta);
    }
  }

  _animate() {
    if (this.disposed || this.rendererMode !== "3d") return;
    this._rafId = requestAnimationFrame(() => this._animate());
    const dt = Math.min(0.05, this._clock.getDelta());

    if (!this.reducedMotion) {
      if (this.station === "mixer" && this._mixerShaft) {
        const rpm = this.state?.rpm || 50;
        this._mixerShaft.rotation.x += dt * (rpm / 60) * 2.2;
      }
      if (this.station === "coating" && this._co2BubblesGroup && this._co2BubblesGroup.visible) {
        const t = performance.now() * 0.001;
        this._co2BubbleData.forEach((b) => {
          b.mesh.position.y += dt * b.speed;
          if (b.mesh.position.y > 1.35) b.mesh.position.y = -0.85;
          b.mesh.position.x = b.baseX + Math.sin(t * 2.0 + b.phase) * 0.05;
        });
      }
    }

    this.controls.update();
    this.renderer.render(this.scene, this.camera);
  }

  dispose() {
    this.disposed = true;
    if (this._rafId) cancelAnimationFrame(this._rafId);
    window.removeEventListener("resize", this._onResize);
    document.removeEventListener("visibilitychange", this._onVisibility);
    if (this.renderer) {
      this.renderer.domElement.removeEventListener("click", this._onClick);
      this.renderer.dispose();
    }
  }
}

window.RubberlabTwin3D = RubberlabTwin3D;
