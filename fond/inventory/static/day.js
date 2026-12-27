(() => {
  const planner = document.querySelector(".planner");
  const controls = document.getElementById("calendar-search");
  const dialog = window.calendarDialog;
  const csrf = document.querySelector(".account [name=csrfmiddlewaretoken]");
  const read = () => JSON.parse(document.getElementById("day-data").textContent);
  let data=read(), extra=[], drag=null, loading=0;
  const compact = matchMedia("(max-width:760px)");
  const pinKey="fund.compare."+data.owner;
  const pins=new Set();
  try { JSON.parse(sessionStorage.getItem(pinKey) || "[]").forEach(id=>pins.add(id)); } catch {}
  const storePins=()=>{try {sessionStorage.setItem(pinKey,JSON.stringify([...pins]));} catch {}};
  const pad=value=>String(value).padStart(2,"0");
  const time=n=>pad(Math.floor(n/60))+":"+pad(n%60);
  const localMinutes=value=>Number(value.slice(11,13))*60+Number(value.slice(14,16));
  const millis=value=>Date.parse(value+"Z");
  const at=n=>new Date(millis(data.day+"T00:00")+60000*n).toISOString().slice(0,16);
  const span=()=>compact.matches ? 360 : 720;
  const earliest=()=>data.day<data.now.slice(0,10) ? 1440 : data.day===data.now.slice(0,10) ? localMinutes(data.now) : 0;
  const clamp=(n,min,max)=>Math.max(min,Math.min(max,n));
  const anchor=data.initial?.start || (controls.elements.from.value ? data.day+"T"+controls.elements.from.value : null);
  const initialMinute=anchor ? localMinutes(anchor) : earliest()===1440 ? 540 : Math.max(540,earliest());
  let left=clamp(Math.floor(initialMinute/60)*60-60,0,1440-span());
  const getBoard=()=>document.getElementById("day-board");
  const node=(tag,cls,text)=>{
    const el=document.createElement(tag);
    if (cls) el.className=cls;
    if (text) el.textContent=text;
    return el;
  };
  const button=(cls,text,click)=>{
    const el=node("button",cls,text);
    el.type="button";el.onclick=click;return el;
  };
  function arrow(delta) {
    const el=button("icon-button",null,()=>{left=clamp(left+delta,0,1440-span());render();});
    el.setAttribute("aria-label",delta<0?"Показать более ранние часы":"Показать более поздние часы");
    el.append(document.querySelectorAll(".stepper a.day-view .icon")[delta<0 ? 0 : 1].cloneNode());
    el.disabled=delta<0 ? left===0 : left+span()===1440;
    return el;
  }

  // Every row uses the same time axis. Gaps in even one row break the intersection.
  function common(items) {
    let periods=[[0,1440]];
    for (const row of items) {
      const next=[];
      for (const block of row.blocks) if (block.type==="free") {
        for (const [a,b] of periods) {
          const start=Math.max(a,block.a), end=Math.min(b,block.b);
          if (start<end) next.push([start,end]);
        }
      }
      periods=next;
    }
    return periods.map(([a,b])=>({a,b,type:"free",label:"Свободно всем"}));
  }

  function range(lo,hi) {
    const a=clamp(lo,left,left+span()), b=clamp(hi,left,left+span());
    return [100*(a-left)/span(),100*(b-a)/span()];
  }
  function place(el,a,b) {
    const [x,width]=range(a,b);
    el.style.left=x+"%";el.style.width=width+"%";
    return width;
  }

  function filteredPeriod() {
    const from=controls.elements.from.defaultValue, to=controls.elements.to.defaultValue;
    if (!from || !to) return;
    const a=localMinutes(data.day+"T"+from), b=localMinutes(data.day+"T"+to);
    if (a>=earliest() && b>a) return [a,b];
  }
  function defaultPeriod(blocks) {
    const selected=filteredPeriod();
    if (selected) return selected;
    const free=blocks.filter(b=>b.type==="free");
    const slot=free.find(b=>b.a<left+span() && b.b>left) || free[0];
    const start=slot ? clamp(Math.max(left,540),slot.a,Math.max(slot.a,slot.b-60)) : Math.max(left,earliest());
    return [start,Math.min(start+60,slot ? slot.b : 1440)];
  }
  function select(items,a,b,move) {
    if (!dialog || b<=a) return;
    if (a<earliest() && b<=earliest()) return;
    dialog.open({items,move,start:at(a),end:at(b)});
  }

  function onTrack(track,items,blocks) {
    const minute=x=>{
      const r=track.getBoundingClientRect();
      return left+clamp((x-r.left)/r.width,0,1)*span();
    };
    const snap=n=>Math.round(n/15)*15;
    const hint=node("span","drag-preview");
    const caption=node("span","drag-time");
    hint.append(caption);hint.hidden=true;track.append(hint);
    const cancel=()=>{
      if (drag?.track!==track) return;
      drag=null;hint.hidden=true;track.classList.remove("dragging");
    };
    track.addEventListener("pointerdown",e=>{
      if (drag || !e.isPrimary || e.button!==0) return;
      const pos=minute(e.clientX);
      const mark=blocks.find(b=>b.move && b.a<=pos && pos<b.b) ||
        blocks.find(b=>b.type!=="free" && b.a<=pos && pos<b.b);
      drag={track,id:e.pointerId,x:e.clientX,origin:pos,mark,moved:false};
      track.setPointerCapture(e.pointerId);
    });
    function update(e) {
      if (drag?.track!==track || drag.id!==e.pointerId) return;
      if (!drag.moved && Math.abs(e.clientX-drag.x)<5) return;
      drag.moved=true;
      const here=minute(e.clientX), move=drag.mark?.move;
      let a,b;
      if (move) {
        const original=(millis(move.start)-millis(data.day+"T00:00"))/60000;
        const length=(millis(move.end)-millis(move.start))/60000;
        a=clamp(snap(original+here-drag.origin),0,1439);b=a+length;
      } else {
        a=clamp(snap(Math.min(here,drag.origin)),0,1425);
        b=clamp(snap(Math.max(here,drag.origin)),a+15,1440);
        if (a<earliest() && b>earliest()) a=earliest();
      }
      Object.assign(drag,{a,b});
      track.classList.add("dragging");
      hint.hidden=false;
      place(hint,a,b);
      caption.textContent=time(a)+" – "+time(b%1440 || 1440)+(b>1440?" +"+Math.floor(b/1440)+" дн.":"");
      hint.classList.toggle("end-side",a>left+span()*.62);
      hint.classList.toggle("conflict",!move && !blocks.some(bk=>bk.type==="free" && bk.a<=a && bk.b>=b));
    }
    track.addEventListener("pointermove",update);
    track.addEventListener("pointercancel",cancel);
    track.addEventListener("lostpointercapture",cancel);
    track.addEventListener("pointerup",e=>{
      if (drag?.track!==track || drag.id!==e.pointerId) return;
      update(e);
      const {mark,origin,moved,a,b}=drag;
      cancel();
      if (moved) {select(items,a,b,mark?.move);return;}
      if (mark?.move) {
        dialog.open({items,move:mark.move,start:mark.move.start,end:mark.move.end});return;
      }
      if (mark?.url) {location.assign(mark.url);return;}
      if (origin<earliest()) return;
      const selected=filteredPeriod();
      if (selected && origin>=selected[0] && origin<selected[1]) {
        select(items,...selected);return;
      }
      const slot=blocks.find(q=>q.a<=origin && q.b>origin);
      const start=Math.max(earliest(),Math.floor(origin/15)*15,slot?.a||0);
      if (slot && slot.type==="busy") select(items,Math.max(earliest(),slot.a),slot.b);
      else select(items,start,Math.min(slot?.b||1440,start+60));
    });
    track.addEventListener("click",e=>{
      if (e.detail===0 && !e.pointerType) select(items,...defaultPeriod(blocks));
    });
  }

  function timeBar(items,blocks,shared=false) {
    const el=node("div","time-bar"+(shared?" shared":""));
    const item=items[0];
    if (item.service && !shared) el.classList.add("service");
    for (const block of blocks) {
      if (block.b<=left || block.a>=left+span()) continue;
      const own=block.url && !data.employee && block.type!=="used";
      const part=node("span","bar-block "+block.type+(own?" mine":""));
      const width=place(part,block.a,block.b);
      if (width<=0) continue;
      const times=time(block.a)+"–"+time(block.b);
      part.title=times+" · "+block.label+(block.move?" · Перетащите для переноса":"");
      if (block.type!=="free" && width>=(compact.matches?17:8)) {
        part.textContent=own ? block.type==="pending"?"Заявка":"Моя бронь" :
          block.type==="used" ? "Возврат" : "Занято";
      }
      if (block.move) part.classList.add("movable");
      el.append(part);
    }
    if (item.service && !shared) el.append(node("span","service-text",item.service));
    const selected=filteredPeriod();
    if (selected) {
      const area=node("span","filter-interval");
      if (place(area,...selected)>0) el.append(area);
    }
    const now=earliest();
    if (now>left && now<left+span()) {
      const line=node("span","now-line");line.style.left=(100*(now-left)/span())+"%";el.append(line);
    }
    if (shared && !dialog) {
      el.classList.add("read-only");
    } else if (dialog && earliest()<1440) {
      el.tabIndex=0;
      el.setAttribute("role","button");
      el.setAttribute("aria-label",(shared?"Общее время":item.name+" "+item.code)+". Выбрать интервал");
      el.onkeydown=e=>{
        if (e.key==="Enter" || e.key===" ") {
          e.preventDefault();select(items,...defaultPeriod(blocks));
        }
      };
      onTrack(el,items,blocks);
    } else {
      el.onclick=()=>openDetails(item);
    }
    return el;
  }

  function openDetails(item) {
    const popup=document.getElementById("times-"+item.id+"-0");
    if (popup) popup.showModal();
    else location.assign(item.url+"?date="+data.day+"#schedule");
  }

  function compare(item,row) {
    const box=node("input","compare-box");
    box.type="checkbox";
    box.setAttribute("aria-label","Сравнить "+item.name+" "+item.code);
    box.checked=pins.has(item.id);
    if (box.checked) row.classList.add("pinned");
    box.onchange=()=>{
      if (box.checked) pins.add(item.id);else pins.delete(item.id);
      storePins();render();
      const focus=getBoard().querySelector('[data-asset="'+item.id+'"] input');
      if (focus) focus.focus({preventScroll:true});
    };
    return box;
  }

  function pending(item) {
    const bookings=item.blocks.filter(b=>b.url && (b.move || b.type==="pending"));
    if (bookings.length) {
      const list=node("div","my-periods");
      for (const b of bookings) {
        const entry=node("a","",b.number+" · "+time(b.a)+"–"+time(b.b)+" · "+b.label);
        entry.href=b.url;list.append(entry);
        if (b.move) list.append(button("plain","Перенести",()=>dialog.open({items:[item],move:b.move,start:b.move.start,end:b.move.end})));
      }
      return list;
    }
  }

  function reset() {
    pins.clear();storePins();extra=[];render();
  }

  function pick(items) {
    if (!dialog || earliest()===1440) return;
    const preset=filteredPeriod();
    if (preset) { select(items,...preset);return; }
    const ids=items.map(item=>item.id);
    const currentItems=()=>{
      const rows=new Map([...extra,...data.rows].map(item=>[item.id,item]));
      return ids.map(id=>rows.get(id)).filter(Boolean);
    };
    const available=()=>{
      const latest=currentItems();
      return latest.length===ids.length ? common(latest) : [];
    };
    const [a,b]=defaultPeriod(available());
    dialog.open({
      items, start:at(a), end:at(b), available, earliest, at, time,
      ownBookings:()=>ids.length===1 ? currentItems()[0]?.blocks.filter(b=>b.type==="busy" && b.url) || [] : [],
      caption:document.getElementById("date-panel").dataset.caption,
    });
  }

  const dates=window.calendarDates;
  const listView=dates?.init({
    node,button,common,time,pick,compare,reset,details:openDetails,pending,
    selected:filteredPeriod,past:()=>earliest()===1440,employee:data.employee,
    count:()=>pins.size,earliest
  });

  function drawRow(item) {
    const row=node("div","instrument-row");
    row.dataset.asset=item.id;
    const info=node("div","track-info");
    info.append(compare(item,row));
    const label=node("div","track-label");
    const name=node("a","",item.name);
    name.href=item.url+"?date="+data.day+"#schedule";
    label.append(name,node("small","",item.code+" · "+item.room));
    info.append(label);
    const slots=item.blocks.filter(b=>b.type==="free");
    const action=button("row-details",item.service || (slots.length===0?"Занято":slots.length===1 && slots[0].a===0 && slots[0].b===1440?"Весь день":slots.length===1 ? time(slots[0].a)+"–"+time(slots[0].b):"Интервалы · "+slots.length),()=>openDetails(item));
    action.title="Показать всё расписание "+item.code;
    const selected=filteredPeriod();
    if (dialog && selected && slots.some(s=>s.a<=selected[0] && s.b>=selected[1])) {
      action.textContent=time(selected[0])+"–"+time(selected[1]);
      action.title="Подать заявку на "+item.code;
      action.onclick=()=>select([item],...selected);
    }
    row.append(info,timeBar([item],item.blocks),action);
    const myBookings=pending(item);
    if (myBookings) row.append(myBookings);
    return row;
  }

  function summary(items) {
    const box=node("section","compare-panel");
    const head=node("div","compare-head");
    head.append(node("strong","",items.length>1 ? "Общее время · "+items.length : "Выбран один прибор"),
      button("plain","Сбросить",reset));
    box.append(head);
    const periods=common(items);
    const lab=items.every(a=>a.lab===items[0].lab);
    const options=node("div","common-options");
    if (!lab && dialog) options.append(node("small","","Для одной заявки выберите приборы из одной лаборатории."));
    if (!periods.length) options.append(node("small","","На этот день общего времени нет."));
    if (dialog && lab && earliest()<1440) {
      options.append(button("primary",periods.length?"Выбрать время":"В лист ожидания",()=>select(items,...defaultPeriod(periods))));
    }
    for (const period of periods) {
      const el=button("common-option",time(period.a)+"–"+time(period.b),()=>{
        const selected=filteredPeriod();
        if (selected && period.a<=selected[0] && period.b>=selected[1]) {
          select(items,...selected);return;
        }
        const a=clamp(Math.max(540,left),period.a,Math.max(period.a,period.b-60));
        select(items,a,Math.min(a+60,period.b));
      });
      el.disabled=!lab || !dialog;options.append(el);
    }
    box.append(options);
    if (items.length>1 && (lab || !dialog)) {
      const row=node("div","instrument-row shared-row");
      row.append(node("small","","Свободны все"),timeBar(items,periods,true));box.append(row);
    }
    return box;
  }

  function render() {
    const board=getBoard();
    if (!board || drag) return;
    const all=new Map([...extra,...data.rows].map(item=>[item.id,item]));
    const pinned=[...pins].map(id=>all.get(id)).filter(Boolean);
    const rows=data.rows.filter(row=>!pins.has(row.id));
    const fallback=document.querySelector(".day-list");
    if (fallback) fallback.hidden=true;
    board.hidden=!all.size;
    board.replaceChildren();
    if (listView) {listView(board,pinned,rows);return;}
    if (!all.size) return;
    const top=node("div","day-key");
    const legend=node("div","track-legend");
    for (const [cls,label] of [["free","Свободно"],["busy","Занято"],["mine","Моё"]]) {
      if (cls==="mine" && !dialog) continue;
      legend.append(node("span",cls,label));
    }
    const rangeNav=node("div","hours-nav");
    rangeNav.append(arrow(-span()/2),node("strong","",time(left)+" – "+time(left+span())),arrow(span()/2));
    top.append(legend,rangeNav);board.append(top);
    if (!pinned.length) board.append(node("p","day-tip",dialog
      ? "Выделите время на шкале. Нажмите на занятое время, чтобы встать в лист ожидания."
      : "Отметьте приборы, чтобы увидеть общее свободное время."));
    if (pinned.length) board.append(summary(pinned));
    const table=node("div","time-table");
    const scale=node("div","instrument-row ruler-row");
    const ruler=node("div","ruler");
    for (let m=left;m<=left+span();m+=60) ruler.append(node("span","",pad(m/60)));
    scale.append(node("small","","Прибор"),ruler,node("small","","Доступность"));
    table.append(scale);
    for (const item of [...pinned,...rows]) table.append(drawRow(item));
    board.append(table);
  }

  async function restorePinned() {
    if (!csrf) return;
    const serial=++loading;
    const missing=[...pins].filter(id=>!data.rows.some(row=>row.id===id));
    if (!missing.length) {extra=[];return;}
    const body=new URLSearchParams({date:data.day,csrfmiddlewaretoken:csrf.value});
    missing.forEach(id=>body.append("asset",id));
    const response=await fetch(planner.dataset.compare,{method:"POST",body,cache:"no-store",signal:AbortSignal.timeout(12000)});
    if (serial!==loading) return;
    if (response.status===400) {missing.forEach(id=>pins.delete(id));extra=[];storePins();return;}
    if (!response.ok || response.redirected) throw Error();
    extra=(await response.json()).rows;
  }

  let request=0, navigating=false;
  async function loadSchedule(url, change) {
    const ticket=++request;
    const response=await fetch(url,{headers:{"X-Calendar":"schedule"},cache:"no-store",signal:AbortSignal.timeout(12000)});
    if (!response.ok || response.redirected) throw Error();
    const html=await response.text();
    if (ticket!==request || drag) return;
    const doc=new DOMParser().parseFromString(html,"text/html");
    const schedule=doc.querySelector("#schedule");
    if (!schedule) throw Error();
    const next=JSON.parse(schedule.querySelector("#day-data").textContent);
    if (next.owner!==data.owner || next.employee!==data.employee) {location.assign(url);return;}
    if (change?.push) history.pushState(null,"",url);
    if (dates) dates.setDay(doc,next.day,!change || change.browse);
    const open=document.querySelector("dialog.day-detail[open]");
    const popupId=open?.id;
    const focus=document.activeElement.closest("[data-asset]")?.dataset.asset;
    const focused=document.activeElement.classList[0];
    if (open) open.close();
    document.getElementById("schedule").replaceWith(schedule);
    data=next;
    extra=[];
    render();
    await restorePinned();
    if (ticket!==request) return;
    if (extra.length) render();
    if (popupId && !change) document.getElementById(popupId)?.showModal();
    if (focus && focused) getBoard().querySelector('[data-asset="'+focus+'"] .'+CSS.escape(focused))?.focus({preventScroll:true});
    dialog?.refresh(data.now);
  }
  dates?.bindDates(async (url,browse,push)=>{
    navigating=true;
    planner.setAttribute("aria-busy","true");
    const current=request+1;
    try {
      await loadSchedule(url,{browse,push});
    } catch {
      if (request===current) location.assign(url);
    } finally {
      if (request===current) {
        navigating=false;
        planner.removeAttribute("aria-busy");
      }
    }
  });
  window.refreshCalendar=async (pulse,force)=>{
    if (drag || navigating || (!force && data.version===pulse.version)) return;
    await loadSchedule(location.href);
  };
  compact.onchange=()=>{left=Math.min(left,1440-span());if (!dates) render();};
  render();
  restorePinned().then(render).catch(()=>{document.querySelector("[data-sync] span").textContent="Повторить обновление";});
  if (data.initial && dialog) {
    dialog.open(data.initial);
    const url=new URL(location.href);
    for (const key of ["watch","move","watch_asset","watch_set","start","end"]) url.searchParams.delete(key);
    history.replaceState(null,"",url);
    document.querySelectorAll("#schedule a[href^='?'], [data-pick], .view-toggle a, .window-actions a").forEach(link=>{
      const target=new URL(link.href);
      for (const key of ["watch","move","watch_asset","watch_set","start","end"]) target.searchParams.delete(key);
      link.href=target.href;
    });
  }
})();
