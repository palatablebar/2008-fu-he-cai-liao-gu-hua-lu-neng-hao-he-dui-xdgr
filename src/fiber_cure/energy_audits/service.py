from dataclasses import dataclass, replace
from collections import defaultdict

from ..settings import SPEC
from ..energy_ridge.service import predict
from .allocation import choose, group


@dataclass(frozen=True)
class Candidate:
    ticket: str
    group: str
    zone: str
    value: float
    raw: tuple[float, ...]
    score: float
    requested: int
    route: str
    held: str | None
    novelty: str | None

    @property
    def eligible(self):
        return not self.held and self.requested > 0


def wanted(row, result, limit, slack, flip_hold=None):
    from .business import evaluate
    normalized = tuple((value - low) / (high - low)
                       for value, (low, high) in zip(row.readings, SPEC['ranges']))
    score, requested, route, held = evaluate(row, normalized, result.value, limit, slack or 0)
    if result.novelty and not held:
        held = result.novelty
    if flip_hold and not held:
        held = flip_hold
    return Candidate(row.ticket, row.group, row.zone, result.value, row.readings,
                     round(score, 6), int(requested), route, held, result.novelty)


def held_output(row, reason):
    return {'ticket': row.ticket, 'zone': row.zone, 'group': row.group, 'status': '复核',
            'prediction': None, 'score': None, 'requested': 0, 'units': 0, 'reason': reason,
            'readings': list(row.readings), 'route': '校温挂起',
            'probe': row.probe, 'calibration': None}


def assemble(rows, model, capacity, limit, slack, calibration_book=None, unsupported=(), flip_holds=None):
    flip_holds = flip_holds or {}
    rows = tuple(rows)
    probe_by_ticket = {row.ticket: row.probe for row in rows}
    candidates = [wanted(row, predict(model, row), limit, slack, flip_holds.get(row.ticket))
                  for row in rows]
    basis_by_ticket = {}
    if calibration_book is not None:
        for row in rows:
            basis = calibration_book.basis(row.probe, row.zone)
            if basis is not None:
                basis_by_ticket[row.ticket] = {'probe': basis.probe, 'zone': basis.zone,
                                               'bias': basis.bias, 'half_width': basis.half_width,
                                               'pairs': basis.pairs}
    notes = {}
    if SPEC['code'] in {'2007', '2009'}:
        grouped = group(candidates, 'group')
        for row in candidates:
            members = grouped[row.group]
            if len(members) != 2 or any(member.held for member in members):
                notes[row.ticket] = '同组证据不完整或仍有异常'
        candidates = [replace(row, held=row.held or notes.get(row.ticket)) for row in candidates]
    decision = choose(candidates, capacity)
    if isinstance(decision, tuple):
        approved, notes = decision
    else:
        approved = decision
    overhead = 2 * len({row.group for row in candidates if approved.get(row.ticket)}) if SPEC['code'] == '2013' else 0
    if any(qty < 0 for qty in approved.values()) or sum(approved.values()) + overhead > capacity:
        raise RuntimeError('计划超出本班额度')
    output = []
    for row in sorted(candidates, key=lambda item: (-item.score, item.ticket)):
        qty = approved.get(row.ticket, 0)
        if qty and (not row.eligible or qty > row.requested):
            raise RuntimeError('业务规则发出了无效资源')
        status = '已分流' if notes.get(row.ticket) and not row.held and not qty else '复核' if row.held else ('已安排' if qty else ('等候' if row.requested else '观察'))
        reason = row.held or notes.get(row.ticket) or (row.route if qty else ('能力不足或组合约束未满足' if row.requested else '当前无需调度'))
        output.append({'ticket': row.ticket, 'zone': row.zone, 'group': row.group, 'status': status,
                       'prediction': row.value, 'score': row.score, 'requested': row.requested,
                       'units': qty, 'reason': reason, 'readings': list(row.raw), 'route': row.route,
                       'probe': probe_by_ticket.get(row.ticket),
                       'calibration': basis_by_ticket.get(row.ticket)})
    for record, hold in sorted(unsupported, key=lambda item: item[0].ticket):
        output.append(held_output(record, hold.reason))
    return output
