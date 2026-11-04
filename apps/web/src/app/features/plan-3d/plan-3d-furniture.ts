import * as THREE from 'three';

import type { Furniture } from '../plan-editor/plan.models';
import type { FurnitureMaterials, GeometryCache } from './plan-3d-assets';

type PartGeometry = THREE.BufferGeometry;

export function buildFurnitureModel(
  item: Furniture,
  materials: FurnitureMaterials,
  cache: GeometryCache,
): THREE.Group {
  const group = new THREE.Group();
  const width = item.pose.widthMm / 1000;
  const depth = item.pose.depthMm / 1000;
  const height = item.heightMm / 1000;
  group.userData['footprintM'] = [width, height, depth];

  const code = item.catalogId.toLowerCase();
  if (code.includes('bed')) {
    buildBed(group, width, depth, height, materials, cache);
  } else if (code.includes('sofa') || code.includes('armchair')) {
    buildSofa(group, width, depth, height, materials, cache, code.includes('armchair'));
  } else if (code.includes('coffee_table') || code.includes('side_table')) {
    buildTable(group, width, depth, height, materials.woodDark, materials.metal, cache);
  } else if (code.includes('dining_table') || code.includes('table')) {
    buildTable(group, width, depth, height, materials.wood, materials.woodDark, cache);
  } else if (code.includes('chair')) {
    buildChair(group, width, depth, height, materials, cache);
  } else if (code.includes('desk')) {
    buildDesk(group, width, depth, height, materials, cache);
  } else if (code.includes('wardrobe')) {
    buildWardrobe(group, width, depth, height, materials, cache);
  } else if (code.includes('dresser')) {
    buildDresser(group, width, depth, height, materials, cache);
  } else if (code.includes('shelf')) {
    buildShelf(group, width, depth, height, materials, cache);
  } else if (code.includes('nightstand')) {
    buildNightstand(group, width, depth, height, materials, cache);
  } else if (code.includes('fridge')) {
    buildFridge(group, width, depth, height, materials, cache);
  } else if (code.includes('stove')) {
    buildStove(group, width, depth, height, materials, cache);
  } else if (code.includes('dishwasher')) {
    buildApplianceFront(group, width, depth, height, materials, cache);
  } else if (code.includes('counter') || code.includes('kitchen_sink')) {
    buildKitchenCounter(group, width, depth, height, materials, cache, code.includes('sink'));
  } else if (code.includes('toilet')) {
    buildToilet(group, width, depth, height, materials, cache);
  } else if (code.includes('bathroom_sink')) {
    buildBathroomSink(group, width, depth, height, materials, cache);
  } else if (code.includes('shower') || code.includes('bath')) {
    buildShower(group, width, depth, height, materials, cache);
  } else {
    buildFallback(group, width, depth, height, materials, cache);
  }

  const lockOutline = new THREE.LineSegments(
    cache.boxEdges(width, height, depth),
    materials.lockOutline,
  );
  lockOutline.name = 'locked-outline';
  lockOutline.position.y = height / 2;
  lockOutline.visible = item.locked;
  lockOutline.raycast = ignoreRaycast;
  group.add(lockOutline);

  const selectionOutline = new THREE.LineSegments(
    cache.boxEdges(width, height, depth),
    materials.selectionOutline,
  );
  selectionOutline.name = 'selected-outline';
  selectionOutline.position.y = height / 2;
  selectionOutline.renderOrder = 10;
  selectionOutline.visible = false;
  selectionOutline.raycast = ignoreRaycast;
  group.add(selectionOutline);

  group.userData['furnitureId'] = item.id;
  group.userData['locked'] = item.locked;
  return group;
}

function buildBed(
  group: THREE.Group,
  width: number,
  depth: number,
  height: number,
  materials: FurnitureMaterials,
  cache: GeometryCache,
): void {
  const baseHeight = height * 0.15;
  const mattressHeight = height * 0.26;
  const mattressDepth = depth * 0.79;
  addRounded(group, cache, width * 0.98, baseHeight, depth * 0.98, materials.wood, {
    y: baseHeight / 2,
  });
  addRounded(group, cache, width * 0.91, mattressHeight, mattressDepth, materials.mattress, {
    y: baseHeight + mattressHeight / 2,
    z: depth * 0.055,
  });
  addBox(group, cache, width * 0.98, height * 0.9, Math.min(0.075, depth * 0.09), materials.wood, {
    y: height * 0.45,
    z: -depth / 2 + Math.min(0.075, depth * 0.09) / 2,
  });
  const pillowCount = width > 1.2 ? 2 : 1;
  const pillowWidth = (width * 0.76) / pillowCount;
  for (let index = 0; index < pillowCount; index += 1) {
    const offset = (index - (pillowCount - 1) / 2) * pillowWidth;
    addRounded(
      group,
      cache,
      pillowWidth * 0.88,
      Math.max(0.055, height * 0.08),
      depth * 0.15,
      materials.white,
      {
        x: offset,
        y: baseHeight + mattressHeight + Math.max(0.055, height * 0.08) / 2,
        z: -depth / 2 + depth * 0.22,
      },
    );
  }
  addRounded(group, cache, width * 0.92, height * 0.035, depth * 0.46, materials.fabricBlue, {
    y: baseHeight + mattressHeight + height * 0.018,
    z: depth * 0.12,
  });
}

