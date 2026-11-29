const byId = (id) => document.getElementById(id);
let current;
let selected;
let visible = 9;
let version = 0;

function element(tag, text, className) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (className) node.className = className;
  return node;
}
async function request(path, options) {
  const response = await fetch(path, options);
  const data = await response.json();
  if (!response.ok) throw new Error(typeof data.detail === 'string' ? data.detail : '输入或请求无效');
  return data;
}
const display = (value) => value == null ? '—' : Number(value).toLocaleString('zh-CN', {maximumFractionDigits: 3});
function conditions() {
  return {capacity: Number(byId('capacity').value), limit: Number(byId('limit').value)};
}
function metrics(root, entries) {
  root.replaceChildren();
  for (const [label, number] of entries) {
    const slot = element('div');
    slot.append(element('dt', label), element('dd', display(number)));
    root.append(slot);
  }
}
function zones() {
  const root = byId('viz');
  root.replaceChildren();
  const {plan, zones: regions} = current;
  for (const zone of regions) {
    const rows = plan.rows.filter((row) => row.zone === zone);
    const total = rows.reduce((sum, row) => sum + row.units, 0);
    const tile = element('button', undefined, 'zone');
    tile.setAttribute('aria-pressed', String(zone === byId('zone').value));
    tile.append(element('span', zone), element('output', display(total)), element('small', `${rows.length} 份证据`));
    const base = element('span', undefined, 'chart');
    const value = element('span');
    value.style.setProperty('--pct', `${plan.capacity ? Math.min(100, total / plan.capacity * 100) : 0}%`);
    base.append(value);
    const insight = regionGraphic(rows, plan, base);
    tile.append(insight);
    tile.addEventListener('click', () => {
      byId('zone').value = byId('zone').value === zone ? '' : zone;
      visible = 9;
      tickets();
      zones();
      [...root.children].find((candidate) => candidate.firstChild.textContent === zone)?.focus();
    });
    root.append(tile);
  }
}
function tickets() {
  const root = byId('tickets');
  root.replaceChildren();
  if (!current) return;
  const rows = current.plan.rows.filter((row) => (!byId('zone').value || row.zone === byId('zone').value) &&
    (!byId('stage').value || row.status === byId('stage').value));
  for (const row of rows.slice(0, visible)) {
    const item = element('li');
    const button = element('button', undefined, 'ticket');
    button.dataset.ticket = row.ticket;
    button.setAttribute('aria-current', String(selected === row.ticket));
    button.append(element('b', row.ticket), element('strong', row.status),
      element('small', `${row.zone} · ${row.probe || '无探头标记'} · ${row.reason} · ${display(row.prediction)} ${current.plan.unit}`));
    button.addEventListener('click', () => readTicket(row, button));
    item.append(button);
    root.append(item);
  }
  byId('count').textContent = rows.length ? `显示 ${Math.min(visible, rows.length)} / ${rows.length} 单` : '没有符合筛选条件的单据';
  byId('more').hidden = rows.length <= visible;
}
async function readTicket(row, button) {
  selected = row.ticket;
  document.querySelectorAll('button.ticket').forEach((other) => other.setAttribute('aria-current', String(other === button)));
  const place = byId('ticket-detail');
  place.replaceChildren(element('p', '读取现场数据'));
  try {
    const record = await request('/api/tickets/' + encodeURIComponent(row.ticket));
    if (selected !== row.ticket) return;
    const table = element('dl');
    for (const [name, measurement] of Object.entries(record.measurements)) table.append(element('dt', name), element('dd', display(measurement)));
    place.replaceChildren(element('h3', record.id), element('p', `${row.reason} · 安排 ${row.units}`), table,
      element('p', `修订 ${record.revision} · ${record.group} · 探头 ${record.probe || '无标记'}`));
    if (record.hold) place.append(element('p', `校温挂起：${record.hold}`));
    if (record.calibration) {
      place.append(element('p', `校温依据（同探头同温区共用）：偏差 ${display(record.calibration.bias)}℃ ± ${display(record.calibration.half_width)}，基于 ${record.calibration.pairs} 对配对读数`));
    }
    if (record.sensitivity?.length) {
      const hot = record.sensitivity[0];
      place.append(element('p', `最敏感读数 · ${hot.feature} · 变动 ${display(hot.spread)} ${current.plan.unit}`));
    }
  } catch (error) {
    if (selected === row.ticket) place.replaceChildren(element('p', error.message));
  }
}
async function preview(useDefaults = false) {
  const id = ++version;
  const params = useDefaults ? '' : new URLSearchParams(conditions()).toString();
  byId('publish').disabled = true;
  try {
    const snapshot = await request('/api/plan?' + params);
    if (id !== version) return;
    const oldZone = byId('zone').value;
    current = snapshot;
    const {plan, zones: allZones, active} = snapshot;
    byId('zone').replaceChildren(new Option('全部', ''), ...[...new Set([...allZones, ...plan.rows.map((row) => row.zone)])].map((name) => new Option(name, name)));
    if ([...byId('zone').options].some((option) => option.value === oldZone)) byId('zone').value = oldZone;
    byId('capacity').value = plan.capacity;
    byId('limit').value = plan.limit;
    byId('head').textContent = new Date(plan.cutoff).toLocaleString('zh-CN', { timeZone: 'Asia/Shanghai', hour12:false });
    byId('summary').textContent = `已安排 ${plan.resource_use} / ${plan.capacity} · ${plan.quarantined} 条证据已隔离 · ${plan.calibration_held} 炉次校温挂起`;
    calibrationCard(snapshot);
    const quality = plan.audit.detection ? ['异常命中率', plan.audit.detection.precision] : ['留出误差', plan.audit.loss];
    metrics(byId('audit'), [['训练', plan.audit.training], ['验证', plan.audit.audit], quality]);
    byId('status').textContent = active ? `当前已签发 ${active.slice(0, 10)}` : '尚无签发记录';
    byId('export').href = '/api/export?' + new URLSearchParams(conditions());
    byId('publish').disabled = !plan.allocated;
    if (selected) {
      selected = undefined;
      byId('ticket-detail').replaceChildren(element('p', '计划已更新，重新选择单据查看依据。'));
    }
    tickets();
    zones();
  } catch (error) {
    if (id === version) byId('status').textContent = error.message;
  }
}
byId('preview').addEventListener('submit', (event) => {event.preventDefault(); preview();});
for (const key of ['capacity','limit']) byId(key).addEventListener('input', () => {
  byId('publish').disabled = true;
  byId('status').textContent = '参数已改动，请先重算';
});
for (const key of ['zone','stage']) byId(key).addEventListener('change', () => {visible = 9; tickets(); zones();});
byId('more').addEventListener('click', () => {visible += 9; tickets();});
byId('issue').addEventListener('submit', async (event) => {
  event.preventDefault();
  if (!current || byId('publish').disabled) return;
  byId('publish').disabled = true;
  const expected = current.fingerprint;
  try {
    const response = await request('/api/plan/issue', {method:'POST', headers:{'Content-Type':'application/json'},
      body:JSON.stringify({...conditions(), fingerprint:current.fingerprint, expected:current.active, operator:byId('operator').value})});
    current.active = response.receipt.fingerprint;
    byId('status').textContent = `已签发 · 凭证 ${response.receipt.sequence} · ${response.receipt.operator}`;
  } catch (error) {byId('status').textContent = error.message;}
  finally {
    if (current?.fingerprint === expected && byId('status').textContent !== '参数已改动，请先重算') {
      byId('publish').disabled = !current.plan.allocated;
    }
  }
});
function calibrationCard(snapshot) {
  const root = byId('calibration');
  root.replaceChildren();
  const biases = snapshot.plan.calibration || [];
  if (!biases.length) {
    root.append(element('p', '本班无换探头校温记录，全部炉次沿用原温度口径。', 'secondary'));
    return;
  }
  for (const bias of biases) {
    const line = element('div', undefined, bias.trusted ? 'bias trusted' : 'bias untrusted');
    const state = bias.trusted
      ? `可信依据 ${bias.bias >= 0 ? '+' : ''}${display(bias.bias)}±${display(bias.half_width)}℃ / ${bias.pairs} 对`
      : `不可信 · ${bias.reason} / ${bias.pairs} 对`;
    line.append(element('dt', `${bias.probe} · ${bias.zone}`), element('dd', state));
    root.append(line);
  }
  if (snapshot.plan.late_calibrations) {
    root.append(element('p', `${snapshot.plan.late_calibrations} 条校温记录晚于交班截点，未纳入依据。`, 'secondary'));
  }
}
function regionGraphic(rows) {
  const scored = rows.filter((row) => row.status !== '复核');
  if (!scored.length) return element('small', '等待能耗读数');
  const value = scored.reduce((sum,row) => sum + row.prediction, 0) / scored.length;
  return element('span', display(value) + ' kWh / 炉次', 'plot-value');
}
preview(true);
