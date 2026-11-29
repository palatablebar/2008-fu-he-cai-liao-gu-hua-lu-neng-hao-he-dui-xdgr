from copy import deepcopy
from dataclasses import replace
from datetime import timedelta
import pytest

from fiber_cure.settings import SPEC
from fiber_cure.probe_calibration.service import CalibrationBook, parse_pairing
from fiber_cure.probe_calibration.contracts import Pairing
from fiber_cure.probe_calibration.review import review_flip
from fiber_cure.oven_card.service import instant
from fiber_cure.workbench import Workbench

TEMP = SPEC['temperature_index']
LEGACY = SPEC['probes']['legacy']
CURRENT = SPEC['probes']['current']
CUTOFF = instant('2026-11-29T08:00:00+08:00')


def pair(zone, measured, reference, confirmed='2026-11-29T06:00:00+08:00', probe=CURRENT):
    return {'probe': probe, 'zone': zone, 'measured': measured, 'reference': reference,
            'confirmed': confirmed}


def tight_pairs(zone, bias=-1.0, count=5):
    # 参考读数与新探头读数始终相差同一偏差，离散度为零 → 可信。
    return [pair(zone, measured=20.0 + k - bias, reference=20.0 + k) for k in range(count)]


def book(pairs, cutoff=CUTOFF):
    return CalibrationBook([parse_pairing(item) for item in pairs], cutoff)


def test_only_confirmed_before_handover_count():
    late = pair('预浸区', 19.0, 20.0, confirmed='2026-11-29T09:00:00+08:00')
    ledger = book(tight_pairs('预浸区') + [late])
    assert len(ledger.late) == 1
    assert ledger.basis(CURRENT, '预浸区').pairs == 5


def test_tight_pairing_is_trusted_and_scattered_is_not():
    trusted = book(tight_pairs('预浸区'))
    basis = trusted.basis(CURRENT, '预浸区')
    assert basis.trusted and basis.bias == pytest.approx(-1.0) and basis.half_width == 0.0
    scattered = book([pair('小件区', measured=20.0 + k + shift, reference=20.0 + k)
                      for k, shift in enumerate((0.0, 1.8, -1.5, 2.2, -1.9))])
    assert scattered.basis(CURRENT, '小件区') is None
    assert scattered.describe_bias(CURRENT, '小件区').reason == '配对离散度超出可信限值'


def test_fewer_than_minimum_pairs_cannot_establish_basis():
    ledger = book(tight_pairs('工装区', count=SPEC['calibration']['min_pairs'] - 1))
    assert ledger.basis(CURRENT, '工装区') is None
    assert '不足' in ledger.hold_reason(CURRENT, '工装区')


def test_legacy_probe_needs_no_calibration():
    ledger = book(tight_pairs('预浸区'))
    assert ledger.hold_reason(LEGACY, '预浸区') is None
    assert ledger.hold_reason(None, '预浸区') is None


def test_uncovered_zone_is_held():
    ledger = book(tight_pairs('预浸区'))
    assert ledger.hold_reason(CURRENT, '小件区') == '新探头温区缺少交班前确认的配对读数'


def test_calibration_uses_one_consistent_temperature_basis(bench):
    ledger = bench.calibration
    basis = ledger.basis(CURRENT, '预浸区')
    assert basis is not None and basis.trusted
    raw = next(row for row in bench.rows if row.ticket == '2008-205')
    corrected, hold = ledger.calibrate(raw)
    assert hold is None
    assert corrected.readings[TEMP] == pytest.approx(raw.readings[TEMP] + basis.bias)
    # 非温度读数保持不变。
    assert corrected.readings[:TEMP] == raw.readings[:TEMP]
    assert corrected.readings[TEMP + 1:] == raw.readings[TEMP + 1:]


def test_same_probe_and_zone_share_one_basis(bench):
    basis_ids = {id(bench.calibration.basis(CURRENT, row.zone))
                 for row in bench.split.pending if row.zone == '预浸区'}
    assert len(basis_ids) == 1


