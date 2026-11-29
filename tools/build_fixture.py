"""确定性生成换探头交班演练数据。

在原始班次证据上做最小化文本改写，保留原有 JSON 排版：
- 旧探头 TP-A 的全部历史炉次；最近的若干炉次与全部待签炉次改用新探头 TP-B。
- 交班前确认的配对读数：预浸区、工装区离散度小（可信），小件区离散度大（不可信）；
  另含一条晚于截点确认的配对，验证晚到校温不进入依据。

输出仍写回 sample_data/shift.json，与真实生产记录无关。可重复运行且结果恒定。
"""
import json
import random
import re
from pathlib import Path

TARGET = Path(__file__).resolve().parents[1] / 'sample_data' / 'shift.json'
CURRENT = 'TP-B'
LEGACY = 'TP-A'
TEMP_INDEX = 2

# (温区, 条数, 真实偏差℃, 噪声σ, 确认时间起点)
PAIRING_PLAN = [
    ('预浸区', 5, -1.20, 0.18, '2026-11-29T06:10:00+08:00'),
    ('工装区', 5, -0.90, 0.20, '2026-11-29T06:20:00+08:00'),
    ('小件区', 4, -1.10, 0.95, '2026-11-29T06:30:00+08:00'),
]
LATE_PAIR = ('预浸区', '2026-11-29T08:20:00+08:00')
CURRENT_LABELED_PER_ZONE = 4


def build_calibrations(tickets, rng):
    calibrations = []
    for zone, count, true_bias, noise, first_confirmed in PAIRING_PLAN:
        anchors = sorted(row['readings'][TEMP_INDEX]
                         for row in tickets if row['zone'] == zone)
        picks = [anchors[int((k + 1) * len(anchors) / (count + 1))] for k in range(count)]
        hour = first_confirmed[11:13]
        for index, reference in enumerate(picks):
            measured = round(reference - true_bias + rng.gauss(0, noise), 4)
            confirmed = f'{first_confirmed[:11]}{hour}:{10 + index:02d}:00+08:00'
            calibrations.append({'probe': CURRENT, 'zone': zone,
                                 'measured': measured, 'reference': round(reference, 4),
                                 'confirmed': confirmed})
    late_zone, late_confirmed = LATE_PAIR
    anchor = next(row['readings'][TEMP_INDEX] for row in tickets if row['zone'] == late_zone)
    calibrations.append({'probe': CURRENT, 'zone': late_zone,
                         'measured': round(anchor + 1.0, 4), 'reference': round(anchor, 4),
                         'confirmed': late_confirmed})
    return calibrations


def main():
    text = TARGET.read_text(encoding='utf-8')
    payload = json.loads(text)
    if 'calibrations' in payload:
        raise SystemExit('演练数据已包含校温记录，避免重复生成')
    rng = random.Random(20261129)
    tickets = payload['tickets']
    labeled = [row for row in tickets if row.get('actual') is not None]

    switch_ids = set()
    for zone in ('预浸区', '工装区'):
        newest = sorted((row for row in labeled if row['zone'] == zone),
                        key=lambda row: row['observed'], reverse=True)[:CURRENT_LABELED_PER_ZONE]
        switch_ids.update(row['ticket'] for row in newest)
    switch_ids.update(row['ticket'] for row in tickets if row.get('actual') is None)

    # 逐炉次在 revision 行后追加同缩进 probe 字段，保持原排版与字段顺序。
    revision_pattern = re.compile(r'^(?P<indent>\s*)"revision": (?P<rev>\d+)\n', re.MULTILINE)
    matches = list(revision_pattern.finditer(text))
    assert len(matches) == len(tickets)
    out, cursor = [], 0
    for match, row in zip(matches, tickets):
        out.append(text[cursor:match.start()])
        probe = CURRENT if row['ticket'] in switch_ids else LEGACY
        out.append(f'{match.group("indent")}"revision": {match.group("rev")},\n')
        out.append(f'{match.group("indent")}"probe": "{probe}"\n')
        cursor = match.end()
    out.append(text[cursor:])
    text = ''.join(out)

    calibrations = build_calibrations(tickets, rng)
    block = json.dumps(calibrations, ensure_ascii=False, indent=2)
    # 整个块统一缩进到根键之下（数组括号 2 空格、元素 4 空格）。
    block = '\n'.join('  ' + line for line in block.splitlines())
    # 在 tickets 数组收尾后、根对象收尾前插入 calibrations 键。
    anchor = '  ]\n}\n'
    assert text.endswith(anchor)
    text = text[:-len(anchor)] + '  ],\n' + f'  "calibrations": {block}\n' + '}\n'
    TARGET.write_text(text, encoding='utf-8')
    print(f'annotated {len(switch_ids)} current-probe tickets, {len(calibrations)} calibration pairings')


if __name__ == '__main__':
    main()
