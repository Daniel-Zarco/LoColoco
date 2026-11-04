import * as THREE from 'three';
import { RoundedBoxGeometry } from 'three/addons/geometries/RoundedBoxGeometry.js';

import type { RoomType } from '../plan-editor/plan.models';

export interface FurnitureMaterials {
  wood: THREE.MeshStandardMaterial;
  woodLight: THREE.MeshStandardMaterial;
  woodDark: THREE.MeshStandardMaterial;
  fabric: THREE.MeshStandardMaterial;
  fabricAccent: THREE.MeshStandardMaterial;
  fabricBlue: THREE.MeshStandardMaterial;
  metal: THREE.MeshStandardMaterial;
  ceramic: THREE.MeshStandardMaterial;
  mattress: THREE.MeshStandardMaterial;
  white: THREE.MeshStandardMaterial;
  dark: THREE.MeshStandardMaterial;
  glass: THREE.MeshPhysicalMaterial;
  lockOutline: THREE.LineBasicMaterial;
  selectionOutline: THREE.LineBasicMaterial;
}

export class GeometryCache {
  private readonly boxes = new Map<string, THREE.BoxGeometry>();
  private readonly rounded = new Map<string, RoundedBoxGeometry>();
  private readonly cylinders = new Map<string, THREE.CylinderGeometry>();
  private readonly edges = new Map<string, THREE.EdgesGeometry>();

  box(width: number, height: number, depth: number): THREE.BoxGeometry {
    const key = `${width.toFixed(3)}:${height.toFixed(3)}:${depth.toFixed(3)}`;
    const cached = this.boxes.get(key);
    if (cached !== undefined) {
      return cached;
    }
    const geometry = new THREE.BoxGeometry(width, height, depth);
    this.boxes.set(key, geometry);
    return geometry;
  }

  roundedBox(width: number, height: number, depth: number, radius = 0.018): RoundedBoxGeometry {
    const safeRadius = Math.max(0.002, Math.min(radius, width / 3, height / 3, depth / 3));
    const key = `${width.toFixed(3)}:${height.toFixed(3)}:${depth.toFixed(3)}:${safeRadius.toFixed(3)}`;
    const cached = this.rounded.get(key);
    if (cached !== undefined) {
      return cached;
    }
    const geometry = new RoundedBoxGeometry(width, height, depth, 2, safeRadius);
    this.rounded.set(key, geometry);
    return geometry;
  }

  cylinder(
    radiusTop: number,
    radiusBottom: number,
    height: number,
    segments = 16,
  ): THREE.CylinderGeometry {
    const key = `${radiusTop.toFixed(3)}:${radiusBottom.toFixed(3)}:${height.toFixed(3)}:${segments}`;
    const cached = this.cylinders.get(key);
    if (cached !== undefined) {
      return cached;
    }
    const geometry = new THREE.CylinderGeometry(radiusTop, radiusBottom, height, segments);
    this.cylinders.set(key, geometry);
    return geometry;
  }

  boxEdges(width: number, height: number, depth: number): THREE.EdgesGeometry {
    const key = `${width.toFixed(3)}:${height.toFixed(3)}:${depth.toFixed(3)}`;
    const cached = this.edges.get(key);
    if (cached !== undefined) {
      return cached;
    }
    const geometry = new THREE.EdgesGeometry(new THREE.BoxGeometry(width, height, depth));
    this.edges.set(key, geometry);
    return geometry;
  }
}

export function createFurnitureMaterials(): FurnitureMaterials {
  return {
    wood: material(0xa97a54, 0.55, 0.02),
    woodLight: material(0xc7a679, 0.62, 0.01),
    woodDark: material(0x7b5b43, 0.58, 0.02),
    fabric: material(0xc7b7a5, 0.88),
    fabricAccent: material(0xb97a58, 0.86),
    fabricBlue: material(0x7c91aa, 0.82),
    metal: material(0x8d999e, 0.3, 0.72),
    ceramic: material(0xf0eee8, 0.24, 0.04),
    mattress: material(0xf3efe5, 0.86),
    white: material(0xf7f3ea, 0.7),
    dark: material(0x3f4a50, 0.6, 0.15),
    glass: new THREE.MeshPhysicalMaterial({
      color: 0xaed5dc,
      roughness: 0.08,
      metalness: 0.02,
      transparent: true,
      opacity: 0.3,
      side: THREE.DoubleSide,
      depthWrite: false,
    }),
    lockOutline: new THREE.LineBasicMaterial({
      color: 0xd58a23,
      transparent: true,
      opacity: 0.56,
      depthTest: true,
    }),
    selectionOutline: new THREE.LineBasicMaterial({
      color: 0x0f766e,
      transparent: true,
      opacity: 0.9,
      depthTest: false,
      depthWrite: false,
    }),
  };
}

