"""校温依据的解析、可信度判定与读数校正。

口径一致性：模型用旧探头口径的读数训练，在线预测必须把新探头读数按可信偏差
校正回同一口径；没有可信依据的温区不能照用旧训练证据，相关炉次挂复核。
"""
from dataclasses import replace
from math import sqrt

from ..oven_card.service import finite, instant, required_text
from ..settings import SPEC
from .contracts import Bias, CalibrationHold, Pairing

TEMP_INDEX = SPEC['temperature_index']
TEMP_RANGE = SPEC['ranges'][TEMP_INDEX]
RULES = SPEC['calibration']


def parse_pairing(source):
    if not isinstance(source, dict):
        raise ValueError('校温记录必须是对象')
    probe = required_text(source, 'probe')
    zone = required_text(source, 'zone')
    measured = finite(source['measured'])
    reference = finite(source['reference'])
    for value in (measured, reference):
        if not TEMP_RANGE[0] <= value <= TEMP_RANGE[1]:
            raise ValueError('校温温度超出设备量程')
    confirmed = instant(source['confirmed'])
    return Pairing(probe, zone, measured, reference, confirmed)


def _half_width(deltas, confidence):
    if len(deltas) == 1:
        # 单点配对没有离散度信息，无法建立可信区间，直接视为不可信。
        return None
    mean = sum(deltas) / len(deltas)
    variance = sum((value - mean) ** 2 for value in deltas) / (len(deltas) - 1)
    if variance <= 0:
        return 0.0
    from scipy.stats import t
    quantile = t.ppf((1 + confidence) / 2, df=len(deltas) - 1)
    return quantile * sqrt(variance / len(deltas))


def summarize(pairings):
    """按探头×温区汇总配对读数，给出偏差与可信度。"""
    grouped = {}
    for pairing in pairings:
        grouped.setdefault((pairing.probe, pairing.zone), []).append(pairing)
    result = []
    for (probe, zone), items in sorted(grouped.items()):
        deltas = [item.offset for item in items]
        bias = sum(deltas) / len(deltas)
        half_width = _half_width(deltas, RULES['confidence'])
        if len(items) < RULES['min_pairs']:
            trusted, reason = False, f'配对读数不足 {RULES["min_pairs"]} 条'
        elif half_width is None:
            trusted, reason = False, '单点配对无法估计偏差离散度'
        elif half_width > RULES['max_half_width']:
            trusted, reason = False, '配对离散度超出可信限值'
        else:
            trusted, reason = True, None
        result.append(Bias(probe, zone, round(float(bias), 5), round(float(half_width or 0.0), 5),
                           len(items), trusted, reason))
    return tuple(result)


class CalibrationBook:
    """只承认交班前确认的配对读数；晚到记录一律不进入依据。"""

    def __init__(self, raw_pairings, cutoff):
        self.cutoff = cutoff
        self.late = []
        effective = []
        for pairing in raw_pairings:
            if pairing.confirmed > cutoff:
                self.late.append(pairing)
            else:
                effective.append(pairing)
        self.biases = summarize(effective)
        self._trusted = {(item.probe, item.zone): item for item in self.biases if item.trusted}

    @classmethod
    def from_payload(cls, payload, cutoff):
        diagnostics = []
        pairings = []
        for line, source in enumerate(payload.get('calibrations', []), start=1):
            try:
                pairings.append(parse_pairing(source))
            except (ValueError, TypeError, KeyError, OverflowError) as exc:
                diagnostics.append({'line': line, 'reason': '无效校温记录', 'detail': str(exc)})
        return cls(pairings, cutoff), diagnostics

    def basis(self, probe, zone):
        """同一探头、同一温区共用的可信校温依据。"""
        return self._trusted.get((probe, zone))

    def describe_bias(self, probe, zone):
        return next((item for item in self.biases if item.probe == probe and item.zone == zone), None)

    def hold_reason(self, probe, zone):
        if probe is None or probe == SPEC['probes']['legacy']:
            return None
        if self.basis(probe, zone) is not None:
            return None
        detail = self.describe_bias(probe, zone)
        if detail is None:
            return '新探头温区缺少交班前确认的配对读数'
        return f'校温依据不可信：{detail.reason}'

    def calibrate(self, row):
        """返回 (校正后记录, 挂起原因)。旧探头炉次原样返回。"""
        reason = self.hold_reason(row.probe, row.zone)
        if reason is not None:
            return None, CalibrationHold(row.ticket, row.zone, row.probe, reason)
        basis = self.basis(row.probe, row.zone)
        if basis is None:
            return row, None
        readings = list(row.readings)
        corrected = readings[TEMP_INDEX] + basis.bias
        low, high = TEMP_RANGE
        corrected = min(high, max(low, corrected))
        readings[TEMP_INDEX] = corrected
        return replace(row, readings=tuple(readings)), None

    def profile(self):
        return [{'probe': item.probe, 'zone': item.zone, 'bias': item.bias,
                 'half_width': item.half_width, 'pairs': item.pairs,
                 'trusted': item.trusted, 'reason': item.reason}
                for item in self.biases]
