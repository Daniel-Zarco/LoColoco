import math
import time
from collections.abc import Sequence
from typing import Any

from locoloco_domain.canonical import content_hash, structure_hash
from locoloco_domain.catalog import Catalog
from locoloco_domain.plan import Furniture, PlanDocument
from locoloco_geometry.models import FixedObstacle, GeometryReport
from locoloco_geometry.shapes import furniture_footprint, room_polygon
from locoloco_geometry.validator import validate_plan_geometry
from ortools.sat.python import cp_model
from shapely.ops import unary_union

from locoloco_solver.candidates import generate_candidates
from locoloco_solver.models import (
    Alternative,
    Candidate,
    CandidateConflict,
    CandidateDiagnostic,
    CandidateSet,
    DiagnosticSeverity,
    Move,
    MoveType,
    SolverDiagnostic,
    SolverOptions,
    SolverReason,
    SolverResult,
    SolverStats,
    SolverStatus,
)
from locoloco_solver.scoring import score_plan

Assignment = dict[str, str]


def _suggestion_for(code: str) -> str | None:
    suggestions = {
        "ITEM_NO_CANDIDATES": (
            "Revisar dimensiones, puertas y compatibilidad, o desbloquear el mueble."
        ),
        "SCOPE_EXCEEDED": "Reducir el número de habitaciones o muebles del alcance.",
        "ROOM_NOT_FOUND": "Seleccionar una habitación existente del plano.",
        "CONFLICT_LIMIT_EXCEEDED": "Reducir el alcance o aumentar el límite de conflictos.",
        "NO_ITEMS_IN_SCOPE": "Seleccionar una habitación con muebles móviles.",
        "TIMEOUT": "Aumentar el tiempo disponible o reducir el alcance.",
        "NO_DIVERSE_SOLUTIONS": ("Reducir minDiversityMm o solicitar menos propuestas."),
        "INFEASIBLE": ("Reducir el alcance, desbloquear muebles o revisar dimensiones y puertas."),
        "INVALID_SOLUTION": "Revisar las restricciones geométricas y la configuración.",
        "SEARCH_PRUNED": (
            "Aumentar maxTotalCandidates o maxCandidatesPerItem y volver a resolver."
        ),
    }
    return suggestions.get(code)


def _solver_diagnostic(
    code: str,
    severity: DiagnosticSeverity,
    message: str,
    furniture_id: str | None = None,
    room_id: str | None = None,
) -> SolverDiagnostic:
    return SolverDiagnostic(
        code=code,
        severity=severity,
        message=message,
        suggestion=_suggestion_for(code),
        furniture_id=furniture_id,
        room_id=room_id,
    )


def _from_candidate_diagnostic(diagnostic: CandidateDiagnostic) -> SolverDiagnostic:
    return _solver_diagnostic(
        diagnostic.code,
        diagnostic.severity,
        diagnostic.message,
        diagnostic.furniture_id,
        diagnostic.room_id,
    )


def _stats(
    plan: PlanDocument,
    candidate_set: CandidateSet,
    alternatives_generated: int,
    validation_retries: int,
) -> SolverStats:
    return SolverStats(
        plan_rooms=len(plan.rooms),
        plan_furniture=len(plan.furniture),
        selected_rooms=len(candidate_set.room_ids),
        selected_items=candidate_set.stats.selected_items,
        candidate_count=candidate_set.stats.candidate_count,
        conflict_count=candidate_set.stats.conflict_count,
        alternatives_generated=alternatives_generated,
        validation_retries=validation_retries,
    )


def _result(
    plan: PlanDocument,
    options: SolverOptions,
    status: SolverStatus,
    reason: SolverReason,
    alternatives: list[Alternative],
    diagnostics: list[SolverDiagnostic],
    stats: SolverStats,
    elapsed_ms: float,
) -> SolverResult:
    return SolverResult(
        plan_id=plan.id,
        structure_hash=structure_hash(plan),
        mode=options.candidates.mode,
        status=status,
        reason=reason,
        options=options,
        alternatives=alternatives,
        diagnostics=diagnostics,
        stats=stats,
        elapsed_ms=elapsed_ms,
    )


