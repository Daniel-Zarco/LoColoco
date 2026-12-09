import { HttpClient } from '@angular/common/http';
import { inject, Injectable } from '@angular/core';
import { forkJoin, map, type Observable, shareReplay } from 'rxjs';

import type { PlanDocument } from './plan.models';

export interface ReferencePlans {
  classic: PlanDocument;
  modern: PlanDocument;
}

@Injectable({ providedIn: 'root' })
export class ReferencePlanService {
  private readonly http = inject(HttpClient);
  private examples$: Observable<ReferencePlans> | null = null;

  loadExamples(): Observable<ReferencePlans> {
    if (this.examples$ === null) {
      this.examples$ = forkJoin({
        classic: this.http.get<PlanDocument>('data/apartment_8_rooms_reference.json'),
        modern: this.http.get<PlanDocument>('data/casa_moderna_3_dormitorios.json'),
      }).pipe(shareReplay(1));
    }
    return this.examples$;
  }

  load(): Observable<PlanDocument> {
    return this.loadExamples().pipe(map((examples) => examples.classic));
  }
}