function buildSofa(
  group: THREE.Group,
  width: number,
  depth: number,
  height: number,
  materials: FurnitureMaterials,
  cache: GeometryCache,
  single: boolean,
): void {
  const fabric = materials.fabricAccent;
  const armWidth = Math.min(0.16, width * 0.12);
  const baseHeight = height * 0.34;
  const backHeight = height * 0.9;
  addRounded(group, cache, width * 0.96, baseHeight, depth * 0.9, fabric, {
    y: baseHeight / 2,
  });
  const cushionCount = single ? 1 : width > 1.8 ? 3 : 2;
  const cushionWidth = (width - armWidth * 2.1) / cushionCount;
  const cushionHeight = height * 0.16;
  for (let index = 0; index < cushionCount; index += 1) {
    addRounded(group, cache, cushionWidth * 0.95, cushionHeight, depth * 0.62, materials.fabric, {
      x: (index - (cushionCount - 1) / 2) * cushionWidth,
      y: baseHeight + cushionHeight / 2,
      z: depth * 0.1,
    });
  }
  addRounded(group, cache, width * 0.94, backHeight, depth * 0.18, fabric, {
    y: backHeight / 2,
    z: -depth / 2 + depth * 0.09,
  });
  for (const side of [-1, 1]) {
    addRounded(group, cache, armWidth, height * 0.5, depth * 0.88, fabric, {
      x: side * (width / 2 - armWidth / 2),
      y: height * 0.25,
    });
  }
}

function buildTable(
  group: THREE.Group,
  width: number,
  depth: number,
  height: number,
  topMaterial: THREE.Material,
  legMaterial: THREE.Material,
  cache: GeometryCache,
): void {
  const topThickness = Math.max(0.045, height * 0.09);
  addRounded(group, cache, width, topThickness, depth, topMaterial, {
    y: height - topThickness / 2,
  });
  const legHeight = height - topThickness;
  const legRadius = Math.min(0.035, width * 0.025, depth * 0.045);
  for (const x of [-1, 1]) {
    for (const z of [-1, 1]) {
      addCylinder(group, cache, legRadius, legRadius * 0.8, legHeight, legMaterial, {
        x: x * (width / 2 - legRadius * 2.2),
        y: legHeight / 2,
        z: z * (depth / 2 - legRadius * 2.2),
      });
    }
  }
}

function buildChair(
  group: THREE.Group,
  width: number,
  depth: number,
  height: number,
  materials: FurnitureMaterials,
  cache: GeometryCache,
): void {
  const seatHeight = height * 0.46;
  const seatThickness = Math.max(0.045, height * 0.07);
  addRounded(group, cache, width * 0.9, seatThickness, depth * 0.9, materials.woodLight, {
    y: seatHeight,
  });
  addRounded(
    group,
    cache,
    width * 0.82,
    Math.max(0.028, height * 0.04),
    depth * 0.72,
    materials.fabric,
    {
      y: seatHeight + seatThickness / 2,
      z: depth * 0.03,
    },
  );
  const backHeight = height * 0.48;
  addRounded(group, cache, width * 0.84, backHeight, depth * 0.09, materials.woodLight, {
    y: height * 0.7,
    z: -depth / 2 + depth * 0.08,
  });
  const legRadius = Math.min(0.022, width * 0.04);
  for (const x of [-1, 1]) {
    for (const z of [-1, 1]) {
      addCylinder(
        group,
        cache,
        legRadius,
        legRadius * 0.75,
        seatHeight - seatThickness / 2,
        materials.woodDark,
        {
          x: x * (width / 2 - legRadius * 2.5),
          y: (seatHeight - seatThickness / 2) / 2,
          z: z * (depth / 2 - legRadius * 2.5),
        },
      );
    }
  }
}