def _selected_mobile_items(
    plan: PlanDocument,
    room_ids: Sequence[str],
) -> list[Furniture]:
    selected = set(room_ids)
    return sorted(
        [item for item in plan.furniture if not item.locked and item.room_id in selected],
        key=lambda item: item.id,
    )


def _swap_destinations(room_ids: Sequence[str]) -> dict[str, str]:
    return {room_ids[0]: room_ids[1], room_ids[1]: room_ids[0]}


def _room_capacities(
    plan: PlanDocument,
    room_ids: Sequence[str],
    obstacles: Sequence[FixedObstacle],
) -> dict[str, int]:
    fixed = [obstacle.polygon for obstacle in obstacles]
    fixed.extend(furniture_footprint(item) for item in plan.furniture if item.locked)
    rooms = {room.id: room for room in plan.rooms}
    capacities: dict[str, int] = {}
    for room_id in room_ids:
        room = rooms[room_id]
        polygon = room_polygon(room)
        inside = [
            geometry.intersection(polygon) for geometry in fixed if geometry.intersects(polygon)
        ]
        occupied = unary_union(inside).area if inside else 0.0
        capacities[room_id] = max(0, round(polygon.area - occupied))
    return capacities


def _distance_to_target(
    candidate: Candidate,
    target: Candidate,
) -> int:
    dx = candidate.pose.center_mm[0] - target.pose.center_mm[0]
    dy = candidate.pose.center_mm[1] - target.pose.center_mm[1]
    return round(math.hypot(dx, dy))


def _build_model(
    items: Sequence[Furniture],
    candidates_by_item: dict[str, list[Candidate]],
    candidates_by_id: dict[str, Candidate],
    conflicts: Sequence[CandidateConflict],
    item_areas: dict[str, int],
    room_capacities: dict[str, int],
    options: SolverOptions,
    forbidden: Sequence[Assignment],
    diversity_targets: Sequence[Assignment],
) -> tuple[Any, dict[tuple[str, str], Any]]:
    model: Any = cp_model.CpModel()
    variables: dict[tuple[str, str], Any] = {}
    for item in items:
        for candidate in candidates_by_item[item.id]:
            variables[(item.id, candidate.id)] = model.NewBoolVar(f"x_{item.id}_{candidate.id}")

    for item in items:
        model.AddExactlyOne(
            [variables[(item.id, candidate.id)] for candidate in candidates_by_item[item.id]]
        )

    if options.candidates.mode == "swap":
        destinations = _swap_destinations(options.candidates.room_ids)
        for item in items:
            destination = destinations.get(item.room_id)
            if destination is None:
                continue
            model.AddBoolOr(
                [
                    variables[(item.id, candidate.id)]
                    for candidate in candidates_by_item[item.id]
                    if candidate.room_id == destination
                ]
            )

    for conflict in conflicts:
        first_key = (
            conflict.first_furniture_id,
            conflict.first_candidate_id,
        )
        second_key = (
            conflict.second_furniture_id,
            conflict.second_candidate_id,
        )
        if first_key in variables and second_key in variables:
            model.Add(variables[first_key] + variables[second_key] <= 1)

    if options.candidates.mode == "swap":
        for room_id, capacity in room_capacities.items():
            terms = [
                item_areas[item.id] * variables[(item.id, candidate.id)]
                for item in items
                for candidate in candidates_by_item[item.id]
                if candidate.room_id == room_id
            ]
            if terms:
                model.Add(sum(terms) <= capacity)

    for target in diversity_targets:
        terms = []
        for item in items:
            target_candidate = candidates_by_id[target[item.id]]
            for candidate in candidates_by_item[item.id]:
                distance = _distance_to_target(candidate, target_candidate)
                if distance > 0:
                    terms.append(distance * variables[(item.id, candidate.id)])
        if items and terms:
            model.Add(sum(terms) >= options.min_diversity_mm * len(items))

    for assignment in forbidden:
        selected = [
            variables[(item_id, candidate_id)]
            for item_id, candidate_id in assignment.items()
            if (item_id, candidate_id) in variables
        ]
        if selected:
            model.Add(sum(selected) <= len(assignment) - 1)

    model.Maximize(
        sum(
            candidate.objective_score * variables[(item.id, candidate.id)]
            for item in items
            for candidate in candidates_by_item[item.id]
        )
    )
    return model, variables


