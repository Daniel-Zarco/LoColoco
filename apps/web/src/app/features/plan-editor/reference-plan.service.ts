import { HttpClient } from '@angular/common/http';
import { inject, Injectable } from '@angular/core';
import type { Observable } from 'rxjs';

import type { PlanDocument } from './plan.models';

@Injectable({ providedIn: 'root' })
export class ReferencePlanService {
  private readonly http = inject(HttpClient);

  load(): Observable<PlanDocument> {
    return this.http.get<PlanDocument>('data/apartment_8_rooms_reference.json');
  }
}