function buildDesk(
  group: THREE.Group,
  width: number,
  depth: number,
  height: number,
  materials: FurnitureMaterials,
  cache: GeometryCache,
): void {
  buildTable(group, width, depth, height, materials.woodLight, materials.woodDark, cache);
  const drawerHeight = height * 0.42;
  addRounded(group, cache, width * 0.31, drawerHeight, depth * 0.82, materials.wood, {
    x: width * 0.27,
    y: drawerHeight / 2,
  });
  for (let index = 0; index < 2; index += 1) {
    addBox(group, cache, width * 0.24, drawerHeight * 0.28, 0.018, materials.woodDark, {
      x: width * 0.27,
      y: drawerHeight * 0.3 + index * drawerHeight * 0.32,
      z: depth * 0.41,
    });
    addBox(group, cache, 0.09, 0.012, 0.015, materials.metal, {
      x: width * 0.27,
      y: drawerHeight * 0.3 + index * drawerHeight * 0.32,
      z: depth * 0.43,
    });
  }
}

function buildWardrobe(
  group: THREE.Group,
  width: number,
  depth: number,
  height: number,
  materials: FurnitureMaterials,
  cache: GeometryCache,
): void {
  addRounded(group, cache, width * 0.96, height * 0.97, depth * 0.95, materials.wood, {
    y: height * 0.485,
  });
  for (const side of [-1, 1]) {
    addBox(group, cache, width * 0.455, height * 0.9, 0.018, materials.woodLight, {
      x: side * width * 0.235,
      y: height * 0.5,
      z: depth / 2 - 0.018,
    });
    addCylinder(group, cache, 0.009, 0.009, 0.16, materials.metal, {
      x: side * width * 0.03,
      y: height * 0.52,
      z: depth / 2 - 0.012,
    });
  }
}

function buildDresser(
  group: THREE.Group,
  width: number,
  depth: number,
  height: number,
  materials: FurnitureMaterials,
  cache: GeometryCache,
): void {
  addRounded(group, cache, width * 0.96, height * 0.94, depth * 0.94, materials.wood, {
    y: height * 0.47,
  });
  for (let index = 0; index < 3; index += 1) {
    const y = height * 0.22 + index * height * 0.27;
    addBox(group, cache, width * 0.88, height * 0.22, 0.018, materials.woodLight, {
      y,
      z: depth / 2 - 0.018,
    });
    addBox(group, cache, 0.16, 0.012, 0.015, materials.metal, {
      y,
      z: depth / 2 - 0.008,
    });
  }
}

function buildShelf(
  group: THREE.Group,
  width: number,
  depth: number,
  height: number,
  materials: FurnitureMaterials,
  cache: GeometryCache,
): void {
  const panel = Math.min(0.045, width * 0.05);
  for (const side of [-1, 1]) {
    addBox(group, cache, panel, height, depth * 0.94, materials.wood, {
      x: side * (width / 2 - panel / 2),
      y: height / 2,
    });
  }
  addBox(group, cache, width, height, 0.02, materials.woodDark, {
    y: height / 2,
    z: -depth / 2 + 0.01,
  });
  for (let index = 0; index < 4; index += 1) {
    addBox(group, cache, width * 0.94, 0.025, depth * 0.9, materials.woodLight, {
      y: height * (0.18 + index * 0.25),
    });
  }
}

function buildNightstand(
  group: THREE.Group,
  width: number,
  depth: number,
  height: number,
  materials: FurnitureMaterials,
  cache: GeometryCache,
): void {
  addRounded(group, cache, width * 0.9, height * 0.88, depth * 0.88, materials.woodLight, {
    y: height * 0.44,
  });
  addBox(group, cache, width * 0.78, height * 0.22, 0.018, materials.wood, {
    y: height * 0.3,
    z: depth * 0.45,
  });
  addBox(group, cache, 0.07, 0.012, 0.015, materials.metal, {
    y: height * 0.3,
    z: depth * 0.46,
  });
}

function buildFridge(
  group: THREE.Group,
  width: number,
  depth: number,
  height: number,
  materials: FurnitureMaterials,
  cache: GeometryCache,
): void {
  addRounded(group, cache, width * 0.94, height * 0.96, depth * 0.92, materials.white, {
    y: height * 0.48,
  });
  addBox(group, cache, width * 0.9, 0.018, 0.015, materials.metal, {
    y: height * 0.58,
    z: depth / 2 - 0.008,
  });
  for (const y of [height * 0.38, height * 0.75]) {
    addCylinder(group, cache, 0.008, 0.008, height * 0.2, materials.metal, {
      x: width * 0.34,
      y,
      z: depth * 0.47,
    });
  }
}

