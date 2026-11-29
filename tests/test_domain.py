from dataclasses import replace
from fiber_cure.settings import SPEC
from fiber_cure.energy_audits.allocation import choose
from fiber_cure.energy_audits.business import evaluate
from fiber_cure.energy_audits.service import Candidate


def candidate(ticket, group, score, units=1, route='普通', held=None, raw=(0,0,0,0), zone=None):
    return Candidate(ticket, group, zone or SPEC['zones'][0], .5, raw, score, units, route, held, None)


def test_field_rule_with_known_readings(bench):
    record = bench.split.pending[0]
    assert evaluate(replace(record,readings=(2,30,18,8)),(.1,.5,.5,.5),20,.14,0)[3] == '空载不参与能耗强度评估'


def test_domain_allocation_with_exact_expected_tasks():
    rows = [candidate('a','g',4,route='高耗'),candidate('b','g',3,route='高耗'),candidate('c','h',2,route='低耗')]
    assert choose(rows, 2) == {'a':1,'c':1}
    assert choose(list(reversed(rows)), 2) == {'a':1,'c':1}
