import { Injectable } from '@angular/core';
import * as THREE from 'three';

import type { PlanDocument, RoomType, Wall } from '../plan-editor/plan.models';
import { GeometryCache, createFloorMaterials, createFurnitureMaterials } from './plan-3d-assets';
import { buildFurnitureModel } from './plan-3d-furniture';
import {
  MM_TO_METERS,
  buildWall3d,
  planToWorld,
  rotationYFromPlanDegrees,
} from './plan-3d-geometry';
import type { OpeningMarkerDescriptor } from './plan-3d-geometry';

export interface Plan3dSceneStats {
  rooms: number;
  walls: number;
  wallBoxes: number;
  openings: number;
  furniture: number;
  meshes: number;
  materials: number;
  geometries: number;
  textures: number;
}

export interface WallMaterialHandle {
  material: THREE.Material;
  baseOpacity: number;
  baseDepthWrite: boolean;
  baseTransparent: boolean;
}

export interface WallGroupHandle {
  id: string;
  group: THREE.Group;
  center: THREE.Vector3;
  materials: WallMaterialHandle[];
}

export interface Plan3dSceneBuild {
  root: THREE.Group;
  bounds: THREE.Box3;
  stats: Plan3dSceneStats;
  wallGroups: WallGroupHandle[];
}

const FLOOR_FALLBACK: RoomType = 'other';

@Injectable({ providedIn: 'root' })
export class Plan3dSceneService {
  build(plan: PlanDocument, options: { showOpenings?: boolean } = {}): Plan3dSceneBuild {
    const showOpenings = options.showOpenings ?? true;
    const cache = new GeometryCache();
    const furnitureMaterials = createFurnitureMaterials();
    const floorMaterials = createFloorMaterials();
    const wallBase = new THREE.MeshStandardMaterial({
      color: 0xf0e9dc,
      roughness: 0.9,
      metalness: 0,
    });
    const frameBase = new THREE.MeshStandardMaterial({
      color: 0xf8f4ea,
      roughness: 0.62,
      metalness: 0,
    });
    const doorBase = new THREE.MeshStandardMaterial({
      color: 0xb9875c,
      roughness: 0.52,
      metalness: 0.02,
    });
    const sillBase = new THREE.MeshStandardMaterial({
      color: 0xe8e4db,
      roughness: 0.44,
      metalness: 0.02,
    });
    const glassBase = new THREE.MeshPhysicalMaterial({
      color: 0xaed9df,
      roughness: 0.06,
      metalness: 0.03,
      transparent: true,
      opacity: 0.32,
      side: THREE.DoubleSide,
      depthWrite: false,
    });
    const root = new THREE.Group();
    root.name = 'locoloco-plan-3d';
    const floors = new THREE.Group();
    floors.name = 'floors';
    const walls = new THREE.Group();
    walls.name = 'walls';
    const furniture = new THREE.Group();
    furniture.name = 'furniture';
    root.add(floors, walls, furniture);
    const wallGroups: WallGroupHandle[] = [];
    const usedFloorTypes = new Set<RoomType>();
    let wallBoxCount = 0;
    let openingCount = 0;

    for (const room of plan.rooms) {
      usedFloorTypes.add(room.type);
      const shape = new THREE.Shape();
      room.polygonMm.forEach((point, index) => {
        const x = point[0] * MM_TO_METERS;
        const y = -point[1] * MM_TO_METERS;
        if (index === 0) {
          shape.moveTo(x, y);
        } else {
          shape.lineTo(x, y);
        }
      });
      shape.closePath();
      const geometry = new THREE.ShapeGeometry(shape);
      geometry.rotateX(-Math.PI / 2);
      const material = floorMaterials.get(room.type) ?? floorMaterials.get(FLOOR_FALLBACK);
      const mesh = new THREE.Mesh(geometry, material);
      mesh.name = `floor:${room.id}`;
      mesh.receiveShadow = true;
      floors.add(mesh);
    }

    for (const wall of plan.walls) {
      const descriptor = buildWall3d(wall, showOpenings);
      wallBoxCount += descriptor.boxes.length;
      openingCount += descriptor.openings.length;
      const wallGroup = new THREE.Group();
      wallGroup.name = `wall-group:${wall.id}`;
      const wallMaterial = wallBase.clone();
      for (const box of descriptor.boxes) {
        const mesh = new THREE.Mesh(cache.box(...box.size), wallMaterial);
        mesh.name = `wall:${wall.id}:${box.role}`;
        mesh.position.set(...box.center);
        mesh.rotation.y = box.rotationY;
        mesh.castShadow = true;
        mesh.receiveShadow = true;
        wallGroup.add(mesh);
      }
      for (let index = 0; index < descriptor.openings.length; index += 1) {
        const marker = descriptor.openings[index];
        if (marker === undefined) {
          continue;
        }
        const opening = wall.openings.find((item) => item.id === marker.id);
        if (opening === undefined) {
          continue;
        }
        const previous = descriptor.openings[index - 1];
        const next = descriptor.openings[index + 1];
        buildOpeningAssembly(
          wallGroup,
          wall,
          marker,
          opening.kind,
          opening.swing !== undefined && opening.swing !== null,
          previous !== undefined && Math.abs(previous.endMm - marker.startMm) <= 1,
          next !== undefined && Math.abs(marker.endMm - next.startMm) <= 1,
          opening.sillMm ?? null,
          frameBase,
          doorBase,
          sillBase,
          glassBase,
          cache,
        );
      }
      walls.add(wallGroup);
      wallGroups.push({
        id: wall.id,
        group: wallGroup,
        center: wallCenter(wall),
        materials: collectMaterials(wallGroup),
      });
    }

    for (const item of plan.furniture) {
      const model = buildFurnitureModel(item, furnitureMaterials, cache);
      model.name = `furniture:${item.id}`;
      const center = planToWorld(item.pose.centerMm[0], item.pose.centerMm[1], 0);
      model.position.set(center.x, 0, center.z);
      model.rotation.y = rotationYFromPlanDegrees(item.pose.rotationDeg);
      furniture.add(model);
    }

    for (const [type, material] of floorMaterials) {
      if (!usedFloorTypes.has(type)) {
        material.dispose();
      }
    }
    wallBase.dispose();
    frameBase.dispose();
    doorBase.dispose();
    sillBase.dispose();
    glassBase.dispose();
    root.updateMatrixWorld(true);
    const bounds = new THREE.Box3().setFromObject(root);
    const materials = new Set<THREE.Material>();
    const geometries = new Set<THREE.BufferGeometry>();
    const textures = new Set<THREE.Texture>();
    let meshes = 0;
    root.traverse((object) => {
      if (object instanceof THREE.Mesh || object instanceof THREE.LineSegments) {
        meshes += 1;
        geometries.add(object.geometry);
        const objectMaterials = Array.isArray(object.material)
          ? object.material
          : [object.material];
        for (const material of objectMaterials) {
          materials.add(material);
          collectMaterialTextures(material, textures);
        }
      }
    });
    return {
      root,
      bounds,
      stats: {
        rooms: plan.rooms.length,
        walls: plan.walls.length,
        wallBoxes: wallBoxCount,
        openings: openingCount,
        furniture: plan.furniture.length,
        meshes,
        materials: materials.size,
        geometries: geometries.size,
        textures: textures.size,
      },
      wallGroups,
    };
  }