export function createFloorMaterials(): Map<RoomType, THREE.MeshStandardMaterial> {
  const woodTexture = createWoodTexture();
  const tileTexture = createTileTexture();
  const neutralTexture = createNeutralTexture();
  woodTexture.repeat.set(1, 1);
  tileTexture.repeat.set(1.8, 1.8);
  neutralTexture.repeat.set(1.2, 1.2);
  return new Map<RoomType, THREE.MeshStandardMaterial>([
    ['living_room', material(0xffffff, 0.62, 0, woodTexture)],
    ['bedroom', material(0xffffff, 0.64, 0, woodTexture)],
    ['office', material(0xffffff, 0.66, 0, woodTexture)],
    ['dining', material(0xffffff, 0.62, 0, woodTexture)],
    ['kitchen', material(0xffffff, 0.42, 0, tileTexture)],
    ['bathroom', material(0xffffff, 0.34, 0, tileTexture)],
    ['hallway', material(0xffffff, 0.68, 0, neutralTexture)],
    ['storage', material(0xffffff, 0.7, 0, neutralTexture)],
    ['other', material(0xffffff, 0.66, 0, neutralTexture)],
  ]);
}

function material(
  color: number,
  roughness: number,
  metalness = 0,
  map?: THREE.Texture,
): THREE.MeshStandardMaterial {
  return new THREE.MeshStandardMaterial({
    color,
    roughness,
    metalness,
    ...(map === undefined ? {} : { map }),
    side: THREE.FrontSide,
  });
}

function createWoodTexture(): THREE.DataTexture {
  const size = 160;
  const data = new Uint8Array(size * size * 4);
  let seed = 19;
  for (let y = 0; y < size; y += 1) {
    for (let x = 0; x < size; x += 1) {
      seed = (seed * 16807) % 2147483647;
      const noise = (seed / 2147483647 - 0.5) * 14;
      const plank = Math.floor(y / 24);
      const offset = (plank * 17) % 31;
      const seam = y % 24 === 0 ? -30 : 0;
      const grain = Math.sin((x + offset) * 0.16) * 5 + Math.sin((x + offset) * 0.05) * 3;
      const index = (y * size + x) * 4;
      data[index] = clampByte(198 + noise + grain + seam);
      data[index + 1] = clampByte(166 + noise * 0.8 + grain + seam);
      data[index + 2] = clampByte(116 + noise * 0.6 + grain * 0.7 + seam);
      data[index + 3] = 255;
    }
  }
  return createDataTexture(data, size);
}

function createTileTexture(): THREE.DataTexture {
  const size = 160;
  const data = new Uint8Array(size * size * 4);
  let seed = 7;
  for (let y = 0; y < size; y += 1) {
    for (let x = 0; x < size; x += 1) {
      seed = (seed * 48271) % 2147483647;
      const noise = (seed / 2147483647 - 0.5) * 9;
      const grid = x % 40 === 0 || y % 40 === 0 ? -26 : 0;
      const index = (y * size + x) * 4;
      data[index] = clampByte(218 + noise + grid);
      data[index + 1] = clampByte(216 + noise + grid);
      data[index + 2] = clampByte(207 + noise + grid);
      data[index + 3] = 255;
    }
  }
  return createDataTexture(data, size);
}

function createNeutralTexture(): THREE.DataTexture {
  const size = 128;
  const data = new Uint8Array(size * size * 4);
  let seed = 31;
  for (let y = 0; y < size; y += 1) {
    for (let x = 0; x < size; x += 1) {
      seed = (seed * 16807) % 2147483647;
      const noise = (seed / 2147483647 - 0.5) * 6;
      const index = (y * size + x) * 4;
      data[index] = clampByte(205 + noise);
      data[index + 1] = clampByte(201 + noise);
      data[index + 2] = clampByte(193 + noise);
      data[index + 3] = 255;
    }
  }
  return createDataTexture(data, size);
}

function createDataTexture(data: Uint8Array, size: number): THREE.DataTexture {
  const texture = new THREE.DataTexture(data, size, size, THREE.RGBAFormat);
  texture.colorSpace = THREE.SRGBColorSpace;
  texture.wrapS = THREE.RepeatWrapping;
  texture.wrapT = THREE.RepeatWrapping;
  texture.magFilter = THREE.LinearFilter;
  texture.minFilter = THREE.LinearMipmapLinearFilter;
  texture.generateMipmaps = true;
  texture.anisotropy = 4;
  texture.needsUpdate = true;
  return texture;
}

function clampByte(value: number): number {
  return Math.max(0, Math.min(255, Math.round(value)));
}