function buildStove(
  group: THREE.Group,
  width: number,
  depth: number,
  height: number,
  materials: FurnitureMaterials,
  cache: GeometryCache,
): void {
  addRounded(group, cache, width * 0.95, height * 0.9, depth * 0.92, materials.dark, {
    y: height * 0.45,
  });
  addBox(group, cache, width * 0.94, 0.025, depth * 0.9, materials.metal, {
    y: height * 0.9,
  });
  for (const x of [-1, 1]) {
    for (const z of [-1, 1]) {
      addCylinder(group, cache, 0.045, 0.045, 0.012, materials.dark, {
        x: x * width * 0.2,
        y: height * 0.92,
        z: z * depth * 0.2,
      });
    }
  }
  addBox(group, cache, width * 0.8, height * 0.36, 0.018, materials.woodDark, {
    y: height * 0.42,
    z: depth * 0.46,
  });
  addBox(group, cache, width * 0.45, 0.012, 0.018, materials.metal, {
    y: height * 0.65,
    z: depth / 2 - 0.012,
  });
}

function buildApplianceFront(
  group: THREE.Group,
  width: number,
  depth: number,
  height: number,
  materials: FurnitureMaterials,
  cache: GeometryCache,
): void {
  addRounded(group, cache, width * 0.95, height * 0.94, depth * 0.92, materials.metal, {
    y: height * 0.47,
  });
  addBox(group, cache, width * 0.82, height * 0.72, 0.02, materials.dark, {
    y: height * 0.48,
    z: depth / 2 - 0.01,
  });
  addBox(group, cache, width * 0.5, 0.012, 0.018, materials.metal, {
    y: height * 0.84,
    z: depth / 2 - 0.012,
  });
}

function buildKitchenCounter(
  group: THREE.Group,
  width: number,
  depth: number,
  height: number,
  materials: FurnitureMaterials,
  cache: GeometryCache,
  sink: boolean,
): void {
  const cabinetHeight = height * 0.86;
  addRounded(group, cache, width * 0.96, cabinetHeight, depth * 0.9, materials.woodLight, {
    y: cabinetHeight / 2,
  });
  addBox(group, cache, width, 0.04, depth, materials.ceramic, {
    y: height * 0.88,
  });
  const doorWidth = width * 0.44;
  for (const side of [-1, 1]) {
    addBox(group, cache, doorWidth, cabinetHeight * 0.86, 0.018, materials.wood, {
      x: side * width * 0.235,
      y: cabinetHeight / 2,
      z: depth * 0.46,
    });
    addBox(group, cache, 0.1, 0.012, 0.015, materials.metal, {
      x: side * width * 0.04,
      y: cabinetHeight * 0.55,
      z: depth * 0.46,
    });
  }
  if (sink) {
    addBox(group, cache, width * 0.45, 0.012, depth * 0.38, materials.dark, {
      y: height * 0.888,
    });
    addCylinder(group, cache, 0.014, 0.014, height * 0.06, materials.metal, {
      x: width * 0.18,
      y: height * 0.94,
      z: -depth * 0.18,
    });
    addCylinder(
      group,
      cache,
      0.012,
      0.012,
      0.16,
      materials.metal,
      {
        x: width * 0.18,
        y: height * 0.96,
        z: -depth * 0.08,
      },
      Math.PI / 2,
    );
  }
}

function buildToilet(
  group: THREE.Group,
  width: number,
  depth: number,
  height: number,
  materials: FurnitureMaterials,
  cache: GeometryCache,
): void {
  addRounded(group, cache, width * 0.48, height * 0.34, depth * 0.38, materials.ceramic, {
    y: height * 0.17,
    z: depth * 0.08,
  });
  addRounded(group, cache, width * 0.88, height * 0.28, depth * 0.7, materials.ceramic, {
    y: height * 0.43,
    z: depth * 0.12,
  });
  addRounded(group, cache, width * 0.92, height * 0.4, depth * 0.28, materials.ceramic, {
    y: height * 0.7,
    z: -depth / 2 + depth * 0.14,
  });
  addRounded(group, cache, width * 0.76, height * 0.035, depth * 0.62, materials.white, {
    y: height * 0.57,
    z: depth * 0.12,
  });
}

