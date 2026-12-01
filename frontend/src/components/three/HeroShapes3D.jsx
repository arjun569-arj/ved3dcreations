import React, { useMemo, useRef } from 'react';
import { Canvas, useFrame } from '@react-three/fiber';
import * as THREE from 'three';
import { getLayerTexture } from './layerTexture';

// Kept mostly to the right half and the corners so the hero copy stays readable.
const SHAPES = [
  { geo: 'torusKnot', color: '#8B5CF6', pos: [3.4, 2.9, -3], scale: 0.6, speed: 0.9 },
  { geo: 'icosahedron', color: '#EC4899', pos: [7, 2.2, -3], scale: 0.85, speed: 1.1 },
  { geo: 'torus', color: '#06B6D4', pos: [6, -2.6, -1.5], scale: 0.75, speed: 0.8 },
  { geo: 'octahedron', color: '#F59E0B', pos: [-0.5, -4.6, -3], scale: 0.6, speed: 1.3 },
  { geo: 'dodecahedron', color: '#10B981', pos: [1.6, -3.8, -4], scale: 0.5, speed: 1.0 },
  { geo: 'icosahedron', color: '#3B82F6', pos: [0.5, 5.2, -6], scale: 0.5, speed: 1.4, wire: true },
  { geo: 'torusKnot', color: '#EC4899', pos: [9, 0, -6], scale: 0.5, speed: 0.7, wire: true },
];

function Geometry({ type }) {
  switch (type) {
    case 'torusKnot':
      return <torusKnotGeometry args={[1, 0.32, 160, 24]} />;
    case 'icosahedron':
      return <icosahedronGeometry args={[1, 0]} />;
    case 'torus':
      return <torusGeometry args={[1, 0.38, 32, 96]} />;
    case 'octahedron':
      return <octahedronGeometry args={[1, 0]} />;
    default:
      return <dodecahedronGeometry args={[1, 0]} />;
  }
}

function FloatingShape({ geo, color, pos, scale, speed, wire, index, reducedMotion }) {
  const ref = useRef();
  const offset = index * 1.7;
  const bumpMap = useMemo(() => {
    const tex = getLayerTexture().clone();
    tex.needsUpdate = true;
    tex.repeat.set(1, 40);
    return tex;
  }, []);

  useFrame((state, delta) => {
    if (!ref.current || reducedMotion) return;
    const t = state.clock.elapsedTime * speed + offset;
    ref.current.position.y = pos[1] + Math.sin(t) * 0.35;
    ref.current.rotation.x += delta * 0.18 * speed;
    ref.current.rotation.y += delta * 0.26 * speed;
  });

  return (
    <mesh ref={ref} position={pos} scale={scale} rotation={[offset, offset * 0.5, 0]}>
      <Geometry type={geo} />
      {wire ? (
        <meshBasicMaterial color={color} wireframe transparent opacity={0.45} />
      ) : (
        <meshPhysicalMaterial
          color={color}
          roughness={0.35}
          metalness={0.1}
          clearcoat={0.6}
          clearcoatRoughness={0.3}
          bumpMap={bumpMap}
          bumpScale={0.6}
          flatShading={geo !== 'torusKnot' && geo !== 'torus'}
        />
      )}
    </mesh>
  );
}

function Rig({ reducedMotion }) {
  const target = useMemo(() => new THREE.Vector3(), []);
  useFrame((state) => {
    if (reducedMotion) return;
    target.set(state.pointer.x * 0.8, state.pointer.y * 0.5, 9);
    state.camera.position.lerp(target, 0.04);
    state.camera.lookAt(0, 0, 0);
  });
  return null;
}

export default function HeroShapes3D({ active, reducedMotion }) {
  return (
    <Canvas
      frameloop={active && !reducedMotion ? 'always' : 'demand'}
      dpr={[1, 1.75]}
      camera={{ position: [0, 0, 9], fov: 50 }}
      gl={{ alpha: true, antialias: true, powerPreference: 'low-power' }}
      style={{ position: 'absolute', inset: 0 }}
      eventSource={typeof document !== 'undefined' ? document.body : undefined}
      eventPrefix="client"
    >
      <ambientLight intensity={0.55} />
      <directionalLight position={[5, 6, 5]} intensity={1.6} />
      <pointLight position={[-6, -2, 3]} intensity={30} color="#EC4899" />
      <pointLight position={[6, 3, 2]} intensity={30} color="#06B6D4" />
      {SHAPES.map((shape, i) => (
        <FloatingShape key={i} index={i} reducedMotion={reducedMotion} {...shape} />
      ))}
      <Rig reducedMotion={reducedMotion} />
    </Canvas>
  );
}
