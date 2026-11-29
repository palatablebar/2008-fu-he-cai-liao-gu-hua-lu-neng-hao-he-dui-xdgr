# 复合材料固化炉能耗核对

复材工艺员使用本工程处理固化工单。模型输出标准电耗（千瓦时），再结合现场证据决定本班资源去向。

## 运行

```sh
docker compose up --build -d
docker compose exec -T app pytest -q
docker compose exec -T app python -m fiber_cure.cli audit
docker compose exec -T app python -m fiber_cure.cli preview
docker compose exec -T app python -m fiber_cure.cli export
```

工作台位于 `http://127.0.0.1:21808/`。 接口说明见 `/docs`。Docker 以外可安装 `requirements.txt` 并设置 `PYTHONPATH=src`。不联网下载模型或样本。演练样本由确定性程序合成，与任何真实客户、资产和生产记录无关。

## 交班

- 偏离程度按炉型能耗强度比较。
- 近零额定电耗读数不能参与百分比核差。
- 在预览中检查复核卡、模型留出验证和已安排数量。签发须传该预览指纹以及当前签发指纹。重复签发回读原凭证，旧版本与并行写入发生冲突时保留最新记录。
- 换温度探头后，训练与在线预测统一到旧探头温度口径：只承认交班前确认的配对读数，可信偏差按探头×温区共用；无对照或离散超限温区的炉次挂复核，偏差带内结论翻转的炉次留待复核；晚到校温使待签预览失效，已签凭证照旧。
- `GET /api/profile` 查看隔离记录，`GET /api/model/audit` 查看训练与留出验证，`GET /api/calibration` 查看校温依据、挂起炉次与晚到记录，`GET /api/tickets/{ticket}` 回查观测源。`GET /api/plan` 预览，`POST /api/plan/issue` 签发。`GET /api/export` 下载清单，`GET /api/compare?capacity=0` 回读额度变更在各区域的调入调出。单据依据显示测量扰动对预测的影响。

[业务契约](docs/SPEC.md) · [模块与测试](docs/DEPTH.md) · [交班与回放](docs/OPERATIONS.md)