function buildBathroomSink(
  group: THREE.Group,
  width: number,
  depth: number,
  height: number,
  materials: FurnitureMaterials,
  cache: GeometryCache,
): void {
  addRounded(group, cache, width * 0.62, height * 0.62, depth * 0.66, materials.woodLight, {
    y: height * 0.31,
  });
  addRounded(group, cache, width * 0.94, height * 0.11, depth * 0.76, materials.ceramic, {
    y: height * 0.72,
  });
  addCylinder(group, cache, width * 0.31, width * 0.27, 0.04, materials.white, {
    y: height * 0.79,
  });
  addCylinder(group, cache, 0.012, 0.012, height * 0.17, materials.metal, {
    x: width * 0.22,
    y: height * 0.86,
    z: -depth * 0.14,
  });
  addCylinder(
    group,
    cache,
    0.009,
    0.009,
    0.16,
    materials.metal,
    {
      x: width * 0.22,
      y: height * 0.94,
      z: -depth * 0.06,
    },
    Math.PI / 2,
  );
}

function buildShower(
  group: THREE.Group,
  width: number,
  depth: number,
  height: number,
  materials: FurnitureMaterials,
  cache: GeometryCache,
): void {
  addBox(group, cache, width * 0.98, height * 0.07, depth * 0.98, materials.ceramic, {
    y: height * 0.035,
  });
  addBox(group, cache, width * 0.98, height * 0.92, 0.025, materials.glass, {
    y: height * 0.49,
    z: -depth / 2 + 0.012,
  });
  addBox(group, cache, 0.025, height * 0.92, depth * 0.98, materials.glass, {
    x: width / 2 - 0.012,
    y: height * 0.49,
  });
  addCylinder(group, cache, 0.018, 0.018, height * 0.92, materials.metal, {
    x: -width / 2 + 0.12,
    y: height * 0.46,
    z: -depth / 2 + 0.12,
  });
  addCylinder(
    group,
    cache,
    0.08,
    0.08,
    0.035,
    materials.metal,
    {
      x: -width / 2 + 0.12,
      y: height * 0.88,
      z: -depth / 2 + 0.12,
    },
    Math.PI / 2,
  );
}

function buildFallback(
  group: THREE.Group,
  width: number,
  depth: number,
  height: number,
  materials: FurnitureMaterials,
  cache: GeometryCache,
): void {
  addRounded(group, cache, width * 0.94, height * 0.9, depth * 0.94, materials.fabric, {
    y: height * 0.45,
  });
  addBox(group, cache, width * 0.8, height * 0.04, depth * 0.8, materials.wood, {
    y: height * 0.92,
  });
}

function ignoreRaycast(): void {}

function addRounded(
  group: THREE.Group,
  cache: GeometryCache,
  width: number,
  height: number,
  depth: number,
  material: THREE.Material,
  options: { x?: number; y?: number; z?: number; rotationY?: number } = {},
): THREE.Mesh {
  return addMesh(
    group,
    cache.roundedBox(Math.max(0.02, width), Math.max(0.015, height), Math.max(0.02, depth)),
    material,
    options,
  );
}

function addBox(
  group: THREE.Group,
  cache: GeometryCache,
  width: number,
  height: number,
  depth: number,
  material: THREE.Material,
  options: { x?: number; y?: number; z?: number; rotationY?: number } = {},
): THREE.Mesh {
  return addMesh(
    group,
    cache.box(Math.max(0.01, width), Math.max(0.01, height), Math.max(0.01, depth)),
    material,
    options,
  );
}

function addCylinder(
  group: THREE.Group,
  cache: GeometryCache,
  radiusTop: number,
  radiusBottom: number,
  height: number,
  material: THREE.Material,
  options: { x?: number; y?: number; z?: number; rotationY?: number } = {},
  rotationX = 0,
): THREE.Mesh {
  const mesh = addMesh(
    group,
    cache.cylinder(
      Math.max(0.004, radiusTop),
      Math.max(0.004, radiusBottom),
      Math.max(0.01, height),
    ),
    material,
    options,
  );
  mesh.rotation.x = rotationX;
  return mesh;
}

function addMesh(
  group: THREE.Group,
  geometry: PartGeometry,
  material: THREE.Material,
  options: { x?: number; y?: number; z?: number; rotationY?: number },
): THREE.Mesh {
  const mesh = new THREE.Mesh(geometry, material);
  mesh.position.set(options.x ?? 0, options.y ?? 0, options.z ?? 0);
  mesh.rotation.y = options.rotationY ?? 0;
  mesh.castShadow = true;
  mesh.receiveShadow = true;
  group.add(mesh);
  return mesh;
}
