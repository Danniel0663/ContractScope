const sales = document.body.dataset.project === 'sales';
const n = new Intl.NumberFormat('es-CO', { maximumFractionDigits: 2 });
const compact = new Intl.NumberFormat('es-CO', { notation: 'compact', maximumFractionDigits: 1 });
const money = new Intl.NumberFormat('es-CO', { style: 'currency', currency: sales ? 'GBP' : 'COP', maximumFractionDigits: sales ? 2 : 0 });
const nav = document.querySelector('#views'), report = document.querySelector('#report');
let section = 0, filter = '', data;
const titles = sales ? ['Ventas', 'Clientes RFM', 'Pronóstico'] : ['Resumen', 'Departamentos', 'Modalidades', 'Entidades', 'Canalización'];
const net = 'Ventas netas GBP', amount = 'Valor del contrato COP', paid = 'Valor pagado informado COP';
const column = (row, key) => Number(row[key] ?? 0);
const sum = (rows, key) => rows.reduce((total, row) => total + column(row, key), 0);
const unique = (rows, key) => [...new Set(rows.map(row => row[key]))].sort((a,b)=>String(a).localeCompare(String(b),'es'));
function element(tag, text, className) {
  const item = document.createElement(tag);
  if (text !== undefined) item.textContent = text;
  if (className) item.className = className;
  return item;
}
function panel(title, content) {
  const section = element('section', undefined, 'panel');
  section.append(element('h2', title), content);
  return section;
}
function columns(...items) {
  const grid = element('div', undefined, 'columns');
  grid.append(...items);
  return grid;
}
function group(rows, key, ...metrics) {
  const buckets = new Map();
  for (const row of rows) {
    if (!buckets.has(row[key])) buckets.set(row[key], Object.fromEntries(metrics.map(metric => [metric, 0])));
    const bucket = buckets.get(row[key]);
    for (const metric of metrics) bucket[metric] += column(row, metric);
  }
  return [...buckets].map(([value, bucket]) => ({ [key]: value, ...bucket }));
}
function cards(items) {
  const list = element('dl', undefined, 'kpis');
  for (const [label, value] of items) {
    const item = element('div');
    item.append(element('dt', label), element('dd', value)); list.append(item);
  }
  return list;
}
function table(rows, keys, formats = {}) {
  const tag = element('table'), head = tag.createTHead().insertRow(), body = tag.createTBody();
  keys.forEach(key => { const th = element('th',key); th.scope = 'col'; head.append(th); });
  rows.forEach(row => {
    const tr = body.insertRow();
    keys.forEach(key => {
      const value = row[key];
      tr.insertCell().textContent = formats[key] ? formats[key].format(Number(value))
        : typeof value === 'number' ? n.format(value) : value ?? '';
    });
  });
  const wrap = element('div', undefined, 'tablewrap');
  wrap.tabIndex = 0; wrap.setAttribute('aria-label', 'Tabla de resultados'); wrap.append(tag);
  return wrap;
}
function bars(rows, key, metric, format) {
  const list = element('ol', undefined, 'bars');
  const high = Math.max(1, ...rows.map(row => Math.abs(column(row,metric))));
  rows.forEach(row => {
    const item = element('li'), track = element('span',undefined,'track'), fill = element('i');
    fill.style.width = 100 * Math.abs(column(row,metric)) / high + '%';
    track.setAttribute('aria-hidden','true');track.append(fill);
    item.append(element('span',row[key]),track,element('b',format.format(column(row,metric))));list.append(item);
  });
  return list;
}
function trend(rows, dimension, metric) {
  const canvas = element('canvas', undefined, 'chart');
  canvas.width = 720; canvas.height = 250;
  canvas.setAttribute('role','img');
  canvas.setAttribute('aria-label', 'Serie de '+metric+'. Valores exactos en la tabla.');
  const ctx = canvas.getContext('2d'), values = rows.map(row=>column(row,metric));
  const lo = Math.min(0,...values), hi = Math.max(1,...values);
  const x = i => 62+i*620/Math.max(1,rows.length-1);
  const y = value => 212-(value-lo)/(hi-lo)*186;
  for(let i=0;i<5;i++){
    const v=lo+(hi-lo)*i/4;
    ctx.strokeStyle='#d8e1e7'; ctx.fillStyle='#435267';ctx.font='12px system-ui';
    ctx.fillText(compact.format(v),4,y(v)+4,54);ctx.beginPath();ctx.moveTo(61,y(v));ctx.lineTo(687,y(v));ctx.stroke();
  }
  ctx.strokeStyle=sales?'#165375':'#176846';ctx.lineWidth=3;ctx.beginPath();
  values.forEach((v,i)=>i?ctx.lineTo(x(i),y(v)):ctx.moveTo(x(i),y(v)));ctx.stroke();
  ctx.textAlign='center';
  rows.forEach((row,i)=>{ctx.beginPath();ctx.arc(x(i),y(values[i]),2.5,0,2*Math.PI);ctx.stroke();
    if(rows.length<=7 || i%2===0)ctx.fillText(row[dimension],x(i),233);});
  return canvas;
}
function csv(rows, keys) {
  const quote = value => {
    let str = String(value ?? '');
    if (typeof value === 'string' && /^[\t\r ]*[=+@-]/.test(str) && !/^-?\d+(\.\d+)?$/.test(str)) str = "'"+str;
    return '"'+str.replaceAll('"','""')+'"';
  };
  const blob = new Blob(['\uFEFF', [keys,...rows.map(row=>keys.map(key=>row[key]))].map(row=>row.map(quote).join(',')).join('\n')],{type:'text/csv;charset=utf-8'});
  const link=element('a');link.href=URL.createObjectURL(blob);link.download=(sales?'sales-intelligence':'contractscope')+'.csv';
  document.body.append(link);link.click();link.remove();setTimeout(()=>URL.revokeObjectURL(link.href),1000);
}
function tools(rows, keys, label, values=[]) {
  const wrap=element('div',undefined,'toolbar');
  if(label){
    const field=element('label',label), select=element('select');
    for(const value of ['',...values]){const option=element('option',value||'Todos');option.value=value;select.append(option);}
    select.value=filter;select.onchange=()=>{filter=select.value;render();report.querySelector('select').focus();};
    field.append(select);wrap.append(field);
  }
  const button=element('button','Descargar CSV');button.type='button';button.onclick=()=>csv(rows,keys);wrap.append(button);return wrap;
}
function salesView(){
  if(section===1){
    const rows=data.Clientes,keys=Object.keys(rows[0]);
    report.append(tools(rows,keys),cards([['Clientes segmentados',n.format(sum(rows,'Clientes'))]]),panel('Clientes por segmento',bars(rows,'Segmento','Clientes',n)),panel('Detalle RFM',table(rows,keys,{[net]:money})));return;
  }
  if(section===2){
    const rows=data['Pronóstico'], metric='Ventas netas previstas GBP', scores=data['Evaluación'], keys=['Día',metric];
    report.append(tools(rows,keys),columns(panel('Pronóstico histórico a siete días',trend(rows,'Día',metric)),panel('Evaluación temporal',table(scores,Object.keys(scores[0]),{'MAE GBP':money,'RMSE GBP':money}))),panel('Pronóstico por día',table(rows,keys,{[metric]:money})));return;
  }
  const source=data.Ventas, rows=filter?source.filter(row=>row['País']===filter):source;
  const monthly=group(rows,'Mes',net).sort((a,b)=>a.Mes.localeCompare(b.Mes));
  const ranks=group(source,'País',net).sort((a,b)=>b[net]-a[net]).slice(0,8);
  const metrics=[net,'Ventas brutas GBP','Devoluciones GBP','Líneas de venta'];
  report.append(tools(monthly,['Mes',net],'País',unique(source,'País')),cards(metrics.map((key,i)=>[key,(i===3?n:money).format(sum(rows,key))])),
    columns(panel('Ventas netas por mes',trend(monthly,'Mes',net)),panel('Principales países por venta neta',bars(ranks,'País',net,money))),
    panel('Detalle mensual',table(monthly,['Mes',net],{[net]:money})));
}
function contractView(){
  const source=data['Contratación'];
  if(section===0){
    const rows=filter?source.filter(row=>row.Departamento===filter):source;
    const monthly=group(rows,'Mes','Contratos',amount,paid).sort((a,b)=>a.Mes.localeCompare(b.Mes));
    const keys=['Mes','Contratos',amount,paid];
    report.append(tools(monthly,keys,'Departamento',unique(source,'Departamento')),
      cards([['Contratos firmados',n.format(sum(rows,'Contratos'))],['Valor contratado informado',money.format(sum(rows,amount))],['Valor pagado informado',money.format(sum(rows,paid))]]),
      columns(panel('Valor contratado por mes',trend(monthly,'Mes',amount)),panel('Contratos firmados por mes',bars(monthly,'Mes','Contratos',n))),
      panel('Detalle mensual',table(monthly,keys,{[amount]:money,[paid]:money})));return;
  }
  if(section===4){
    pipelineView();
    return;
  }
  const key=['','Departamento','Modalidad','Entidad'][section], metric=section===2?'Contratos':amount, format=section===2?n:money;
  const rows=group(section===3?data.Entidades:source,key,metric).sort((a,b)=>b[metric]-a[metric]);
  report.append(tools(rows,[key,metric]),panel('Diez principales por '+(section===2?'número de contratos':'valor contratado'),bars(rows.slice(0,10),key,metric,format)),panel('Desglose completo',table(rows,[key,metric],{[metric]:format})));
}
function pipelineView(){
  const evidence = data['Verificación'];
  const phases = element('ol');
  for (const [title, description] of [
    ['SECOP II', 'Consulta por fecha de firma y recorre los contratos en orden de identificador.'],
    ['Airflow', 'Valida el conteo y la revisión del origen. Reintenta si cambian durante la lectura.'],
    ['PostgreSQL', 'Reconcilia las filas y sustituye la instantánea dentro de una transacción.'],
    ['FastAPI y Power BI', 'La API consulta la instantánea activa. El informe publica los agregados del corte.'],
  ]) {
    const item = element('li');
    item.append(element('strong', title), element('p', description));
    phases.append(item);
  }
  const details = element('div');
  details.append(cards([
    ['Filas en el origen', n.format(evidence.source_rows)],
    ['Filas cargadas', n.format(evidence.loaded_rows)],
    ['Importes inválidos', n.format(evidence.invalid_amount_fields)],
  ]));
  details.append(element('p', 'Firmas del ' + evidence.start_on + ' al ' + evidence.last_signature + ' · Revisión ' + evidence.source_revision));
  const hash = element('p', 'SHA-256 ' + evidence.snapshot_sha256);
  hash.style.overflowWrap = 'anywhere';
  details.append(hash);
  const link = element('a', 'Metodología y evidencia de las ejecuciones ↗');
  link.href = 'https://github.com/Danniel0663/ContractScope/blob/main/docs/VERIFICATION.md';
  details.append(link);
  report.append(panel('Ejecución del corte publicado', details), panel('De la fuente al informe', phases));
}
function render(){
  report.replaceChildren();nav.querySelectorAll('button').forEach((button,i)=>button.setAttribute('aria-pressed',String(i===section)));
  if(sales)salesView();else contractView();
}
try {
  const response=await fetch('./snapshot.json');if(!response.ok)throw Error('Snapshot unavailable');
  data=await response.json();titles.forEach((title,index)=>{const button=element('button',title);button.type='button';button.onclick=()=>{section=index;filter='';render();};nav.append(button);});render();
} catch(error) {
  console.error(error);report.replaceChildren(element('p','Los datos de la demo no cargaron. Recarga la página para volver a intentarlo.'));
} finally{report.setAttribute('aria-busy','false');}