def _forbid_assignment(
    model: Any,
    variables: dict[tuple[str, str], Any],
    assignment: Assignment,
) -> None:
    selected = [
        variables[(item_id, candidate_id)]
        for item_id, candidate_id in assignment.items()
        if (item_id, candidate_id) in variables
    ]
    if selected:
        model.Add(sum(selected) <= len(assignment) - 1)


def _solve_built_model(
    model: Any,
    variables: dict[tuple[str, str], Any],
    items: Sequence[Furniture],
    candidates_by_item: dict[str, list[Candidate]],
    options: SolverOptions,
    max_time_seconds: float,
) -> tuple[Assignment | None, int, str]:
    solver = cp_model.CpSolver()
    solver.parameters.num_search_workers = 1
    solver.parameters.random_seed = options.random_seed
    solver.parameters.max_time_in_seconds = max(0.001, max_time_seconds)
    solver.parameters.log_search_progress = False
    status = solver.Solve(model)
    status_name = solver.StatusName(status)
    if status not in {cp_model.OPTIMAL, cp_model.FEASIBLE}:
        return None, 0, status_name

    assignment: Assignment = {}
    for item in items:
        for candidate in candidates_by_item[item.id]:
            if solver.Value(variables[(item.id, candidate.id)]) == 1:
                assignment[item.id] = candidate.id
                break
    return assignment, round(solver.ObjectiveValue()), status_name


def _proposed_plan(
    plan: PlanDocument,
    assignment: Assignment,
    candidates_by_id: dict[str, Candidate],
) -> PlanDocument:
    furniture: list[Furniture] = []
    for item in plan.furniture:
        candidate_id = assignment.get(item.id)
        if candidate_id is None:
            furniture.append(item.model_copy(deep=True))
            continue
        candidate = candidates_by_id[candidate_id]
        furniture.append(
            item.model_copy(
                update={
                    "room_id": candidate.room_id,
                    "pose": candidate.pose.model_copy(deep=True),
                },
                deep=True,
            )
        )
    return plan.model_copy(update={"furniture": furniture}, deep=True)


def _moves(
    base: PlanDocument,
    proposed: PlanDocument,
    items: Sequence[Furniture],
) -> list[Move]:
    base_by_id = {item.id: item for item in base.furniture}
    proposed_by_id = {item.id: item for item in proposed.furniture}
    moves: list[Move] = []
    for item in items:
        before = base_by_id[item.id]
        after = proposed_by_id[item.id]
        move_type: MoveType
        if before.room_id != after.room_id:
            move_type = "swap"
        elif before.pose != after.pose:
            move_type = "move"
        else:
            move_type = "stay"
        moves.append(
            Move(
                furniture_id=item.id,
                move_type=move_type,
                from_room_id=before.room_id,
                to_room_id=after.room_id,
                from_pose=before.pose.model_copy(deep=True),
                to_pose=after.pose.model_copy(deep=True),
            )
        )
    return moves


def _diversity_distance(
    first: PlanDocument,
    second: PlanDocument,
    item_ids: Sequence[str],
) -> float:
    if not item_ids:
        return 0.0
    first_by_id = {item.id: item for item in first.furniture}
    second_by_id = {item.id: item for item in second.furniture}
    total = 0.0
    for item_id in item_ids:
        first_center = first_by_id[item_id].pose.center_mm
        second_center = second_by_id[item_id].pose.center_mm
        total += math.hypot(
            first_center[0] - second_center[0],
            first_center[1] - second_center[1],
        )
    return total / len(item_ids)