  dispose(root: THREE.Object3D): void {
    const geometries = new Set<THREE.BufferGeometry>();
    const materials = new Set<THREE.Material>();
    const textures = new Set<THREE.Texture>();
    root.traverse((object) => {
      if (object instanceof THREE.Mesh || object instanceof THREE.LineSegments) {
        geometries.add(object.geometry);
        const objectMaterials = Array.isArray(object.material)
          ? object.material
          : [object.material];
        for (const material of objectMaterials) {
          materials.add(material);
          collectMaterialTextures(material, textures);
        }
      }
    });
    geometries.forEach((geometry) => geometry.dispose());
    textures.forEach((texture) => texture.dispose());
    materials.forEach((material) => material.dispose());
  }
}

function buildOpeningAssembly(
  parent: THREE.Group,
  wall: Wall,
  marker: OpeningMarkerDescriptor,
  kind: 'door' | 'window' | 'passage',
  hasSwing: boolean,
  hasPreviousNeighbor: boolean,
  hasNextNeighbor: boolean,
  sillMm: number | null,
  frameBase: THREE.MeshStandardMaterial,
  doorBase: THREE.MeshStandardMaterial,
  sillBase: THREE.MeshStandardMaterial,
  glassBase: THREE.MeshPhysicalMaterial,
  cache: GeometryCache,
): void {
  const group = new THREE.Group();
  group.name = `opening:${marker.id}`;
  group.position.set(...marker.center);
  group.rotation.y = marker.rotationY;
  const jamb = Math.min(0.06, marker.widthM * 0.08);
  const frameDepth = wall.thicknessMm * MM_TO_METERS + 0.02;
  const frameMaterial = frameBase.clone();
  if (!hasPreviousNeighbor) {
    const leftJamb = addOpeningBox(
      group,
      cache,
      jamb,
      marker.heightM,
      frameDepth,
      frameMaterial,
      -marker.widthM / 2 + jamb / 2,
      0,
      0,
    );
    leftJamb.name = `opening-jamb-start:${marker.id}`;
  }
  if (!hasNextNeighbor) {
    const rightJamb = addOpeningBox(
      group,
      cache,
      jamb,
      marker.heightM,
      frameDepth,
      frameMaterial,
      marker.widthM / 2 - jamb / 2,
      0,
      0,
    );
    rightJamb.name = `opening-jamb-end:${marker.id}`;
  }
  addOpeningBox(
    group,
    cache,
    marker.widthM,
    jamb,
    frameDepth,
    frameMaterial,
    0,
    marker.heightM / 2 - jamb / 2,
    0,
  );
  if (kind === 'window') {
    addOpeningBox(
      group,
      cache,
      marker.widthM,
      jamb,
      frameDepth,
      frameMaterial,
      0,
      -marker.heightM / 2 + jamb / 2,
      0,
    );
    const glass = new THREE.Mesh(
      cache.box(
        Math.max(0.05, marker.widthM - jamb * 2),
        Math.max(0.05, marker.heightM - jamb * 2),
        0.012,
      ),
      glassBase.clone(),
    );
    glass.name = `window-glass:${marker.id}`;
    glass.castShadow = false;
    glass.receiveShadow = false;
    group.add(glass);
    if (sillMm !== null) {
      const sill = addOpeningBox(
        group,
        cache,
        marker.widthM + 0.08,
        0.03,
        frameDepth + 0.12,
        sillBase.clone(),
        0,
        -marker.heightM / 2 - 0.015,
        0,
      );
      sill.name = `window-sill:${marker.id}`;
    }
  } else if (kind === 'door' && hasSwing) {
    const leafMaterial = doorBase.clone();
    const leafWidth = Math.max(0.18, marker.widthM - jamb * 2);
    const leafHeight = Math.max(0.18, marker.heightM - jamb * 2);
    const leaf = addOpeningBox(
      group,
      cache,
      leafWidth,
      Math.max(0.18, leafHeight - 0.01),
      0.04,
      leafMaterial,
      0,
      -0.005,
      0.01,
    );
    leaf.name = `door-leaf:${marker.id}`;
    const handle = new THREE.Mesh(
      cache.cylinder(0.01, 0.01, 0.11),
      new THREE.MeshStandardMaterial({
        color: 0x8a969b,
        roughness: 0.25,
        metalness: 0.8,
      }),
    );
    handle.rotation.x = Math.PI / 2;
    handle.position.set(leafWidth * 0.34, -leafHeight * 0.04, 0.04);
    group.add(handle);
  }
  parent.add(group);
}

