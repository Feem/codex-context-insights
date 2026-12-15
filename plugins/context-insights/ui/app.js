'use strict';
const $ = selector => document.querySelector(selector);
const main = $('#main'), dialog = $('#settings'), tooltip = $('#tooltip');
const live = !BOOT.data;
const state = {
  view: BOOT.view, range: 7, date: '', project: '', query: '', sort: 'recent',
  rank: 'tools', filter: '', group: false, limit: 16, selected: '', step: -1,
  units: 'step', delta: false, log: 'events', keyword: '', show: 50,
  prices: new Map(), auto: true, hideTitles: false, includeReviews: false
};
const partLabels = {system:'系统指令',tools:'工具定义',user:'用户消息',injected:'注入上下文',
                    skills:'技能注入',assistant:'助手与调用',results:'工具结果'};
const partColors = ['#69768e','#94a7ca','#418add','#dd9141','#b47bce','#6a5bda','#17a28c'];
const usageLabels = ['已缓存输入','未缓存输入','推理输出','其他输出'];
const colors = ['var(--violet)','var(--mint)','var(--apricot)','var(--blue)'];
const paths = {
  overview:'M3 3h7v8H3zM14 3h7v5h-7zM3 15h7v6H3zM14 12h7v9h-7z',
  session:'M3 5Q3 3 5 3H19Q21 3 21 5V15Q21 17 19 17H10L5 21V17Q3 17 3 15ZM8 8H16M8 12H13',
  fleet:'M9 3H15V9H9ZM2 16H8V22H2ZM16 16H22V22H16ZM12 9V12M5 16V12H19V16',
  refresh:'M4 11A8 8 0 0 1 18 6L21 9M21 4V9H16M20 13A8 8 0 0 1 6 18L3 15M3 20V15H8',
  config:'M4 7H10M16 7H20M4 17H7M13 17H20M10 7a3 3 0 1 0 6 0a3 3 0 1 0-6 0M7 17a3 3 0 1 0 6 0a3 3 0 1 0-6 0',
  moon:'M20 14A9 9 0 0 1 10 4A9 9 0 1 0 20 14Z', sun:'M7 12a5 5 0 1 0 10 0a5 5 0 1 0-10 0M12 2v2M2 12h2M12 20v2M20 12h2M5 5l1 1M5 19l1-1M18 18l1 1M18 6l1-1',
  search:'M17 10a7 7 0 1 0-14 0a7 7 0 1 0 14 0M15 15l6 6', arrow:'M9 5l7 7-7 7',
  back:'M20 12H4M11 5l-7 7 7 7', close:'M6 6l12 12M6 18L18 6',
  tools:'M13 7A6 6 0 0 1 20 3L16 7L17 10L20 11L23 8A6 6 0 0 1 15 15L8 22A4 4 0 0 1 3 17L10 10Z',
  token:'M12 2l9 5v10l-9 5-9-5V7ZM3 7l9 5 9-5M12 12v10',
  cache:'M4 6c0-5 16-5 16 0s-16 5-16 0V18c0 5 16 5 16 0V6M4 12c0 5 16 5 16 0',
  folder:'M3 6Q3 4 5 4H10L12 7H19Q21 7 21 9V18Q21 20 19 20H5Q3 20 3 18Z',
  chart:'M4 20V12M10 20V5M16 20V9M22 20V3', list:'M3 5h18M3 12h18M3 19h18',
  link:'M13 3H21V11M21 3L10 14M9 5H4V20H19V15', copy:'M9 9H20V21H9ZM15 6V3H4V15H6',
  date:'M4 5H20V21H4ZM4 10H20M8 3V7M16 3V7',
  info:'M12 3a9 9 0 1 0 0 18a9 9 0 1 0 0-18M12 11v5M12 7v.5',
  bolt:'M13 2 4 14h7l-1 8 10-13h-8Z'
};
const icon = (name,size=16) => `<svg width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${paths[name]}"/></svg>`;
const esc = value => String(value ?? '').replace(/[&<>"']/g,c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const tip = text => `data-tip="${esc(text)}"`;
const fmt = n => n == null ? '—' : n.toLocaleString('en-US');
const pct = (n,d) => n == null || !d ? '—' : (n/d*100).toFixed(1)+'%';
const clamp = n => Math.max(0, Math.min(100,n));
const sum = arr => arr.reduce((a,b)=>a+b,0);
const short = n => {
  if (n == null) return '—';
  if (n < 0) return '−' + short(-n);
  for (const [limit,unit] of [[1e9,'B'],[1e6,'M'],[1e3,'K']])
    if (n >= limit) return +(n/limit).toFixed(n>=limit*10?1:2)+unit;
  return fmt(n);
};
const signed = n => (n>0?'+':'')+short(n);
const pad = n => String(n).padStart(2,'0');
function key(ts) {
  const d=new Date(ts);
  return `${d.getFullYear()}-${pad(d.getMonth()+1)}-${pad(d.getDate())}`;
}
const hour = ts => ts ? new Date(ts).toTimeString().slice(0,8) : '—';
const when = ts => ts ? key(ts).slice(5).replace('-','/')+' '+hour(ts).slice(0,5) : '—';
const prettyDate = k => k.slice(5).replace('-','/');
const label = row => (!state.hideTitles && row.title) || row.agent || (row.parent?'子 Agent ':'会话 ')+row.id.slice(-8);
const empty = text => `<div class="empty">${esc(text)}</div>`;
const mark = color => `<i class="dot" style="--dot:${color}"></i>`;
const btn = (action,value,text,cls='',extra='') => `<button type="button" data-action="${action}" data-value="${esc(value)}" class="${cls}" ${extra}>${text}</button>`;
const iconBtn = (action,name,text,cls='') => btn(action,'',icon(name,17),'icon '+cls,`aria-label="${esc(text)}" ${tip(text)}`);
const tabs = (action,options,current) => `<div class="switch">${Object.entries(options).map(([v,t])=>btn(action,v,t,v===String(current)?'on':'',`aria-pressed="${v===String(current)}"`)).join('')}</div>`;
const select = (id,options,value,caption) => `<select aria-label="${caption}" id="${id}">${options.map(([v,t])=>`<option value="${esc(v)}" ${v===value?'selected':''}>${esc(t)}</option>`).join('')}</select>`;
const search = (id,placeholder,value) => `<label class="search">${icon('search',15)}<input type="search" id="${id}" aria-label="${placeholder}" placeholder="${placeholder}" value="${esc(value)}"></label>`;
let data, raw, byId, dates, busy=false, lastOk=0, toastTimer;
function dayKeys(n) {
  const date=new Date(live ? Date.now() : data.now);
  date.setHours(12,0,0,0);
  return Array.from({length:n},(_,i)=>key(new Date(date.getFullYear(),date.getMonth(),date.getDate()+i+1-n)));
}
function ingest(next) {
  raw=next;
  data={...raw,sessions:raw.sessions.filter(r=>!r.review || state.includeReviews || r.id===raw.current)};
  byId=new Map(data.sessions.map(r=>[r.id,r]));
  dates=dayKeys(56);
  for(const r of data.sessions) {
    for(const list of [r.steps,r.tools,r.skills,r.events]) for(const item of list) item.day=key(item.ts);
    r.lastDay=key(r.updated);
    r.total=sum(r.steps.map(s=>s.total));
  }
  if(!byId.has(state.selected)) {
    state.selected=data.current || data.sessions[0]?.id || '';
    state.step=-1;
  }
}
function stats(rows,days) {
  const include = a=> !days || days.has(a.day);
  const tally = {total:0,input:0,cached:0,output:0,reasoning:0,turns:0,calls:0,requests:0,amount:0,priced:0,items:[]};
  for (const row of rows) {
    const steps=days?row.steps.filter(include):row.steps;
    const tools=days?row.tools.filter(include):row.tools;
    const skills=days?row.skills.filter(include):row.skills;
    if(days && !steps.length && !tools.length && !skills.length && (row.steps.length || !days.has(row.lastDay))) continue;
    let total=0;
    for(const s of steps) {
      total+=s.total;
      for(const field of ['input','cached','output','reasoning']) tally[field]+=s[field];
      const rates=state.prices.get(s.model);
      if(rates) {
        tally.priced++;
        tally.amount+=((s.input-s.cached)*rates[0]+s.cached*rates[1]+s.output*rates[2])/1e6;
      }
    }
    const turns=new Set(steps.map(s=>s.turn).filter(Boolean)).size;
    tally.total+=total; tally.turns+=turns; tally.calls+=tools.length; tally.requests+=steps.length;
    tally.items.push({row,total,tools,skills,turns,requests:steps.length});
  }
  return tally;
}
function daily(rows) {
  const index=new Map(dates.map(d=>[d,{day:d,total:0,input:0,cached:0,output:0,requests:0,active:0,calls:0,amount:0,priced:0}]));
  for(const r of rows) {
    const seen=new Set();
    for(const s of r.steps) {
      const day=index.get(s.day);
      if(!day) continue;
      seen.add(day);
      for(const field of ['total','input','cached','output']) day[field]+=s[field];
      day.requests++;
      const rates=state.prices.get(s.model);
      if(rates) {
        day.priced++;
        day.amount+=((s.input-s.cached)*rates[0]+s.cached*rates[1]+s.output*rates[2])/1e6;
      }
    }
    for(const t of r.tools) {
      const d=index.get(t.day);
      if(d) { d.calls++; seen.add(d); }
    }
    for(const t of r.skills) if(index.has(t.day)) seen.add(index.get(t.day));
    if(!r.steps.length && index.has(r.lastDay)) seen.add(index.get(r.lastDay));
    for(const d of seen) d.active++;
  }
  return [...index.values()];
}
const money = stats => stats.priced && stats.priced===stats.requests ? '$'+stats.amount.toFixed(2) : '';
function header() {
  $('#tabs').innerHTML=Object.entries({overview:'总览',session:'会话详情',fleet:'Agent 编队'}).map(([name,text])=>
    btn('view',name,icon(name)+text,state.view===name?'active':'',state.view===name?'aria-current="page"':'')).join('');
  $('#actions').innerHTML=`<span class="sync" id="sync"></span>${live?iconBtn('refresh','refresh','刷新本机数据'):''}
    ${iconBtn('theme',document.body.classList.contains('night')?'sun':'moon','切换明暗主题')}
    ${iconBtn('config','config','显示与模型单价')}`;
  syncStatus();
}
function syncStatus(failed=false) {
  const el=$('#sync');
  if(el) el.innerHTML=`<i class="signal ${failed?'off':''}"></i>${failed?'连接已断开':data.demo?'演示数据':live?(state.auto?'实时 ':'手动 ')+hour(lastOk):'快照 '+when(data.now)}`;
}
function sparkline(values,color) {
  const max=Math.max(...values,1);
  const pts=values.map((v,i)=>[i*94/(values.length-1),30-v/max*26]);
  const path=pts.map(p=>p.join(',')).join(' ');
  return `<svg class="spark" viewBox="-2 0 98 34" preserveAspectRatio="none" aria-hidden="true" style="color:${color}"><path d="M0 33 L${path} L94 33Z" fill="currentColor" opacity=".09"/><polyline points="${path}" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round"/><circle cx="94" cy="${pts.at(-1)[1]}" r="2" fill="currentColor"/></svg>`;
}
function kpis(s,week) {
  const price=money(s);
  const fields=[
    ['token','累计 Token',short(s.total),price?'估算 '+price:fmt(s.requests)+' 次请求',week.map(d=>d.total),fmt(s.total)+' tokens，含重复输入与缓存'],
    ['cache','缓存命中率',pct(s.cached,s.input),short(s.cached)+' 缓存输入',week.map(d=>d.input?d.cached/d.input:0),'缓存输入 ÷ 全部输入'],
    ['session','活跃会话',fmt(s.items.length),fmt(s.turns)+' 轮对话',week.map(d=>d.active),'包括独立记录的子 Agent'],
    ['tools','工具调用',fmt(s.calls),fmt(sum(s.items.map(i=>i.skills.length)))+' 次技能注入',week.map(d=>d.calls),'从会话日志识别的调用']
  ];
  return `<section class="panel kpis">${fields.map(([ic,name,value,desc,points,hint],i)=>`<div class="kpi" ${tip(hint+' · 折线为近 7 天')}>
    <div><div class="metric">${icon(ic)}${name}</div><strong>${value}</strong><small>${desc}</small></div>${sparkline(points,colors[i])}</div>`).join('')}</section>`;
}
function trend(week) {
  const max=Math.max(1,...week.map(d=>d.total));
  const withPrice=week.some(d=>money(d));
  const scale=Math.max(.01,...week.map(d=>d.amount));
  return `<section class="panel trend"><div class="section-title"><h2>每日用量</h2><small>近 7 天</small></div>
    <div class="legend">${mark(colors[0])}输入 ${mark(colors[1])}输出 ${withPrice?mark(colors[2])+'估算费用':''}</div>
    <div class="bars">${week.map(d=>{
      const info=`${d.day}\n输入  ${fmt(d.input)}\n输出  ${fmt(d.output)}\n${fmt(d.requests)} 次请求  ${money(d)}`;
      const size=d.total/max*78;
      return btn('day',d.day,`<span class="bar-wrap" style="height:${size}%">
        <span class="bar-label">${short(d.total)}</span>
        <span class="bar" style="background:linear-gradient(to top,var(--violet) ${d.total?d.input/d.total*100:0}%,var(--mint) 0)"></span>
        ${withPrice&&money(d)?`<i style="height:${d.amount/scale*78/(size||1)*100}%"></i>`:''}</span><small>${prettyDate(d.day)}</small>`,
        d.day===state.date?'chosen':'',tip(info));
    }).join('')}</div></section>`;
}
function heat(days) {
  const max=Math.max(1,...days.map(d=>d.total));
  const names='日一二三四五六';
  const cells=days.map(d=>{
    const level=d.total ? Math.max(1,Math.ceil(Math.sqrt(d.total/max)*4)) : 0;
    return btn('day',d.day,'',`heat-${level} ${d.day===state.date?'chosen':''}`,
      `aria-label="${d.day}" ${tip(d.day+'\n'+fmt(d.total)+' tokens · '+d.active+' 个会话')}`);
  }).join('');
  const weekdays=days.slice(0,7).map(d=>`<span>${names[new Date(d.day+'T12:00:00').getDay()]}</span>`).join('');
  return `<section class="panel heat"><div class="section-title"><h2>活动热力图</h2><small>近 8 周</small></div>
    <div class="calendar"><div class="weekdays">${weekdays}</div><div class="cells">${cells}</div></div>
    <div class="heat-legend"><span>活跃 ${days.filter(d=>d.active).length} 天</span>少 ${[0,1,2,3,4].map(i=>`<i class="heat-${i}"></i>`).join('')} 多</div></section>`;
}
function distribution(s) {
  const values=[s.cached,Math.max(0,s.input-s.cached),s.reasoning,Math.max(0,s.output-s.reasoning)];
  const total=sum(values);
  let at=0;
  const stops=values.map((v,i)=>`${colors[i]} ${at}% ${at+=v/(total||1)*100}%`);
  return `<section class="panel composition"><div class="section-title"><h2>Token 构成</h2>
    <span ${tip('缓存包含在输入中，推理包含在输出中。此处按互斥项拆分。')}>${icon('info')}</span></div>
    <div class="pie-body"><div class="donut" style="background:${total?'conic-gradient('+stops.join(',')+')':'var(--line)'}">
    <div><b>${short(total)}</b><small>Tokens</small></div></div>
    <div class="breakdown">${usageLabels.map((l,i)=>`<div ${tip(l+'  '+fmt(values[i])+' · '+pct(values[i],total))}>${mark(colors[i])}${l}<b>${short(values[i])}</b></div>`).join('')}</div></div></section>`;
}

function meter(row) {
  const ratio=row.window && row.used!=null ? row.used/row.window*100 : null;
  return `<div class="meter" ${tip('最近上报占用 / 窗口容量\n'+fmt(row.used)+' / '+fmt(row.window))}>
    <span class="track"><i class="${ratio>=85?'high':''}" style="width:${clamp(ratio||0)}%"></i></span><b>${pct(row.used,row.window)}</b></div>`;
}
function stack(parts) {
  const total=sum(Object.values(parts));
  return `<div class="stack">${Object.keys(partLabels).map((k,i)=>`<i style="background:${partColors[i]};width:${100*parts[k]/(total||1)}%" ${tip(partLabels[k]+'  ≈ '+fmt(parts[k]))}></i>`).join('')}</div>`;
}
const rankKey = t=>state.rank==='commands'?t.command:t.name;
const entries = item=>state.rank==='skills'?item.skills:item.tools;
function rankings(items) {
  const map=new Map();
  for(const item of items) for(const t of entries(item)) {
    const k=rankKey(t);
    if(!k) continue;
    if(!map.has(k)) map.set(k,{name:k,count:0,time:0});
    const rec=map.get(k);
    rec.count++; rec.time=Math.max(t.ts,rec.time);
  }
  const top=[...map.values()].sort((a,b)=>b.count-a.count);
  return `<section class="panel ranking"><div class="section-title"><h2>调用排行</h2>
    ${tabs('rank',{tools:'工具',skills:'技能',commands:'程序'},state.rank)}</div>
    <div class="ranklist">${top.length?top.map((t,i)=>btn('filter',t.name,
      `<span>${String(i+1).padStart(2,'0')}</span><div><div class="row"><b class="clip">${esc(t.name)}</b><b>${fmt(t.count)}</b></div>
        <span class="track"><i style="width:${t.count/top[0].count*100}%"></i></span></div>`,
      state.filter===t.name?'on':'',tip(t.name+'\n最近一次  '+when(t.time)))).join(''):empty('此范围暂无记录')}</div></section>`;
}
function sessionTable(items) {
  const query=state.query.trim().toLowerCase();
  let list=items.filter(i=>(!state.filter || entries(i).some(t=>rankKey(t)===state.filter)) &&
    [label(i.row),i.row.id,i.row.project,i.row.model,i.row.agent].some(k=>k.toLowerCase().includes(query)));
  const sortFn={recent:i=>i.row.updated,total:i=>i.total,window:i=>i.row.used||0}[state.sort];
  list.sort((a,b)=>sortFn(b)-sortFn(a));
  if(state.group) list.sort((a,b)=>a.row.project.localeCompare(b.row.project));
  let last=null;
  const rows=list.slice(0,state.limit).map(({row:r,total,turns,requests})=>{
    const project=r.project||'未知工作区';
    const section=state.group && last!==project?`<div class="group">${icon('folder',15)}${esc(project)}</div>`:'';
    last=project;
    const status=r.id===data.current?'<em>当前</em>':r.review?'<em>审核</em>':r.parent?'<em class="child">Agent</em>':'';
    return section+btn('session',r.id,`<div class="identity"><div class="row"><b class="clip" ${tip(label(r))}>${esc(label(r))}</b>${status}</div>
      <small class="clip">${esc(state.group?r.model:project)} · ${when(r.updated)}</small></div>
      <div class="num" ${tip('所选范围  '+fmt(total)+' tokens')}>${short(total)}<small>${turns} 轮 · ${requests} 步</small></div>
      ${meter(r)}${icon('arrow',14)}`,'session-row');
  }).join('');
  return `<section class="panel sessions"><div class="section-title"><h2>会话 <small>${list.length}</small></h2>
    ${search('query','搜索会话、项目、模型',state.query)}
    ${select('sort',[['recent','最近活跃'],['total','Token 用量'],['window','窗口占用量']],state.sort,'排序')}
    ${iconBtn('group','folder','按工作区分组',state.group?'on':'')}</div>
    ${state.filter?btn('filter',state.filter,esc(state.filter)+icon('close',13),'tag'):''}
    <div class="session-head"><span>会话 / 工作区</span><span>范围内用量</span><span>最近窗口占用</span><span></span></div>
    ${rows||empty('没有符合筛选条件的会话')}
    ${state.limit<list.length?btn('more','','再显示 '+Math.min(16,list.length-state.limit)+' 个会话','more'):''}
    </section>`;
}
function overview() {
  const projects=[...new Set(data.sessions.map(r=>r.project).filter(Boolean))].sort();
  const rows=data.sessions.filter(r=>!state.project||state.project===r.project);
  const activity=daily(rows);
  const scope=new Set(state.date?[state.date]:dates.slice(-state.range));
  const s=stats(rows,scope), week=activity.slice(-7);
  const span=state.date || (state.range===1 ? dates.at(-1) : dates.at(-state.range)+' 至 '+prettyDate(dates.at(-1)));
  return `<div class="controls row">
    ${tabs('range',{1:'今天',7:'近 7 天',30:'近 30 天'},state.date?'':state.range)}
    ${state.date?btn('day',state.date,icon('date',14)+state.date+icon('close',13),'tag'):`<small class="timeframe">${span}</small>`}
    <div class="grow"></div>
    ${select('project',[['','全部工作区'],...projects.map(p=>[p,p])],state.project,'工作区')}
    ${data.current?btn('current','',icon('bolt',15)+'当前会话','primary'):''}
    </div>
    ${kpis(s,week)}
    <div class="charts">${trend(week)}${heat(activity)}${distribution(s)}</div>
    <div class="lower">${sessionTable(s.items)}${rankings(s.items)}</div>`;
}
function picker(row) {
  return `<div class="controls picker row">${iconBtn('home','back','返回总览')}
    ${select('selected',data.sessions.map(r=>[r.id,(r.id===data.current?'当前 · ':'')+label(r)+' · '+r.id.slice(-6)]),row.id,'选择会话')}
    ${iconBtn('copy','copy','复制会话 ID')}
    <div class="grow"></div>
    ${!data.demo?`<a class="primary" href="codex://threads/${encodeURIComponent(row.id)}" rel="noreferrer">${icon('link',14)}打开对话</a>`:''}
    </div>${!data.current?'<p class="notice">未关联当前线程，已按最近活动列出可选会话。</p>':''}`;
}
function usageCard(row,step,previous) {
  const used=step?step.total:row.used, cap=step?step.window:row.window;
  const hint=used==null?'尚无有效记录':cap?'剩余 '+fmt(Math.max(0,cap-used)):'窗口容量未知';
  const parts=step?step.parts:row.parts;
  const total=sum(Object.values(parts));
  const changed=previous && state.step>=0;
  return `<section class="panel context">
    <div class="section-title"><h2>${step?'第 '+(state.step+1)+' 步':'最近窗口占用'}</h2><small>${hint}</small></div>
    <div class="window"><strong>${pct(used,cap)}</strong><span>${fmt(used)} / ${fmt(cap)}</span></div>
    <span class="track"><i class="${used&&cap&&used/cap>.85?'high':''}" style="width:${clamp(cap&&used?used/cap*100:0)}%"></i></span>
    <div class="section-title"><h3>可见文本组成</h3><small ${tip('按文本长度独立估算，不含加密内容或图片。与上报的窗口用量可能不同。')}>估算 ${icon('info',13)}</small></div>
    ${stack(parts)}
    <div class="parts">${Object.keys(partLabels).map((k,i)=>{
      const delta=changed?parts[k]-previous.parts[k]:0;
      return `<div ${tip('约 '+fmt(parts[k])+' tokens · '+pct(parts[k],total))}>${mark(partColors[i])}${partLabels[k]}
        <span class="grow"></span>${delta?`<small class="${delta>0?'inc':'dec'}">${signed(delta)}</small>`:''}<b>${short(parts[k])}</b></div>`;
    }).join('')}</div>
    <p class="muted">按可见文本长度估算，未计图片和加密内容。${changed?'增减值相对上一步。':''}</p></section>`;
}
function timeline(row) {
  const all=row.steps;
  if(!all.length) return `<section class="panel timeline"><h2>上下文时间线</h2>${empty('暂无用量记录')}</section>`;
  const groups=[];
  all.forEach((s,i)=>{
    if(state.units==='turn' && groups.at(-1)?.s.turn===s.turn) {
      groups.at(-1).s=s; groups.at(-1).index=i;
    } else groups.push({s,index:i});
  });
  const current=state.step===-1?all.length-1:state.step;
  const selected=all[current];
  const peak=all.reduce((best,s,i)=>i && s.total-all[i-1].total>best.change ?
    {index:i,change:s.total-all[i-1].total}:best,{index:-1,change:0});
  let insight='';
  if(peak.index!==-1 && state.step===-1) {
    insight=btn('peak',peak.index,icon('chart',14)+'第 '+(peak.index+1)+' 步增长最多，增加 '+fmt(peak.change)+' Token'+icon('arrow',13),'insight');
  } else if(current>0) {
    const before=all[current-1];
    const changes=Object.keys(partLabels).map(k=>[k,selected.parts[k]-before.parts[k]]).sort((a,b)=>Math.abs(b[1])-Math.abs(a[1]));
    const [k,diff]=changes[0];
    insight=`<span class="insight">较上一步 ${signed(selected.total-before.total)} Token${diff?'，可见文本中'+partLabels[k]+'变化最大（约 '+signed(diff)+'）':''}</span>`;
  }
  let prev=0, last=0;
  groups.forEach(g=>{
    g.delta=g.s.total-prev;
    g.compact=row.events.some(e=>e.kind==='compact' && e.ts>last && e.ts<=g.s.ts);
    prev=g.s.total; last=g.s.ts;
  });
  const max=groups.reduce((m,g)=>Math.max(m,state.delta?Math.abs(g.delta):g.s.total),1);
  const bars=groups.map(({s,index,delta,compact},i)=>{
    const active=current<=index && current>(groups[i-1]?.index??-1);
    const height=Math.max(1,Math.abs(state.delta?delta:s.total)/max*(state.delta?44:88));
    const text=(state.units==='step'?'第 '+(index+1)+' 步':'第 '+s.turn+' 轮末')+' · '+hour(s.ts);
    const info=text+'\n占用 '+fmt(s.total)+'  ·  变化 '+signed(delta)+(compact?'\n发生压缩':'');
    return btn('step',index,`${compact?'<span>压</span>':''}<i style="height:${height}%;${state.delta?(delta<0?'top:50%;background:var(--mint)':'bottom:50%'):'bottom:0'}"></i>`,
      active?'selected':'',`aria-label="${esc(text)}" ${tip(info)}`);
  }).join('');
  return `<section class="panel timeline">
    <div class="section-title"><h2>上下文时间线</h2>${tabs('units',{step:'逐步',turn:'逐轮'},state.units)}${tabs('delta',{no:'占用',yes:'增量'},state.delta?'yes':'no')}</div>
    <div class="axis"><small>${short(max)}</small><small>${state.delta?'0':short(max/2)}</small><small>${state.delta?'−'+short(max):'0'}</small></div>
    <div class="plot" id="plot"><div class="columns" style="min-width:${groups.length*9}px">${bars}</div></div>
    <div class="axis-x"><small>${when(all[0].ts)}</small><small>${when(all.at(-1).ts)}</small></div>
    <div class="step-data"><div class="row"><b>第 ${selected.turn} 轮 · 第 ${current+1} 步</b><small>${hour(selected.ts)}</small>
       <div class="grow"></div>${btn('step',-1,'跟随最新',state.step<0?'on':'')}</div>
       <div class="step-numbers">${[['输入',selected.input],['缓存',selected.cached],['输出',selected.output],['推理',selected.reasoning]].map(([l,v])=>`<div><small>${l}</small><b>${fmt(v)}</b></div>`).join('')}</div>
    </div>
    ${insight}
    <p class="muted">${esc(selected.model||'模型未知')} · ${state.units==='step'?'选中柱子查看该步组成':'每轮以最后一次请求为准'} · “压”标记压缩后的首个采样。</p></section>`;
}
function logView(row) {
  const events=[...row.events,...row.skills.map(s=>({...s,label:'加载技能 · '+s.name}))].sort((a,b)=>a.ts-b.ts);
  const outputs=row.tools.filter(t=>t.resultTokens).sort((a,b)=>a.resultTokens-b.resultTokens);
  const list={events,tools:row.tools,files:row.tools.filter(t=>t.action),commands:row.tools.filter(t=>t.command),outputs}[state.log];
  const names={completed:'完成',failed:'失败',unknown:'未知',pending:'待确认'};
  const filtered=list.filter(t=>[t.label,t.name,t.file,t.command,names[t.status],t.action].join(' ').toLowerCase().includes(state.keyword.toLowerCase())).reverse();
  const lines=filtered.slice(0,state.show).map(t=>{
    const index=row.steps.findIndex(s=>s.ts>=t.ts);
    return btn('logstep',index,`<small>${when(t.ts)}</small><b class="clip">${esc(t.label||[t.command||t.name,t.action,t.file].filter(Boolean).join(' · '))}</b>
      <small class="${t.status==='failed'?'inc':''}">${state.log==='outputs'?'≈ '+short(t.resultTokens)+' tokens':(names[t.status]||'')+(t.ms==null?'':' '+fmt(t.ms)+' ms')}</small><small>${index<0?'—':'#'+(index+1)}</small>`,'log-line',index<0?'disabled':tip('查看此时间及之后的首条用量记录'));
  }).join('');
  return `<section class="panel logs"><div class="section-title">
    ${tabs('log',{events:'事件',tools:'工具',commands:'程序',files:'文件',outputs:'大输出'},state.log)}
    <small>${filtered.length} 条</small><div class="grow"></div>${search('keyword','筛选活动',state.keyword)}</div>
    ${state.log==='outputs'?'<p class="muted">按工具返回文本的估算 Token 数排序。包含压缩前的历史调用，组合调用的输出可能合并计入一项。</p>':''}
    ${lines||empty('没有匹配的活动')}
    ${state.show<filtered.length?btn('show','','显示更多','more'):''}</section>`;
}
function session(row) {
  const s=stats([row]);
  const selected=row.steps[state.step], previous=row.steps[state.step-1];
  return picker(row)+`<section class="panel session-summary">
    <div><h2>${esc(label(row))}</h2><small>${esc(row.project)} · ${esc(row.model)} · ${when(row.updated)}</small></div>
    ${[['累计 Token',short(s.total)],['缓存命中',pct(s.cached,s.input)],['轮次 / 步数',row.turns+' / '+s.requests],['工具调用',s.calls],['压缩次数',row.events.filter(e=>e.kind==='compact').length]].map(([l,v])=>`<div><small>${l}</small><b>${v}</b></div>`).join('')}
    </section><div class="details">${usageCard(row,selected,previous)}${timeline(row)}</div>${logView(row)}`;
}
function fleet(row) {
  let root=row;
  const seen=new Set();
  while(byId.has(root.parent) && !seen.has(root.parent)) {
    seen.add(root.id); root=byId.get(root.parent);
  }
  const family=[], visited=new Set();
  function visit(r,level) {
    if(visited.has(r.id)) return;
    visited.add(r.id);
    family.push({r,level});
    for(const child of data.sessions) if(child.parent===r.id) visit(child,level+1);
  }
  visit(root,0);
  const s=stats(family.map(f=>f.r));
  const start=Math.min(...family.map(f=>f.r.started));
  const end=Math.max(...family.map(f=>f.r.updated));
  const offset=ts=>clamp((ts-start)/Math.max(1,end-start)*100);
  const agentName=r=>r.review?'系统审核':r.agent || (r===root?'主会话':r.id.slice(-8));
  return picker(row)+`<section class="panel family"><div class="section-title"><h2>Agent 编队</h2>
    <small>${family.length} 个成员 · ${s.requests} 步 · ${short(s.total)} Tokens</small></div>
    ${family.map(({r,level})=>btn('session',r.id,`<div class="identity" style="padding-left:${Math.min(level,4)*17}px">
      <div class="row">${level?'↳ ':icon('fleet')}<b class="clip">${esc(agentName(r))}</b>${r===row?'<em>已选</em>':''}</div>
      <small class="clip">${esc(label(r))} · ${esc(r.model)}</small></div>
      <div class="num">${short(r.total)}<small>${r.steps.length} 步</small></div><div>${meter(r)}${stack(r.parts)}</div>${icon('arrow',14)}`,'session-row')).join('')}
    ${family.length===1?empty('本机日志中未发现关联的子 Agent'):''}</section>
    <section class="panel lanes"><div class="section-title"><h2>协作时间线</h2><small>${when(start)} — ${when(end)}</small></div>
      ${family.map(({r})=>btn('session',r.id,`<b class="clip">${esc(agentName(r))}</b>
        <div><span style="left:${offset(r.started)}%;width:${Math.max(0,offset(r.updated)-offset(r.started))}%"></span>
          ${r.steps.map(t=>`<i style="left:${offset(t.ts)}%" ${tip(when(t.ts)+' · '+fmt(t.total)+' tokens')}></i>`).join('')}</div>`,'lane')).join('')}
      <p class="muted">色带表示首尾记录的时间跨度，竖线表示模型请求。点击成员查看会话详情。</p></section>`;
}

function render() {
  const plot=$('#plot');
  const scroll=plot?.scrollLeft, ranking=$('.ranklist')?.scrollTop;
  const active=document.activeElement, input=active?.tagName==='INPUT'?active:null;
  const pos=input?.selectionStart;
  tooltip.hidden=true;
  header();
  const row=byId.get(state.selected);
  if(!row && state.view!=='overview') state.view='overview';
  main.innerHTML=(state.view==='overview'?overview():state.view==='session'?session(row):fleet(row))+
    `<footer>${data.demo?'合成示例 · ':''}${live?'仅限本机 · 只读':'离线快照'} · ${data.sessions.length} 份会话记录 · ${data.unreadable} 份未解析 · 跳过 ${sum(data.sessions.map(r=>r.skipped))} 行
    ${btn('config','',icon('info',14)+'统计口径','quiet')}</footer>`;
  if(input && input.id && $('#'+input.id)) {
    const next=$('#'+input.id);
    next.focus({preventScroll:true});
    if(pos!=null) next.setSelectionRange(pos,pos);
  }
  if($('.ranklist')) $('.ranklist').scrollTop=ranking||0;
  if($('#plot')) {
    const area=$('#plot');
    area.scrollLeft=scroll??area.scrollWidth;
    const chosen=area.querySelector('.selected');
    if(chosen) {
      const x=chosen.getBoundingClientRect().left-area.getBoundingClientRect().left;
      if(x<0 || x>=area.clientWidth-6) area.scrollLeft+=x-area.clientWidth/2;
    }
  }
}
function settings() {
  const models=[...new Set(data.sessions.flatMap(r=>r.steps.map(s=>s.model)).filter(Boolean))].sort();
  dialog.innerHTML=`<form id="prefs"><div class="section-title"><h2 id="settingTitle">显示与统计</h2>${iconBtn('close','close','关闭')}</div>
    ${live?`<label><input type="checkbox" id="auto" ${state.auto?'checked':''}> 每 15 秒刷新</label>`:''}
    <label><input type="checkbox" id="hide" ${state.hideTitles?'checked':''}> 隐藏会话标题</label>
    <label><input type="checkbox" id="reviews" ${state.includeReviews?'checked':''}> 包含系统审核线程（${raw.sessions.filter(r=>r.review).length}）</label>
    <h3>模型单价 <small>美元 / 百万 Token</small></h3>
    <p>可选。仅用于本次页面的费用估算。所选范围内所有请求均有对应单价时才显示总费用。</p>
    <div class="rate-grid"><span>模型</span><span>非缓存输入</span><span>缓存输入</span><span>输出</span>
    ${models.map(m=>`<b class="clip" ${tip(m)}>${esc(m)}</b>${[0,1,2].map((i)=>`<input type="number" min="0" max="1000000" step="any" aria-label="${esc(m)} ${['非缓存输入','缓存输入','输出'][i]}" placeholder="—" value="${state.prices.get(m)?.[i]??''}">`).join('')}`).join('')}</div>
    <h3>统计口径</h3>
    <p>按本地自然日汇总请求与调用，包含子 Agent。模型重复读取的上下文会多次计入累计用量。缓存计入输入，推理计入输出。工具、文件与技能来自日志可识别的活动，可能不完整。</p>
    <p>窗口占用取最近一次上报的请求总量。文本估算按每 4 个 ASCII 字符、每个其他字符约 1 Token 计算。加密内容、图片以及未写入日志的项目无法还原。</p>
    <button class="primary" type="submit">应用设置</button></form>`;
  dialog.showModal();
  $('#prefs').onsubmit=event=>{
    event.preventDefault();
    const inputs=[...dialog.querySelectorAll('input[type=number]')], prices=new Map();
    for(const [idx,m] of models.entries()) {
      const rates=inputs.slice(idx*3,idx*3+3);
      if(rates.some(r=>r.value!=='') && rates.some(r=>r.value==='')) {
        const field=rates.find(r=>r.value==='');
        field.setCustomValidity('请填写该模型的三项单价，或全部留空');
        field.reportValidity();
        field.oninput=()=>field.setCustomValidity('');
        return;
      }
      if(rates.every(r=>r.value!=='')) prices.set(m,rates.map(r=>Number(r.value)));
    }
    state.prices=prices;
    state.auto=$('#auto')?.checked??false;
    state.hideTitles=$('#hide').checked;
    state.includeReviews=$('#reviews').checked;
    if(!state.includeReviews && !raw.sessions.some(r=>!r.review && r.project===state.project)) state.project='';
    ingest(raw);
    dialog.close(); render();
  };
}
function notify(text) {
  const node=$('#toast');
  node.textContent=text; node.hidden=false;
  clearTimeout(toastTimer); toastTimer=setTimeout(()=>node.hidden=true,2800);
}
async function refresh(manual=false) {
  if(!live||busy) return;
  busy=true;
  try {
    const res=await fetch('data',{cache:'no-store',headers:{'X-Insights-Version':String(data?.now||0)}});
    if(!res.ok) throw Error('获取本机会话失败');
    lastOk=Date.now();
    if(res.status!==204) {
      ingest(await res.json());
      if(state.step>=(byId.get(state.selected)?.steps.length||0)) state.step=-1;
      render();
    } else if(dates.at(-1)!==key(lastOk)) {
      dates=dayKeys(56); render();
    } else syncStatus();
    if(manual) notify('已刷新本机记录');
  } catch(error) {
    if(!data) main.innerHTML=empty('无法读取会话，请检查本机服务和日志目录。')+btn('refresh','','重新连接','primary');
    else {
      syncStatus(true);
      if(manual) notify('连接失败，请重新打开上下文洞察');
    }
    console.error(error);
  } finally { busy=false; }
}
function choose(id) {
  Object.assign(state,{selected:id,step:-1,keyword:'',log:'events',show:50});
}
function navigate(view) {
  state.view=view; window.scrollTo(0,0);
}
document.addEventListener('click',async ev=>{
  const control=ev.target.closest('[data-action]');
  if(!control) return;
  const {action,value}=control.dataset;
  switch(action) {
    case 'view': navigate(value); break;
    case 'home': navigate('overview'); break;
    case 'refresh': return refresh(true);
    case 'config': return settings();
    case 'close': return dialog.close();
    case 'theme': document.body.classList.toggle('night'); return header();
    case 'range': Object.assign(state,{range:+value,date:'',limit:16,filter:''}); break;
    case 'day': Object.assign(state,{date:state.date===value?'':value,limit:16,filter:''}); break;
    case 'group': state.group=!state.group; break;
    case 'rank': Object.assign(state,{rank:value,filter:'',limit:16}); break;
    case 'filter': state.filter=state.filter===value?'':value; state.limit=16; break;
    case 'more': state.limit+=16; break;
    case 'session': case 'current': choose(value||data.current); navigate('session'); break;
    case 'step': state.step=+value; break;
    case 'peak': case 'logstep': state.units='step'; state.step=+value; break;
    case 'units': state.units=value; state.step=-1; break;
    case 'delta': state.delta=value==='yes'; break;
    case 'log': Object.assign(state,{log:value,keyword:'',show:50}); break;
    case 'show': state.show+=50; break;
    case 'copy':
      try { await navigator.clipboard.writeText(state.selected); notify('已复制会话 ID'); }
      catch { notify(state.selected); }
      return;
    default: return;
  }
  render();
  if(action==='logstep') $('.timeline')?.scrollIntoView({block:'center'});
  if(action==='filter' && innerWidth<900) $('.sessions')?.scrollIntoView({block:'start'});
});
main.addEventListener('change',ev=>{
  const {id,value}=ev.target;
  if(id==='selected') choose(value);
  else if(id==='project') Object.assign(state,{project:value,filter:'',limit:16});
  else if(id==='sort') state.sort=value;
  else return;
  render();
});
main.addEventListener('input',ev=>{
  const {id,value}=ev.target;
  if(id!=='query' && id!=='keyword' || ev.isComposing) return;
  state[id]=value; state.limit=16; state.show=50; render();
});
main.addEventListener('compositionend',ev=>{
  if(['query','keyword'].includes(ev.target.id)) {
    state[ev.target.id]=ev.target.value; render();
  }
});
document.addEventListener('pointermove',ev=>{
  const anchor=ev.target.closest('[data-tip]');
  if(!anchor || dialog.open || ev.pointerType==='touch') { tooltip.hidden=true; return; }
  tooltip.textContent=anchor.dataset.tip;
  tooltip.hidden=false;
  tooltip.style.left=Math.max(5,Math.min(ev.clientX+12,innerWidth-tooltip.offsetWidth-8))+'px';
  tooltip.style.top=(ev.clientY+tooltip.offsetHeight+16>innerHeight?ev.clientY-tooltip.offsetHeight-10:ev.clientY+14)+'px';
});
document.addEventListener('pointerleave',()=>tooltip.hidden=true);
document.addEventListener('scroll',()=>tooltip.hidden=true,true);
document.addEventListener('keydown',ev=>{ if(ev.key==='Escape') tooltip.hidden=true; });
if(matchMedia('(prefers-color-scheme: dark)').matches) document.body.classList.add('night');
if(live) {
  refresh();
  const tick=()=>{ if(state.auto && !dialog.open && !document.hidden && !document.activeElement.matches('input,select') && !window.getSelection()?.toString()) refresh(); };
  setInterval(tick,15000);
  document.addEventListener('visibilitychange',tick);
} else {
  ingest(BOOT.data); render();
}