def _alternative(
    plan: PlanDocument,
    catalog: Catalog,
    assignment: Assignment,
    candidates_by_id: dict[str, Candidate],
    items: Sequence[Furniture],
    options: SolverOptions,
    obstacles: Sequence[FixedObstacle],
    objective_value: int,
    previous: Sequence[Alternative],
    base_report: GeometryReport | None = None,
) -> tuple[Alternative | None, SolverDiagnostic | None]:
    proposed = _proposed_plan(plan, assignment, candidates_by_id)
    if structure_hash(proposed) != structure_hash(plan):
        return None, _solver_diagnostic(
            "INVALID_SOLUTION",
            "hard",
            "La propuesta modificó la estructura del plano.",
        )
    if options.candidates.mode == "swap":
        destinations = _swap_destinations(options.candidates.room_ids)
        proposed_by_id = {item.id: item for item in proposed.furniture}
        for item in items:
            destination = destinations.get(item.room_id)
            if destination is None:
                continue
            if proposed_by_id[item.id].room_id != destination:
                return None, _solver_diagnostic(
                    "INVALID_SOLUTION",
                    "hard",
                    f"El intercambio no trasladó {item.id} a la habitación destino.",
                    item.id,
                    item.room_id,
                )
    changed_rooms = {item.room_id for item in items if item.id in assignment}
    changed_rooms.update(
        candidates_by_id[candidate_id].room_id for candidate_id in assignment.values()
    )
    report = validate_plan_geometry(
        proposed,
        catalog,
        previous_plan=plan,
        obstacles=obstacles,
        config=options.candidates.geometry_config,
        focus_room_ids=(
            sorted(changed_rooms) if base_report is not None and base_report.valid else None
        ),
        baseline_report=base_report,
    )
    if not report.valid:
        codes = sorted({violation.code for violation in report.hard_violations})
        return None, _solver_diagnostic(
            "INVALID_SOLUTION",
            "hard",
            "La propuesta no pasó el validador geométrico: " + ", ".join(codes),
        )
    item_ids = [item.id for item in items]
    diversity = (
        min(_diversity_distance(proposed, alternative.plan, item_ids) for alternative in previous)
        if previous
        else None
    )
    if diversity is not None and diversity < options.min_diversity_mm:
        return None, _solver_diagnostic(
            "NO_DIVERSE_SOLUTIONS",
            "quality",
            "La propuesta no supera el umbral de diversidad.",
        )
    score = score_plan(
        proposed,
        options.candidates.room_ids,
        report=report,
        geometry_config=options.candidates.geometry_config,
    )
    alternative = Alternative(
        id=f"alt:{content_hash(proposed)[:24]}",
        score=score,
        plan=proposed,
        moves=_moves(plan, proposed, items),
        validation=report,
        objective_value=objective_value,
        diversity_from_previous_mm=None if diversity is None else round(diversity, 3),
    )
    return alternative, None


