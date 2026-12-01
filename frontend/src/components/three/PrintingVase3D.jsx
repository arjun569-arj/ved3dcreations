import React, { useMemo, useRef } from 'react';
import { Canvas, useFrame } from '@react-three/fiber';
import * as THREE from 'three';
import { getLayerTexture } from './layerTexture';

const HEIGHT = 3.2;
const BASE_Y = -1.6;
const PRINT_TIME = 6.5;
const HOLD_TIME = 2.5;
const CYCLE = PRINT_TIME + HOLD_TIME;
const COLORS = ['#8B5CF6', '#EC4899', '#06B6D4', '#F59E0B'];
const PALETTE = COLORS.map((c) => new THREE.Color(c));

// Vase silhouette: radius as a function of normalized height (0..1).
const profileRadius = (t) => 0.75 + 0.42 * Math.sin(Math.PI * (t * 0.95 + 0.08)) - 0.28 * t * t + 0.12 * t;

function buildVaseGeometry() {
  const points = [];
  const steps = 80;
  for (let i = 0; i <= steps; i += 1) {
    const t = i / steps;
    points.push(new THREE.Vector2(profileRadius(t), BASE_Y + t * HEIGHT));
  }
  const geometry = new THREE.LatheGeometry(points, 160);
  const pos = geometry.attributes.position;
  const v = new THREE.Vector3();
  // Add twisted ribs so it reads as a parametric, printed design.
  for (let i = 0; i < pos.count; i += 1) {
    v.fromBufferAttribute(pos, i);
    const r = Math.hypot(v.x, v.z);
    const theta = Math.atan2(v.z, v.x);
    const h = (v.y - BASE_Y) / HEIGHT;
    const rib = 1 + 0.07 * Math.sin(9 * (theta + h * 1.6));
    pos.setXYZ(i, Math.cos(theta) * r * rib, v.y, Math.sin(theta) * r * rib);
  }
  geometry.computeVertexNormals();
  return geometry;
}

const easeInOut = (x) => (x < 0.5 ? 2 * x * x : 1 - (-2 * x + 2) ** 2 / 2);

function Printer({ reducedMotion }) {
  const group = useRef();
  const ring = useRef();
  const nozzle = useRef();
  const material = useRef();
  const colorIndex = useRef(0);
  const lastCycle = useRef(-1);

  const geometry = useMemo(buildVaseGeometry, []);
  const plane = useMemo(() => new THREE.Plane(new THREE.Vector3(0, -1, 0), BASE_Y + HEIGHT), []);
  const bumpMap = useMemo(() => {
    const tex = getLayerTexture().clone();
    tex.needsUpdate = true;
    tex.repeat.set(1, 90);
    return tex;
  }, []);
  const color = useMemo(() => new THREE.Color(COLORS[0]), []);

  useFrame((state, delta) => {
    if (!group.current) return;
    let progress = 1;
    if (!reducedMotion) {
      const elapsed = state.clock.elapsedTime;
      const cycle = Math.floor(elapsed / CYCLE);
      if (cycle !== lastCycle.current) {
        lastCycle.current = cycle;
        colorIndex.current = cycle % COLORS.length;
      }
      progress = Math.min((elapsed % CYCLE) / PRINT_TIME, 1);
      group.current.rotation.y += delta * 0.6;
    }
    const eased = easeInOut(progress);
    const h = BASE_Y + 0.02 + eased * HEIGHT;
    plane.constant = h;

    color.lerp(PALETTE[colorIndex.current], 0.08);
    if (material.current) material.current.color.copy(color);

    const printing = progress < 1;
    const r = profileRadius(Math.min(eased, 1)) * 1.02;
    if (ring.current) {
      ring.current.position.y = h;
      ring.current.scale.setScalar(r);
      ring.current.visible = printing;
      ring.current.material.color.copy(color);
    }
    if (nozzle.current) {
      nozzle.current.visible = printing;
      nozzle.current.position.set(r * 0.75, h + 0.22, r * 0.75);
    }
  });

  return (
    <>
      <group ref={group}>
        <mesh geometry={geometry} castShadow>
          <meshPhysicalMaterial
            ref={material}
            color={COLORS[0]}
            roughness={0.45}
            metalness={0.05}
            clearcoat={0.4}
            bumpMap={bumpMap}
            bumpScale={1.2}
            side={THREE.DoubleSide}
            clippingPlanes={[plane]}
          />
        </mesh>
        <mesh ref={ring} rotation={[Math.PI / 2, 0, 0]}>
          <torusGeometry args={[1, 0.018, 8, 128]} />
          <meshBasicMaterial color={COLORS[0]} toneMapped={false} />
        </mesh>
      </group>

      {/* Print head */}
      <group ref={nozzle}>
        <mesh position={[0, 0.25, 0]}>
          <boxGeometry args={[0.45, 0.3, 0.45]} />
          <meshStandardMaterial color="#52525b" metalness={0.5} roughness={0.4} />
        </mesh>
        <mesh rotation={[Math.PI, 0, 0]}>
          <coneGeometry args={[0.09, 0.22, 24]} />
          <meshStandardMaterial color="#d4a017" metalness={0.9} roughness={0.25} />
        </mesh>
        <pointLight position={[0, -0.2, 0]} intensity={4} distance={1.5} color="#ffb86b" />
      </group>

      {/* Build plate */}
      <mesh position={[0, BASE_Y - 0.06, 0]} receiveShadow>
        <cylinderGeometry args={[2.1, 2.1, 0.1, 64]} />
        <meshStandardMaterial color="#18181b" metalness={0.4} roughness={0.6} />
      </mesh>
      <polarGridHelper args={[2, 16, 8, 64, '#8B5CF6', '#3f3f46']} position={[0, BASE_Y + 0.001, 0]} />
    </>
  );
}

export default function PrintingVase3D({ active, reducedMotion }) {
  return (
    <Canvas
      frameloop={active && !reducedMotion ? 'always' : 'demand'}
      dpr={[1, 1.75]}
      camera={{ position: [0, 1.9, 7], fov: 42 }}
      gl={{ alpha: true, antialias: true, localClippingEnabled: true }}
      onCreated={({ gl, camera }) => {
        gl.localClippingEnabled = true;
        camera.lookAt(0, -0.35, 0);
      }}
      style={{ position: 'absolute', inset: 0 }}
    >
      <ambientLight intensity={0.5} />
      <directionalLight position={[4, 6, 4]} intensity={2} />
      <pointLight position={[-4, 1, 3]} intensity={25} color="#EC4899" />
      <pointLight position={[4, -1, -3]} intensity={25} color="#06B6D4" />
      <Printer reducedMotion={reducedMotion} />
    </Canvas>
  );
}
