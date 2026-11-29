from math import ceil, floor
from ..settings import SPEC


def evaluate(row, signals, y, limit, slack):
    a, b, c, d = signals
    if row.readings[0] < 10 or y < .1:
        return 0, 0, '重验空炉', '空载不参与能耗强度评估'
    intensity = y / row.readings[0]
    standard = {'预浸区': .26, '工装区': .23, '小件区': .32}.get(row.zone, .25)
    delta = (intensity - standard) / standard
    return abs(delta), 1 if abs(delta) >= limit else 0, '高耗核账' if delta >= 0 else '低耗读表复核', None
