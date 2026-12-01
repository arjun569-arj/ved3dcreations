import * as THREE from 'three';

let cached;

/** Horizontal stripe texture used as a bump map to mimic FDM print layer lines. */
export function getLayerTexture() {
  if (cached) return cached;
  const canvas = document.createElement('canvas');
  canvas.width = 4;
  canvas.height = 64;
  const ctx = canvas.getContext('2d');
  const gradient = ctx.createLinearGradient(0, 0, 0, 64);
  gradient.addColorStop(0, '#000');
  gradient.addColorStop(0.5, '#fff');
  gradient.addColorStop(1, '#000');
  ctx.fillStyle = gradient;
  ctx.fillRect(0, 0, 4, 64);
  cached = new THREE.CanvasTexture(canvas);
  cached.wrapS = THREE.RepeatWrapping;
  cached.wrapT = THREE.RepeatWrapping;
  return cached;
}
