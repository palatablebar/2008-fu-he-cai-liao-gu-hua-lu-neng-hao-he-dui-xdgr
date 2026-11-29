"""可信偏差带内的核查结论稳定性复核。

偏差不是点值而是区间。若把室外温度在可信上下界内重算后，核查结论（是否需要
派单、走哪条核查路线）发生翻转，说明结论随可信偏差而变，必须留待复核。
"""
from dataclasses import replace

from ..settings import SPEC
from .service import TEMP_INDEX


def _verdict(model, row, limit, slack):
    from ..energy_ridge.service import predict
    from ..energy_audits.business import evaluate
    result = predict(model, row)
    normalized = tuple((value - low) / (high - low)
                       for value, (low, high) in zip(row.readings, SPEC['ranges']))
    score, requested, route, held = evaluate(row, normalized, result.value, limit, slack or 0)
    if result.novelty and not held:
        held = result.novelty
    return requested, route, held


def review_flip(model, row, basis, limit, slack):
    """返回复核原因；结论在偏差带内稳定时返回 None。"""
    baseline = _verdict(model, row, limit, slack)
    shifts = (basis.lower, basis.upper)
    readings = list(row.readings)
    original = readings[TEMP_INDEX]
    verdicts = [baseline]
    for shift in shifts:
        readings[TEMP_INDEX] = original + shift
        trial = replace(row, readings=tuple(readings))
        verdicts.append(_verdict(model, trial, limit, slack))
    readings[TEMP_INDEX] = original
    if any(verdict != baseline for verdict in verdicts[1:]):
        return '核查结论随可信偏差翻转，留待复核'
    return None
