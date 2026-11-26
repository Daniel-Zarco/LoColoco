import { ChangeDetectionStrategy, Component, computed, inject, input, output } from '@angular/core';

import { roomBounds } from './plan-geometry';
import type { Room, RoomType } from './plan.models';
import { PlanEditorStore } from './plan-editor.store';

interface RoomCard {
  room: Room;
  areaM2: string;
  typeLabel: string;
  selected: boolean;
}

const ROOM_TYPE_LABELS: Record<RoomType, string> = {
  living_room: 'Salón',
  bedroom: 'Dormitorio',
  kitchen: 'Cocina',
  bathroom: 'Baño',
  office: 'Despacho',
  dining: 'Comedor',
  hallway: 'Distribuidor',
  storage: 'Almacén',
  other: 'Otra estancia',
};

@Component({
  selector: 'app-room-picker',
  templateUrl: './room-picker.component.html',
  styleUrl: './room-picker.component.css',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class RoomPickerComponent {
  protected readonly store = inject(PlanEditorStore);
  readonly viewMode = input<'2d' | '3d'>('2d');
  readonly collapse = output<void>();

  protected readonly roomCards = computed<RoomCard[]>(() =>
    this.store.rooms().map((room) => {
      const bounds = roomBounds(room);
      return {
        room,
        areaM2: ((bounds.width * bounds.height) / 1_000_000).toLocaleString('es-ES', {
          maximumFractionDigits: 1,
          minimumFractionDigits: 1,
        }),
        typeLabel: ROOM_TYPE_LABELS[room.type],
        selected: this.store.isRoomSelected(room.id),
      };
    }),
  );

  protected toggleRoom(roomId: string): void {
    this.store.selectRoom(roomId);
  }

  protected closePanel(): void {
    this.collapse.emit();
  }
}
