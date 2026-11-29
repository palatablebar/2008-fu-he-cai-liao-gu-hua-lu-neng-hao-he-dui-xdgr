from dataclasses import asdict, replace
from math import isfinite

from .settings import SPEC
from .oven_card.service import instant, read_fixture, signature, snapshot
from .cycle_vector.service import describe
from .energy_ridge.service import fit, predict
from .energy_ridge.explain import local_probe, training_identity
from .energy_audits.compare import compare
from .tariff_baseline.service import assess, error_allowance, split_samples
from .energy_audits.service import assemble
from .probe_calibration.service import CalibrationBook
from .probe_calibration.review import review_flip


class Workbench:
    def __init__(self, payload):
        self.payload = payload
        self.cutoff = instant(payload['cutoff'])
        self.rows, self.exceptions = snapshot(payload['tickets'], self.cutoff)
        self.calibration, calibration_errors = CalibrationBook.from_payload(payload, self.cutoff)
        self.exceptions.extend(calibration_errors)
        # 训练与在线预测必须使用同一温度口径：先按可信偏差校正，再分流证据。
        self.supported, self.unsupported = [], []
        for row in self.rows:
            calibrated, hold = self.calibration.calibrate(row)
            if hold is not None:
                self.unsupported.append((calibrated or row, hold))
            else:
                self.supported.append(calibrated)
        self.held_identity = {row.ticket: hold for row, hold in self.unsupported}
        base_split = split_samples(tuple(self.supported), self.cutoff)
        self.split = replace(base_split, held=tuple(row for row, _ in self.unsupported))
        self.model = fit(self.split.train)
        self.audit = assess(self.model, self.split)
        self.audit['training_identity'] = training_identity(self.split.train)
        self.audit['calibration'] = self.calibration.profile()
        self.slack = error_allowance(self.model, self.split)
        self.source_hash = signature(payload)

    @classmethod
    def fixture(cls):
        return cls(read_fixture())

    def _flip_holds(self, limit, slack):
        """可信偏差带内结论翻转的待办炉次留待复核。"""
        holds = {}
        for row in self.split.pending:
            basis = self.calibration.basis(row.probe, row.zone)
            if basis is None:
                continue
            reason = review_flip(self.model, row, basis, limit, slack)
            if reason:
                holds[row.ticket] = reason
        return holds

    def preview(self, capacity=None, limit=None):
        capacity = SPEC['capacity'] if capacity is None else capacity
        limit = SPEC['limit'] if limit is None else limit
        if type(capacity) is not int or not 0 <= capacity <= 1000:
            raise ValueError('作业额度须为 0–1000 的整数')
        if isinstance(limit, bool) or not isinstance(limit, (float, int)) or not isfinite(limit) or limit < 0:
            raise ValueError('业务阈值须为有限非负数')
        if SPEC['kind'] == 'probability' and limit > 1:
            raise ValueError('概率阈值不得大于 1')
        flip_holds = self._flip_holds(float(limit), self.slack)
        result = assemble(self.split.pending, self.model, capacity, float(limit), self.slack,
                          calibration_book=self.calibration, unsupported=self.unsupported,
                          flip_holds=flip_holds)
        units = sum(row['units'] for row in result)
        overhead = 2 * len({row['group'] for row in result if row['units']}) if SPEC['code'] == '2013' else 0
        plan = {'name': SPEC['name'], 'algorithm': SPEC['algorithm'], 'target': SPEC['target'], 'unit': SPEC['unit'],
                'cutoff': self.cutoff.isoformat(), 'source_hash': self.source_hash, 'audit': self.audit,
                'capacity': capacity, 'limit': float(limit), 'allocated': units, 'overhead': overhead, 'resource_use': units + overhead,
                'quarantined': len(self.exceptions), 'calibration_held': len(self.unsupported),
                'late_calibrations': len(self.calibration.late),
                'calibration': self.calibration.profile(),
                'rows': result}
        return plan, signature(plan)

    def incident(self, ticket):
        row = next((row for row in self.split.pending if row.ticket == ticket), None)
        held = self.held_identity.get(ticket)
        if row is None and held is not None:
            original = next(item for item, note in self.unsupported if item.ticket == ticket)
            return {'id': original.ticket, 'group': original.group, 'received': original.received.isoformat(),
                    'revision': original.revision, 'measurements': dict(zip(SPEC['features'], original.readings)),
                    'model': None, 'sensitivity': [], 'probe': original.probe,
                    'calibration': None, 'hold': held.reason}
        if row is None:
            raise LookupError('没有该待处理单据')
        outcome = asdict(predict(self.model, row))
        basis = self.calibration.basis(row.probe, row.zone)
        return {'id': row.ticket, 'group': row.group, 'received': row.received.isoformat(),
                'revision': row.revision, 'measurements': dict(zip(SPEC['features'], row.readings)),
                'model': outcome, 'sensitivity': local_probe(self.model, row),
                'probe': row.probe,
                'calibration': None if basis is None else {'probe': basis.probe, 'zone': basis.zone,
                                                            'bias': basis.bias, 'half_width': basis.half_width,
                                                            'pairs': basis.pairs}}

    def compare(self, capacity=None, limit=None):
        usual, _ = self.preview()
        adjusted, fingerprint = self.preview(capacity, limit)
        return {'fingerprint': fingerprint, 'comparison': compare(usual, adjusted)}

    def data_profile(self):
        return {'accepted': len(self.rows), 'excluded': self.exceptions, 'cutoff': self.cutoff.isoformat(),
                'features': describe(self.model.frame),
                'calibration': self.calibration.profile(),
                'calibration_held': sorted(
                    ({'ticket': row.ticket, 'zone': row.zone, 'probe': row.probe, 'reason': note.reason}
                     for row, note in self.unsupported), key=lambda item: item['ticket']),
                'late_calibrations': [
                    {'probe': item.probe, 'zone': item.zone, 'confirmed': item.confirmed.isoformat()}
                    for item in self.calibration.late]}
