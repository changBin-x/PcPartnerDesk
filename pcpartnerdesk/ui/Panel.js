// 根据评审稿提取的纯绘图函数。设备指令与预览完全分离。
const esc=value=>String(value).replace(/[&<>"']/g,ch=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[ch]));
var themes={
 A:{name:'杏桃晨光',note:'Material Design 3',bg:'#fff8f4',card:'#fbeadf',alt:'#f6e1d6',ink:'#37201a',muted:'#74564a',line:'#dfc7b8',colors:['#a5482a','#8e5221','#845074','#356979'],r:26},
 B:{name:'赤陶纸页',note:'暖白纸纹 · 赤陶色',bg:'#fcf6e9',card:'#fffaf1',alt:'#f6e7d5',ink:'#39241a',muted:'#7d5841',line:'#d8bfa4',colors:['#aa432b','#536c46','#824f65','#8d5f1a'],r:7},
 C:{name:'燕麦鼠尾草',note:'燕麦底色 · 鼠尾草绿',bg:'#f8f3e6',card:'#fffaf0',alt:'#e5ead9',ink:'#263324',muted:'#576750',line:'#cad1b9',colors:['#476d46','#925938','#725573','#936424'],r:16},
 D:{name:'曜石纯黑',note:'纯黑底色 · 中性灰',bg:'#000000',card:'#121212',alt:'#1a1a1a',ink:'#fafafa',muted:'#b4b4b4',line:'#282828',colors:['#43dbca','#a8db47','#c99bff','#ffc04d'],r:14},
 E:{name:'NOVA 01',note:'Pico W 原生 · 霓虹',bg:'#000000',card:'#080c10',alt:'#101821',ink:'#fff',muted:'#93a4bd',line:'#182029',colors:['#00e7ff','#ad55f7','#399aff','#ffa34c'],r:7}
};
const gpu=h=>h.gpus[h.gpu<0?0:h.gpu];
const temp=v=>v==null?'N/A':v+'℃';
const themeLabel=k=>k+' · '+themes[k].name;
let svgId=0;
const box=(x,y,w,h,r,fill,stroke='none')=>`<rect x="${x}" y="${y}" width="${w}" height="${h}" rx="${r}" fill="${fill}" stroke="${stroke}"/>`;
const txt=(x,y,size,text,color,weight=400,anchor='start',extra='')=>`<text x="${x}" y="${y}" fill="${color}" font-size="${size}" font-weight="${weight}" text-anchor="${anchor}" ${extra}>${esc(text)}</text>`;
const mid=(x,y,size,text,color,weight)=>txt(x,y,size,text,color,weight,'middle');
const circle=(x,y,r,fill)=>`<circle cx="${x}" cy="${y}" r="${r}" fill="${fill}"/>`;
const path=(points,color,width=2)=>`<path d="${points}" fill="none" stroke="${color}" stroke-width="${width}" stroke-linecap="round" stroke-linejoin="round"/>`;
function weather(t,x,y,size,k=currentSky){
  const dark=t.bg==='#000000',sun=dark?'#ffbf38':'#df8211',cloud=dark?'#ebf0fe':'#887566',water=dark?'#83caff':'#286692';
  let shape='';
  if(k==='同步中') shape=[11,20,29].map(a=>circle(a,20,2,t.muted)).join('');
  else if(k==='晴') shape=circle(20,20,10,sun)+Array.from({length:8},(_,i)=>`<g transform="rotate(${45*i} 20 20)">${path('M20 3V6',sun,2.8)}</g>`).join('');
  else {
    if(k==='多云') shape=circle(12,13,9,sun);
    const dy=['多云','阴'].includes(k)?7:0;
    shape+=circle(21,14+dy,10,cloud)+box(3,11+dy,34,14,7,cloud);
    if(k==='雪') shape+=[9,19,29].map(ax=>circle(ax,ax===19?35:30,2.4,water)).join('');
    if(k==='雾') shape+=path('M6 29H28 M13 35H34',t.muted,3);
    if(k==='雷阵雨') shape+=path('M21 25L16 31H24L19 37',sun,3);
    if(k==='雨'||k==='毛毛雨') shape+=[12,21,30].map(ax=>path(`M${ax} 29l${k==='雨'?'-3 6':'-1 2'}`,water,3)).join('');
  }
  return `<g transform="translate(${x} ${y}) scale(${size/40})">${shape}</g>`;
}
function chart(host,x,y,w,h,i,color,missing=false){
  if(missing)return '';
  const id='wave'+(++svgId),series=host.samples[i],step=w/(series.length-1);
  if(series.length<2)return '';
  const points=series.map((p,j)=>`${(step*j).toFixed(2)} ${(h*(1-p/86)).toFixed(2)}`).join(' L');
  return `<g transform="translate(${x} ${y})"><defs><linearGradient id="${id}" x2="0" y2="1"><stop stop-color="${color}" stop-opacity=".31"/><stop offset="1" stop-color="${color}" stop-opacity=".035"/></linearGradient></defs><path d="M${points}V${h}H0Z" fill="url(#${id})"/>${path('M'+points,color,2.15)}</g>`;
}
function readings(h){
  if(!h)return [];
  const g=gpu(h);
  return [
    ['CPU',h.cpu,'%',temp(h.cpuTemp)+' · '+h.model,'chip'],
    ['GPU',g[2],g[2]==null?'':'%',(g[3]==null?'':temp(g[3])+' · ')+g[0],'gpu'],
    ['内存',h.ram.toFixed(1),'GB',`共 ${h.total} GB · 已用 ${Math.round(h.ram*100/h.total)}%`,'ram'],
    ['网络',h.rx,'MB/s','↑ '+h.tx+' MB/s · 下行 ↓','net']
  ];
}
// 以农历日近似显示盈亏，按日更新，不用于精确天文计算。
function moonPhase(date){
  const names='初一 初二 初三 初四 初五 初六 初七 初八 初九 初十 十一 十二 十三 十四 十五 十六 十七 十八 十九 二十 廿一 廿二 廿三 廿四 廿五 廿六 廿七 廿八 廿九 三十';
  const age=names.split(' ').indexOf(date.slice(-2));
  const index=Math.round(age*8/29.53)%8;
  return {index,name:['新月','峨眉月','上弦月','盈凸月','满月','亏凸月','下弦月','残月'][index]};
}
function moon(t,x,y,size,index){
  const dark=t.bg==='#000000',lit=dark?'#ffe3a1':'#ffe5a3',sky=dark?'#353743':'#565266';
  const star=(a,b,r)=>`<path d="M${a} ${b-r}q0 ${r} ${r} ${r}q-${r} 0 -${r} ${r}q0 -${r} -${r} -${r}q${r} 0 ${r} -${r}Z" fill="${dark?lit:t.colors[1]}"/>`;
  const half=Math.min(index,8-index);
  const edge=half===2?'L29 7':`A13 23 0 0 ${half===3?1:0} 29 7`;
  const light=half===0?'':half===4?circle(29,30,23,lit):
    `<path d="M29 7 A23 23 0 0 1 29 53 ${edge}" fill="${lit}"/>`;
  return `<g transform="translate(${x} ${y}) scale(${size/60})">
    ${circle(29,30,23,sky)}${circle(20,27,4,'#696672')}${circle(29,42,2.8,'#696672')}
    <g transform="${index>4?'translate(58 0) scale(-1 1)':''}">${light}</g>
    ${star(51,9,5)}${star(7,50,4)}</g>`;
}
// 同一份预览月数据供主页、周历和月历使用。公历月首及农历初一显示月份。
const poems=[
  ['采菊东篱下，悠然见南山。','晋 · 陶渊明'],
  ['白日依山尽，黄河入海流。','唐 · 王之涣'],
  ['行到水穷处，坐看云起时。','唐 · 王维'],
  ['海上生明月，天涯共此时。','唐 · 张九龄'],
  ['山随平野尽，江入大荒流。','唐 · 李白'],
  ['随风潜入夜，润物细无声。','唐 · 杜甫'],
  ['欲穷千里目，更上一层楼。','唐 · 王之涣']
];
const poemForDay=(day,year=2026,month=12)=>poems[Math.floor(Date.UTC(year,month-1,day)/86400000)%poems.length];
function monthView(t,cal){
  const {lunarDates,day:previewDay,first:firstColumn}=cal;
  const {ink,muted,colors,card,bg,line,r}=t;
  const [accent,weekend]=colors;
  const sixRows=firstColumn+lunarDates.length>35,pitch=sixRows?50:59;
  const center=column=>79+107*column;
  let out=box(20,104,760,356,r,card,t===themes.A?'none':line);
  for(let i=0;i<7;i++)out+=mid(center(i),134,16,'周'+'一二三四五六日'[i],i>4?weekend:muted,550);
  out+=path('M40 149H760',line,1);
  lunarDates.forEach((full,i)=>{
    const day=i+1,slot=i+firstColumn,current=day===previewDay;
    const x=center(slot%7),y=(sixRows?171:179)+pitch*Math.floor(slot/7);
    const newMonth=full.endsWith('初一');
    const caption=i===0||newMonth?full:full.slice(-2);
    out+=`<g data-date="${day}"${current?' aria-current="date"':''}><title>${cal.month}月${day}日 · 农历${full}</title>`;
    if(current)out+=box(x-45,y-(sixRows?20:23),90,sixRows?46:52,Math.min(14,r),accent);
    out+=mid(x,y,sixRows?19:21,day,current?bg:ink,current?650:500);
    out+=mid(x,y+(sixRows?20:22),sixRows?14:15,caption,current?bg:newMonth?accent:muted,current||newMonth?600:450)+'</g>';
  });
  return out;
}
const branches='子丑寅卯辰巳午未申酉戌亥';
const dayName=cal=>'星期'+'一二三四五六日'[cal.weekday];
const monthName=cal=>`${cal.year} 年 ${cal.month} 月`;
// 同 ET700 的 HourToShichen，23 点和次日 0 点同属子时。
const periodIndex=hour=>Math.floor((hour+1)/2)%12;
const periodName=index=>branches[index]+'时';
const hourLabel=hour=>String((hour+24)%24).padStart(2,'0')+':00';
function periodRange(index){
  return hourLabel(index*2-1)+' – '+hourLabel(index*2+1);
}
function almanacView(t,meteo,period,cal,lunarDate){
  const {almanac}=cal;
  const {ink,muted,card,alt,r,line,colors,bg}=t;
  const [accent,second,third]=colors;
  const rect=(x,y,w,h,fill)=>box(x,y,w,h,r,fill,t===themes.A?'none':line);
  const label=(x,y,name)=>txt(x,y,16,name,muted,500);
  const border=path('M340 157H758 M340 246H758',line,1);
  const detail=(y,name,value)=>label(340,y,name)+txt(399,y,17,value,ink,500);
  const taboo=(y,name,value,color)=>box(339,y-23,32,30,9,alt)+mid(355,y-2,18,name,color,650)+txt(390,y-2,value.length>20?15:18,value,ink,520);

  // 左侧保留大字号日期和当前时辰。倒计时下方紧接当日气象。
  let out=rect(20,48,278,315,alt)+mid(159,91,20,monthName(cal)+'　'+dayName(cal),ink,530);
  out+=txt(159,201,110,cal.day,accent,600,'middle','class="num"')+mid(159,248,17,'农历'+lunarDate,ink,520);
  out+=path('M42 271H276',line,1)+`<g data-block="period">`+
    txt(44,327,31,periodName(period),accent,620)+txt(272,307,15,'当前时辰',muted,500,'end')+
    txt(272,335,18,periodRange(period),ink,520,'end')+'</g>';
  out+=rect(314,48,466,315,card)+txt(340,85,22,`距「${almanac.term}」还有 ${almanac.daysUntil} 天`,ink,560);
  out+=txt(756,84,16,'今日大历',accent,560,'end');
  out+=`<g data-block="day-weather">`+weather(t,337,100,44)+txt(389,134,30,meteo.now,ink,530)+
    txt(495,116,16,`${cityName(meteo)} · ${meteo.sky??currentSky}`,ink,500)+txt(495,141,15,meteo.range,muted)+
    txt(755,116,15,meteo.humidity,muted,400,'end')+txt(755,141,15,meteo.wind,muted,400,'end')+'</g>';
  out+=border+taboo(191,'宜',almanac.yi,accent)+taboo(231,'忌',almanac.ji,third);
  out+=detail(278,'干支',`${almanac.month}月　${almanac.day}日`)+label(606,278,'纳音')+txt(665,278,17,almanac.nayin,ink,500);
  out+=detail(311,'冲煞',almanac.chongsha)+detail(344,'彭祖',almanac.pengzu);

  // 十二时辰按子至亥排列，选中项同时使用底色和粗体标记。
  for(let i=0;i<12;i++){
    const x=20+64*i,active=i===period,lucky=almanac.luck[i]==='1';
    out+=`<g data-period="${i}"${active?' aria-current="time"':''}>`+
      box(x,380,56,80,Math.min(14,r),active?accent:card,active?'none':line)+
      mid(x+28,413,18,periodName(i),active?bg:ink,active?650:500)+
      mid(x+28,444,16,lucky?'吉':'凶',active?bg:lucky?second:muted,active?650:500)+'</g>';
  }
  return out;
}
function renderScreen(dev,key,page,live){
  const t=themes[key],pico=dev.pico,h=dev.host,[w,height]=pico?[128,160]:[800,480];
  const {ink,muted,colors,card,alt,line,r,bg}=t;
  const [c1,c2,c3,c4]=colors;
  const num=key==='B'||key==='C'?'serif':'num';
  const face=(x,y,z,value,c=ink,wgt=450,extra='')=>txt(x,y,z,value,c,wgt,'start',`class="${num}" ${extra}`);
  const cal=live.calendar;
  const {almanac}=cal;
  const lunarDate=!cal.available?'历表待更新':`${almanac.year}（${almanac.zodiac}）年 ${almanac.date}`;
  const today=`${cal.month}月${cal.day}日  ${dayName(cal)}`;
  const stampNow=live.time,period=periodIndex(Number(stampNow.slice(0,2)));
  const meteo=live.weather,degree=meteo.now,hl=pico&&meteo.pending?'等待同步':meteo.range;
  let out=box(0,0,w,height,0,bg);
  const panel=(x,y,a,b,col=card)=>box(x,y,a,b,pico?Math.min(9,r):r,col,key==='A'?'none':line);
  if(pico){
    if(page==='clock'||!h){
      out+=circle(7,8,2.5,dev.online?c1:muted)+txt(13,11,8,dev.online?'已发现':'本机预览',muted);
      out+=panel(3,17,122,59)+mid(64,39,20,stampNow,ink,560).replace('<text ','<text data-tick="full" ');
      out+=mid(64,53,9,today,c1)+mid(64,67,8,'农历'+almanac.date,muted);
      out+=panel(3,81,122,75,alt)+weather(t,11,90,30)+mid(82,111,18,degree,ink,550);
      out+=mid(64,130,10,(meteo.sky??currentSky)+' · '+cityName(meteo),c1,550)+mid(64,146,9,hl,muted);
    }else{
      out+=txt(5,12,8,'↑ '+h.tx+' M',c1,600)+txt(54,12,8,'↓ '+h.rx+' M',c2,600);
      for(let i=0;i<4;i++)out+=box(111+i*4,10-i*2.3,2.3,3+i*2.3,1,ink);
      [0,2,1].forEach((idx,i)=>{
        const y=20+47*i,color=colors[i],val=[h.cpu,Math.round(100*h.ram/h.total),gpu(h)[2]][i];
        out+=panel(3,y,122,43);
        out+=`<g transform="translate(21 ${y+21})"><circle r="14" fill="none" stroke="${line}" stroke-width="3"/><circle r="14" fill="none" stroke="${color}" stroke-width="3" stroke-dasharray="${(val||0)*.88} 88" transform="rotate(-90)"/></g>`;
        out+=mid(21,y+24,8,val==null?'N/A':val+'%',ink,600)+txt(41,y+12,9,['CPU','RAM','GPU'][i],color,600);
        for(let j=0;j<14;j++)out+=box(41+5.6*j,y+17,4,7,1,j<Math.round((val||0)*.14)?color:line);
        out+=txt(41,y+36,8,[h.model,h.ram+' / '+h.total+' GB',gpu(h)[0]][i].slice(0,17),muted);
      });
    }
  }else{
    out+=circle(26,23,5,h?'#27bc79':muted)+txt(41,29,15,dev.online?`${h?h.name+'  ·  '+h.os:'主机离线'}   ·   已发现${''}`:'本机预览 · 北京时间',muted,500);
    const hint='长按卖点 · 天气位置　｜　长按活动 · 配网';
    out+=txt(776,29,14,hint,muted,400,'end');
    const metrics=readings(h);
    const infoCard=(i,x,y,a,b)=>{
      const [,val,unit,detail]=metrics[i],big=b>174;
      return panel(x,y,a,b)+txt(x+16,y+29,16,['处理器  CPU','显卡  GPU','内存  RAM','网络  NET'][i],colors[i],550)+
        face(x+15,y+76,38,val??'N/A')+txt(x+a-15,y+73,16,unit,muted,400,'end')+
        txt(x+16,y+103,14,detail,muted)+
        (big?txt(x+a-16,y+28,13,i===1?'显存 '+gpu(h)[4]:'近期趋势',muted,400,'end'):'')+
        chart(h,x+10,y+110,a-20,b-116,i,colors[i],val==null);
    };
    if(page==='day' && cal.available){
      out+=almanacView(t,meteo,period,cal,lunarDate);
    }else if(page==='week'||page==='month'){
      out+=txt(23,86,28,monthName(cal),ink,600);
      const heading={month:'月历',week:'本周历 · '+cityName(meteo)};
      out+=txt(777,84,19,heading[page],c1,540,'end');
      if(page==='month'){
        out+=monthView(t,cal);
      }else if(page==='week'){
        meteo.days.forEach(({sky,high,low},i)=>{
          const x=20+110*i,cx=x+50,today=i===cal.weekday;
          out+=`<g data-day="${i}">`+panel(x,110,100,344,today?alt:card);
          out+=mid(cx,148,17,'周'+'一二三四五六日'[i],today?c1:muted,550);
          if(today)out+=circle(cx,191,29,c1);
          out+=mid(cx,203,34,cal.week[i][0],today?bg:ink,560)+mid(cx,244,16,cal.week[i][1],muted);
          out+=path(`M${x+16} 263h68`,line,1)+weather(t,cx-20,275,40,sky)+mid(cx,342,16,sky,ink,520);
          out+=mid(cx,385,18,'↑ '+high,ink,560)+mid(cx,420,17,'↓ '+low,muted,500)+'</g>';
        });
      }
    }else if(page==='monitor'&&h){
      for(let i=0;i<4;i++)out+=infoCard(i,20+i%2*389,51+Math.floor(i/2)*210,371,195);
    }else{
      const module=(name,body)=>`<g data-block="${name}">${body}</g>`;
      const time=(x,y,size,secondsX)=>{
        // 秒数和班休标记共用一条竖直中线，主机上下线时随时钟一起缩放。
        const secSize=Math.round(size*.34),cx=secondsX+Math.round(secSize/2);
        const label=cal.workStatus??'—';
        const restColor=key==='D'?t.colors[3]:key==='C'?c2:c1;
        const workColor=key==='D'||key==='C'?c1:t.colors[3];
        const color=label==='休'?restColor:label==='班'?workColor:muted;
        const desc=label==='班'?'今日上班':label==='休'?'今日休息':'当年调休表未更新';
        const height=Math.round(size*.30),font=Math.round(size*.20);
        const badge=`<g data-work-status="${esc(label)}" role="img" aria-label="${desc}">
          <title>${desc} · 中国大陆统一放假调休安排</title>
          <g opacity="${key==='D' ? .16 : .10}">${box(cx-secSize/2,y-height,secSize,height,key==='B'?5:9,color)}</g>
          ${mid(cx,y-height/2+font*.36,font,label,color,650)}</g>`;
        return module('clock',
          face(x,y,size,stampNow.slice(0,5),key==='C'?c1:ink,380,'data-tick="hm"')+
          txt(cx,y-size*.43,secSize,stampNow.slice(-2),muted,400,'middle',`class="${num}" data-tick="sec"`)+badge);
      };
      const moonToday=cal.available?moonPhase(almanac.date):{index:0,name:'—'};
      const phase=(x,y,size)=>module('moon',moon(t,x,y,size,moonToday.index)+txt(x+size+6,y+size*.63,16,moonToday.name,c2,550));
      const [quote,poet]=poemForDay(cal.day,cal.year,cal.month);
      const lunarRow=(x,y,size)=>module('lunar',txt(x-72,y,size,lunarDate,ink,500,'end')+
        box(x-56,y-23,56,32,11,alt)+mid(x-28,y+1,17,periodName(period),c1,600));
      const saying=(x,y,width)=>module('quote',
        box(x,y-17,4,21,2,c1)+txt(x+15,y,15,'每日一言',c1,550)+
        txt(x+92,y,18,quote,ink,480)+txt(x+width,y,14,poet,muted,400,'end'));
      const current=(x,y,width)=>module('current',
        weather(t,x,y,52)+face(x+59,y+40,36,degree)+
        txt(x+177,y+21,cityName(meteo).length>2?15:17,`${cityName(meteo)} · ${meteo.sky??currentSky}`,ink,530)+txt(x+177,y+46,15,hl,muted)+
        txt(x+width,y+21,15,meteo.wind,ink,480,'end')+txt(x+width,y+46,15,meteo.humidity,muted,400,'end'));
      const forecast=(x,y,width)=>{
        const step=width/6,cell=i=>x+step*(i+.5),size=28;
        let strip='';
        meteo.hours.forEach(({label,sky,value},i)=>{
          const cx=cell(i);
          if(i)strip+=path(`M${x+i*step} ${y+4}v60`,line,1);
          strip+=`<g data-hour="${i}"><title>${esc(label)} · ${esc(sky)} · ${esc(value)}</title>${mid(cx,y+13,14,label,muted,500)}
            ${weather(t,cx-size/2,y+19,size,sky)}
            ${mid(cx,y+66,16,value,ink,550)}</g>`;
        });
        return module('hours',strip);
      };
      if(h){
        out+=time(20,124,90,257)+phase(365,65,58);
        out+=txt(26,164,19,today,ink,510)+lunarRow(484,164,17);
        out+=panel(20,188,467,184)+current(37,202,430)+path('M38 266H469',line,1);
        out+=forecast(28,283,451)+saying(26,424,454);
        metrics.forEach(([name,val,unit,detail],i)=>{
          const y=48+105*i,color=colors[i];
          out+=module('metric',panel(505,y,275,96)+txt(521,y+25,16,name,color,600)+
            face(520,y+59,30,val??'N/A')+txt(595,y+57,14,unit,muted,500)+
            chart(h,644,y+18,120,41,i,color,val==null)+txt(521,y+82,14,detail,muted));
        });
      }else{
        out+=time(20,145,108,307)+txt(27,205,22,today,ink,520)+phase(252,172,51);
        out+=module('lunar',txt(27,259,19,lunarDate,ink,500)+box(311,231,70,39,12,alt)+mid(346,258,20,periodName(period),c1,610));
        out+=path('M27 301H390',line,1)+module('quote',
          txt(27,345,16,'每日一言',c1,550)+txt(27,397,24,quote,ink,480)+txt(27,440,16,poet,muted));
        out+=panel(414,48,366,411)+module('current',weather(t,433,66,60)+face(503,112,42,degree)+
          txt(759,92,cityName(meteo).length>2?15:17,`${cityName(meteo)} · ${meteo.sky??currentSky}`,ink,520,'end')+txt(759,119,15,hl,muted,400,'end')+
          txt(437,151,16,meteo.wind,ink,480)+txt(759,151,15,meteo.humidity,muted,400,'end'));
        out+=path('M435 168H759',line,1);
        out+=module('hours',meteo.hours.map(({label,sky,value},i)=>{
          const y=201+46*i;
          return `<g data-hour="${i}">${txt(440,y,17,label,muted)}${weather(t,526,y-24,32,sky)}
            ${txt(575,y,16,sky,ink)}${txt(752,y,20,value,ink,540,'end')}</g>`;
        }).join(''));
      }
    }
  }
  const followHour=!pico&&(['home','day'].includes(page)||(page==='monitor'&&!h));
  const tick=followHour?` data-clock-hour="${stampNow.slice(0,2)}" data-theme="${key}"`:'';
  return `<svg xmlns="http://www.w3.org/2000/svg" font-family="sans-serif"${tick} role="img" aria-label="${dev.model} ${themeLabel(key)} ${pico?'128 × 160':'800 × 480'}" viewBox="0 0 ${w} ${height}" width="${w}" height="${height}">${out}</svg>`;
}
var glyphs={
 desk:'M3 3h7v10H3z M14 3h7v6h-7z M3 17h7v4H3z M14 13h7v8h-7z',
 devices:'M12 16H3V4h17v5M7 20h5M10 16v4M16 11h6v10h-6z M18.8 19h.4',
 themes:'M12 21a9 9 0 1 1 9-9c0 3-2 4-4 4h-2a1.5 1.5 0 0 0-1.2 2.4C15 20 13.5 21 12 21Z M7 11a.65.65 0 1 0 .1 0 M10 7a.65.65 0 1 0 .1 0 M15 7.5a.65.65 0 1 0 .1 0 M17 11a.65.65 0 1 0 .1 0',
 wifi:'M2 8a15 15 0 0 1 20 0M5.5 12a10 10 0 0 1 13 0M9 15.5a5 5 0 0 1 6 0M12 19h.1',
 hosts:'M5 3h14a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2M8 21h8M12 17v4',
 settings:'M10 2h4l.7 2.5 2.2 1.2 2.5-.6 2 3.6-1.8 1.9v2.8l1.8 1.9-2 3.6-2.5-.6-2.2 1.2L14 22h-4l-.7-2.5-2.2-1.2-2.5.6-2-3.6 1.8-1.9v-2.8L2.6 8.7l2-3.6 2.5.6 2.2-1.2Z M15.5 12a3.5 3.5 0 1 1-7 0 3.5 3.5 0 0 1 7 0',
 diag:'M2 12h5l3-8 4 16 3-8h5',add:'M12 4v16M4 12h16',pause:'M8 5v14M16 5v14',play:'M7 4l12 8-12 8z',
 camera:'M5 7h2l2-3h6l2 3h2a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V9a2 2 0 0 1 2-2M16 13a4 4 0 1 1-8 0 4 4 0 0 1 8 0',
 expand:'M4 9V4h5m6 0h5v5m0 6v5h-5m-6 0H4v-5',close:'M6 6l12 12M6 18 18 6',
 sun:'M17 12a5 5 0 1 1-10 0 5 5 0 1 1 10 0M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1.4 1.4m11.2 11.2L19 19M5 19l1.4-1.4M17.6 6.4 19 5',
 moon:'M20.7 14A9 9 0 0 1 10 3.3 9 9 0 1 0 20.7 14Z',
 help:'M22 12A10 10 0 1 1 2 12a10 10 0 1 1 20 0M9 9a3 3 0 1 1 4.5 2.6Q12 12.5 12 14M12 17h.01',
 refresh:'M4 4v6h6M4 10a8.5 8.5 0 1 1 1 7',
 ip:'M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0M3 12h18M12 3c-5 4-5 14 0 18 5-4 5-14 0-18',
 chip:'M5 5h14v14H5zM9 9h6v6H9zM9 2v3m6-3v3M9 19v3m6-3v3M2 9h3m-3 6h3m14-6h3m-3 6h3',
 gpu:'M2 5h19v13H2zM5 18v2h9v-2M16 11.5a4 4 0 1 1-8 0 4 4 0 0 1 8 0M2 11.5h3m14 0h2',
 ram:'M2 6h20v12H2zM2 14h20M6 9v2m4-2v2m4-2v2m4-2v2M6 16v2m4-2v2m4-2v2m4-2v2',
 net:'M6 20V4M2 8l4-4 4 4M18 4v16m-4-4 4 4 4-4',ok:'M4 12l5 5L20 6',
 right:'M9 5l7 7-7 7',down:'M5 9l7 7 7-7',up:'M5 15l7-7 7 7',left:'M15 5l-7 7 7 7',
 compare:'M3 4h7v16H3zM14 4h7v16h-7z',pin:'M5 3h14v18H5zM9 8h6m-6 4h6m-6 4h3',
 edit:'M3 21l1-5L17 3l4 4L8 20zM14 6l4 4', USB:'M12 22V3m-3 3 3-3 3 3M6 9v4l6 4m6-9v3l-6 4',
 sort:'M8 5h.5m7 0h.5M8 12h.5m7 0h.5M8 19h.5m7 0h.5',
 phone:'M7 2h10a1 1 0 0 1 1 1v18a1 1 0 0 1-1 1H7a1 1 0 0 1-1-1V3a1 1 0 0 1 1-1M11 19h2',
};
function icon(key, color) {
    if (!backend) return ""
    return backend.svg('<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24"><path d="' + glyphs[key] + '" fill="none" stroke="' + color + '" stroke-width="1.75" stroke-linejoin="round" stroke-linecap="round"/></svg>')
}
var currentSky = "同步中"
function cityName(wx) { return wx.city || "待同步" }
function makeScreen(data, node, pico, key, page, offline) {
    if (!backend || !data.time) return ""
    const m = data.metrics, g=m.gpu||{}, status=(node.online && node.paired && node.status)||{}
    const short = (s,n)=>s.length<=n?s:s.slice(0,n-1)+"…"
    const rate = v=>v==null?"—":(v/1e6).toFixed(v<1e7?2:1)
    const history = data.history||[]
    const top = Math.max(1,...history.map(row=>row[3]||0))
    const series = [0,1,2,3].map(i=>history.map(row=>row[i]).filter(val=>val!=null).map(val=>val*82/(i===3?top:100)))
    const ram = v=>Number((v/1024).toFixed(1))
    const host = offline || !m.ts ? null : {
        name:short(m.host,18),os:m.os==="windows"?"Windows":"Ubuntu",
        model:short(m.cpu_model.replace(/\(R\)|\(TM\)| CPU.*/g,""),22),
        cpu:m.cpu,cpuTemp:m.cpuTemp,gpu:0,ram:ram(m.used),total:ram(m.total),
        rx:rate(m.rx),tx:rate(m.tx),samples:series,
        gpus:[[short(g.name||"N/A",22),"",g.load,g.temp,g.total && g.used!=null?Math.round(100*g.used/g.total)+"%":"N/A"]]
    }
    const empty = "—"
    const degrees = n=>n==null?"—℃":temp(n)
    currentSky = status.condition || "同步中"
    const wx = {
        sky:currentSky,city:short(status.city||"",6),now:degrees(status.temp_c),pending:status.temp_c==null,
        range:"↑ "+degrees(status.high_c)+"    ↓ "+degrees(status.low_c),wind:status.wind||"风力 —",
        humidity:"湿度 "+(status.humidity==null?empty:status.humidity+"%"),
        hours:Array.from({length:6},(_,i)=>{
            const hour=(status.hours||[])[i]||{}
            return {label:hour.label||String((Number(data.time.slice(0,2))+i+1)%24).padStart(2,"0")+"时",sky:hour.sky||"同步中",value:hour.value||"—℃"}
        }),
        days:Array.from({length:7},(_,i)=>{
            const d=(status.days||[])[i]||{}
            return {sky:d.sky||"同步中",high:d.high||"—℃",low:d.low||"—℃"}
        })
    }
    return renderScreen({pico:pico,model:pico?"Pico W":"ET700",host:host,online:!!node.online},key,page,{calendar:data.calendar,time:data.time,weather:wx})
}