function addOpeningBox(
  group: THREE.Group,
  cache: GeometryCache,
  width: number,
  height: number,
  depth: number,
  material: THREE.Material,
  x: number,
  y: number,
  z: number,
): THREE.Mesh {
  const mesh = new THREE.Mesh(
    cache.box(Math.max(0.01, width), Math.max(0.01, height), Math.max(0.01, depth)),
    material,
  );
  mesh.position.set(x, y, z);
  mesh.castShadow = true;
  mesh.receiveShadow = true;
  group.add(mesh);
  return mesh;
}

function wallCenter(wall: Wall): THREE.Vector3 {
  const center = planToWorld(
    (wall.startMm[0] + wall.endMm[0]) / 2,
    (wall.startMm[1] + wall.endMm[1]) / 2,
    wall.heightMm / 2,
  );
  return new THREE.Vector3(center.x, center.y, center.z);
}

function collectMaterials(group: THREE.Object3D): WallMaterialHandle[] {
  const materials = new Map<THREE.Material, WallMaterialHandle>();
  group.traverse((object) => {
    if (object instanceof THREE.Mesh) {
      const objectMaterials = Array.isArray(object.material) ? object.material : [object.material];
      for (const material of objectMaterials) {
        if (!materials.has(material)) {
          materials.set(material, {
            material,
            baseOpacity: material.opacity,
            baseDepthWrite: material.depthWrite,
            baseTransparent: material.transparent,
          });
        }
      }
    }
  });
  return [...materials.values()];
}

function collectMaterialTextures(material: THREE.Material, textures: Set<THREE.Texture>): void {
  if (material instanceof THREE.MeshStandardMaterial) {
    if (material.map !== null) {
      textures.add(material.map);
    }
    if (material.normalMap !== null) {
      textures.add(material.normalMap);
    }
    if (material.roughnessMap !== null) {
      textures.add(material.roughnessMap);
    }
    if (material.metalnessMap !== null) {
      textures.add(material.metalnessMap);
    }
    if (material.emissiveMap !== null) {
      textures.add(material.emissiveMap);
    }
    if (material.alphaMap !== null) {
      textures.add(material.alphaMap);
    }
  }
}