def solve_redistribution(
    plan: PlanDocument,
    catalog: Catalog,
    options: SolverOptions,
    obstacles: Sequence[FixedObstacle] = (),
    _allow_fallback: bool = True,
) -> SolverResult:
    started = time.perf_counter()
    candidate_set = generate_candidates(
        plan,
        catalog,
        options.candidates,
        obstacles,
    )
    candidate_diagnostics = [
        _from_candidate_diagnostic(diagnostic) for diagnostic in candidate_set.diagnostics
    ]
    stats = _stats(plan, candidate_set, 0, 0)
    if not candidate_set.ready_for_solver:
        early_reason: SolverReason = (
            "NO_CANDIDATES"
            if any(
                diagnostic.code in {"ITEM_NO_CANDIDATES", "SCOPE_EXCEEDED", "ROOM_NOT_FOUND"}
                for diagnostic in candidate_set.diagnostics
            )
            else "INFEASIBLE"
        )
        if not candidate_diagnostics:
            candidate_diagnostics.append(
                _solver_diagnostic(
                    "INFEASIBLE",
                    "hard",
                    "No hay un conjunto de candidatos listo para resolver.",
                )
            )
        return _result(
            plan,
            options,
            "infeasible",
            early_reason,
            [],
            candidate_diagnostics,
            stats,
            round((time.perf_counter() - started) * 1000, 3),
        )

    items = _selected_mobile_items(plan, options.candidates.room_ids)
    candidates_by_item = {
        item.id: [
            candidate
            for candidate in candidate_set.candidates
            if candidate.id in candidate_set.candidates_by_furniture[item.id]
        ]
        for item in items
    }
    candidates_by_id = {candidate.id: candidate for candidate in candidate_set.candidates}
    item_areas = {item.id: item.pose.width_mm * item.pose.depth_mm for item in items}
    room_capacities = _room_capacities(
        plan,
        options.candidates.room_ids,
        obstacles,
    )
    alternatives: list[Alternative] = []
    assignments: list[Assignment] = []
    forbidden: list[Assignment] = []
    diagnostics = list(candidate_diagnostics)
    validation_retries = 0
    timed_out = False
    no_diverse = False
    invalid_solution = False
    deadline = started + options.time_limit_seconds
    # Validate the untouched plan once. Alternative probes then only recompute
    # the rooms whose furniture actually moved; the other room metrics are
    # copied from this baseline. If the base plan is not valid, fall back to a
    # full validation for every probe.
    base_report = validate_plan_geometry(
        plan,
        catalog,
        obstacles=obstacles,
        config=options.candidates.geometry_config,
    )

    for index in range(options.alternatives):
        if time.perf_counter() >= deadline:
            timed_out = True
            break
        accepted = False
        model, variables = _build_model(
            items,
            candidates_by_item,
            candidates_by_id,
            candidate_set.conflicts,
            item_areas,
            room_capacities,
            options,
            forbidden,
            assignments,
        )
        for attempt in range(options.max_validation_retries + 1):
            remaining = deadline - time.perf_counter()
            if remaining <= 0:
                timed_out = True
                break
            slice_seconds = remaining / (options.alternatives - index)
            assignment, objective, status_name = _solve_built_model(
                model,
                variables,
                items,
                candidates_by_item,
                options,
                min(slice_seconds, remaining),
            )
            if assignment is None:
                if status_name == "INFEASIBLE":
                    if index > 0:
                        no_diverse = True
                else:
                    timed_out = True
                break
            if status_name == "FEASIBLE":
                timed_out = True
            alternative, problem = _alternative(
                plan,
                catalog,
                assignment,
                candidates_by_id,
                items,
                options,
                obstacles,
                objective,
                alternatives,
                base_report,
            )
            if alternative is None:
                if problem is not None:
                    diagnostics.append(problem)
                if attempt < options.max_validation_retries and assignment:
                    validation_retries += 1
                    forbidden.append(assignment)
                    _forbid_assignment(model, variables, assignment)
                    invalid_solution = True
                    continue
                break
            if any(existing.id == alternative.id for existing in alternatives):
                no_diverse = True
                break
            alternatives.append(alternative)
            assignments.append(assignment)
            accepted = True
            break
        if not accepted:
            if index > 0 and not timed_out and not invalid_solution:
                no_diverse = True
            break
        if timed_out:
            break

    if alternatives and len(alternatives) < options.alternatives:
        if timed_out:
            diagnostics.append(
                _solver_diagnostic(
                    "TIMEOUT",
                    "quality",
                    "Se alcanzó el tiempo límite antes de generar todas las propuestas.",
                )
            )
        elif no_diverse:
            diagnostics.append(
                _solver_diagnostic(
                    "NO_DIVERSE_SOLUTIONS",
                    "quality",
                    "No se encontraron más propuestas distintas con el umbral actual.",
                )
            )
        elif invalid_solution:
            diagnostics.append(
                _solver_diagnostic(
                    "INVALID_SOLUTION",
                    "hard",
                    "Algunas propuestas se descartaron por no pasar el validador.",
                )
            )
    elif alternatives and timed_out:
        diagnostics.append(
            _solver_diagnostic(
                "TIMEOUT",
                "quality",
                "La última resolución agotó el tiempo antes de probar el óptimo.",
            )
        )
    elif not alternatives:
        if timed_out:
            diagnostics.append(
                _solver_diagnostic(
                    "TIMEOUT",
                    "hard",
                    "No se encontró una propuesta antes del tiempo límite.",
                )
            )
        elif not invalid_solution:
            if options.candidates.mode == "swap":
                diagnostics.append(
                    _solver_diagnostic(
                        "INFEASIBLE",
                        "hard",
                        "No existe una asignación compatible para el intercambio.",
                    )
                )
            else:
                diagnostics.append(
                    _solver_diagnostic(
                        "INFEASIBLE",
                        "hard",
                        "No existe una asignación compatible de candidatos.",
                    )
                )

    status: SolverStatus
    reason: SolverReason
    if len(alternatives) == options.alternatives and not timed_out:
        status = "complete"
        reason = "OK"
    elif alternatives:
        status = "partial"
        if timed_out:
            reason = "TIMEOUT"
        elif no_diverse:
            reason = "NO_DIVERSE_SOLUTIONS"
        elif invalid_solution:
            reason = "INVALID_SOLUTION"
        else:
            reason = "NO_DIVERSE_SOLUTIONS"
            no_diverse = True
    else:
        status = "infeasible"
        if timed_out:
            reason = "TIMEOUT"
        elif invalid_solution:
            reason = "INVALID_SOLUTION"
        elif no_diverse:
            reason = "NO_DIVERSE_SOLUTIONS"
        else:
            reason = "INFEASIBLE"

    if candidate_set.stats.pruned_count > 0 and reason in {
        "INFEASIBLE",
        "NO_DIVERSE_SOLUTIONS",
    }:
        diagnostics.append(
            _solver_diagnostic(
                "SEARCH_PRUNED",
                "quality",
                "La búsqueda usó un subconjunto podado de candidatos.",
            )
        )

    alternatives.sort(key=lambda alternative: (-alternative.score.total, alternative.id))
    stats = _stats(plan, candidate_set, len(alternatives), validation_retries)
    unique_diagnostics = {
        (
            diagnostic.code,
            diagnostic.severity,
            diagnostic.message,
            diagnostic.furniture_id,
            diagnostic.room_id,
        ): diagnostic
        for diagnostic in diagnostics
    }
    result = _result(
        plan,
        options,
        status,
        reason,
        alternatives,
        list(unique_diagnostics.values()),
        stats,
        round((time.perf_counter() - started) * 1000, 3),
    )

    # A very large candidate pool can make CP-SAT walk many high-scoring but
    # geometrically invalid assignments before reaching a valid one. If that
    # happens, spend the remaining time on a focused pool (the production
    # setting) instead of returning a false infeasible. The fallback keeps all
    # hard constraints and the same validator.
    if (
        _allow_fallback
        and not result.alternatives
        and result.reason in {"INVALID_SOLUTION", "TIMEOUT"}
        and options.candidates.limits.max_candidates_per_item > 30
    ):
        remaining = options.time_limit_seconds - (time.perf_counter() - started)
        if remaining >= 5.0:
            reduced_limits = options.candidates.limits.model_copy(
                update={
                    "max_candidates_per_item": 30,
                    "max_total_candidates": min(
                        options.candidates.limits.max_total_candidates,
                        600,
                    ),
                }
            )
            reduced_options = options.model_copy(
                update={
                    "candidates": options.candidates.model_copy(update={"limits": reduced_limits}),
                    "time_limit_seconds": remaining,
                }
            )
            fallback = solve_redistribution(
                plan,
                catalog,
                reduced_options,
                obstacles,
                _allow_fallback=False,
            )
            if fallback.alternatives:
                return fallback.model_copy(
                    update={
                        "options": options,
                        "elapsed_ms": round((time.perf_counter() - started) * 1000, 3),
                    }
                )
    return result
