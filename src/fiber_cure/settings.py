SPEC = {
    'code': '2008', 'name': '复合材料固化炉能耗核对', 'staff': '复材工艺员', 'ticket': '固化工单',
    'zones': ['预浸区', '工装区', '小件区'],
    'features': ['装炉公斤', '保温分钟', '室外温度', '真空压差'],
    'target': '标准电耗', 'unit': '千瓦时', 'algorithm': '岭回归', 'screen': '工艺蓝图',
    'problems': ['偏离程度按炉型能耗强度比较', '近零额定电耗读数不能参与百分比核差'],
    'ranges': ((0, 1400), (0, 600), (-10, 50), (0, 95)),
    'derived': ['公斤保温时间', '温差真空负荷'], 'kind': 'estimate', 'limit': 0.14,
    'capacity': 23, 'quantile': None,
    'temperature_index': 2,
    'probes': {'legacy': 'TP-A', 'current': 'TP-B'},
    'calibration': {'min_pairs': 3, 'max_half_width': 0.6, 'confidence': 0.95},
}