def test_untrusted_zone_batches_are_held_but_not_audited(bench):
    held_zones = {row.zone for row in bench.split.held}
    assert '小件区' in held_zones
    plan, _ = bench.preview()
    for row in plan['rows']:
        if row['ticket'] in {item.ticket for item in bench.split.held}:
            assert row['status'] == '复核' and row['units'] == 0 and row['prediction'] is None
    assert not any(row.zone == '小件区' and row.probe == CURRENT
                   for row in bench.split.train + bench.split.audit)


def test_late_calibration_changes_fingerprint_but_receipts_remain(bench, tmp_path):
    from fiber_cure.batch_reports.service import Register
    plan, fingerprint = bench.preview()
    register = Register(tmp_path / 'receipts.sqlite3')
    receipt, created = register.commit(plan, fingerprint, None, '交班甲')
    assert created
    payload = deepcopy(bench.payload)
    # 晚到的校温记录在更晚截点下生效，依据变化使待签预览指纹改变。
    payload['cutoff'] = (bench.cutoff + timedelta(hours=2)).isoformat()
    reopened = Workbench(payload)
    new_plan, new_fingerprint = reopened.preview()
    assert new_fingerprint != fingerprint
    # 已签凭证照旧可回读。
    assert register.lookup(fingerprint).fingerprint == receipt.fingerprint


def test_preview_fingerprint_covers_calibration(bench):
    plan, fingerprint = bench.preview()
    altered = deepcopy(plan)
    altered['calibration'][0]['bias'] += 0.5
    from fiber_cure.oven_card.service import signature
    assert signature(altered) != fingerprint


def test_flip_review_holds_when_verdict_changes_inside_band(bench):
    # 选一个已挂翻转复核的炉次，验证其在偏差带端点上结论确实不同。
    plan, _ = bench.preview()
    flipped = next(row['ticket'] for row in plan['rows'] if '翻转' in row['reason'])
    row = next(item for item in bench.split.pending if item.ticket == flipped)
    basis = bench.calibration.basis(row.probe, row.zone)
    assert review_flip(bench.model, row, basis, plan['limit'], bench.slack) is not None
    stable = next(item for item in bench.split.pending
                  if item.ticket != flipped and bench.calibration.basis(item.probe, item.zone))
    stable_basis = bench.calibration.basis(stable.probe, stable.zone)
    assert review_flip(bench.model, stable, stable_basis, plan['limit'], bench.slack) is None


def test_invalid_calibration_record_is_quarantined_not_fatal(bench):
    payload = deepcopy(bench.payload)
    payload['calibrations'].append({'probe': CURRENT, 'zone': '预浸区', 'measured': '热',
                                    'reference': 20.0, 'confirmed': '2026-11-29T06:00:00+08:00'})
    rebuilt = Workbench(payload)
    assert any(item['reason'] == '无效校温记录' for item in rebuilt.exceptions)


def test_legacy_fixture_without_calibration_keeps_all_evidence():
    payload = deepcopy(Workbench.fixture().payload)
    for ticket in payload['tickets']:
        ticket.pop('probe', None)
    payload.pop('calibrations', None)
    legacy = Workbench(payload)
    assert not legacy.split.held and legacy.calibration.profile() == []
    plan, _ = legacy.preview()
    assert all(row['probe'] is None and row['calibration'] is None for row in plan['rows'])


def test_zero_width_band_can_never_flip(bench):
    from dataclasses import replace as dc_replace
    row = next(item for item in bench.split.pending
               if bench.calibration.basis(item.probe, item.zone))
    basis = bench.calibration.basis(row.probe, row.zone)
    point = dc_replace(basis, half_width=0.0)
    assert review_flip(bench.model, row, point, 0.14, bench.slack) is None


def test_calibrated_temperature_never_leaves_instrument_range(bench):
    from fiber_cure.oven_card.contracts import Record
    from datetime import datetime, timezone
    low, high = SPEC['ranges'][TEMP]
    row = Record('edge', 'g', '预浸区', datetime.now(timezone.utc), datetime.now(timezone.utc),
                 (100, 200, high, 10), None, None, 1, CURRENT)
    corrected, hold = bench.calibration.calibrate(row)
    assert hold is None and low <= corrected.readings[TEMP] <= high


def test_calibration_basis_is_shared_identity_for_same_probe_zone(bench):
    a = bench.calibration.basis(CURRENT, '工装区')
    b = bench.calibration.basis(CURRENT, '工装区')
    assert a is b and a.trusted
