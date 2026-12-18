// Scriptable • medium • группа 11-11
const feeds = [
  'https://trionirooo.github.io/schedule1/schedule.json',
  'https://cdn.jsdelivr.net/gh/trionirooo/schedule1@main/schedule.json'
]
const mskDate = ms => new Date(ms + 10800000).toISOString().slice(0, 10)
const stamp = (date, time) => Date.parse(date + 'T' + time + ':00+03:00')

function lessons(d) {
  return d.pairs.filter(p => !(p && p.num === 0 && p.subject === 'Обед'))
}
function valid(d) {
  const clock = /^(?:[01]\d|2[0-3]):[0-5]\d$/
  return d && (!d.group || d.group === '11-11') &&
    (!d.date || (/^\d{4}-\d\d-\d\d$/.test(d.date) && isFinite(stamp(d.date, '00:00')))) &&
    Array.isArray(d.pairs) && lessons(d).length <= 6 && (d.pairs.length || d.date) &&
    lessons(d).every((p,i,a) => p && Number.isInteger(p.num) && p.num >= 1 && p.num <= 6 &&
      typeof p.subject === 'string' && p.subject.trim() && clock.test(p.start) && clock.test(p.end) &&
      p.start < p.end && (!i || (a[i-1].num < p.num && a[i-1].end <= p.start)))
}

function plan(d, now) {
  const today = mskDate(now)
  const date = d.date || today
  const pairs = lessons(d).filter(p => !/^(окно|[-—/\s]+)$/i.test(p.subject.trim()))
  const left = pairs.filter(p => stamp(date,p.end) > now)
  const rows = left.slice(0,6)
  const changes = pairs.flatMap(p => [stamp(date,p.start), stamp(date,p.end)])
  const next = Math.min(now+900000, stamp(today,'00:00')+86400000, ...changes.filter(t => t > now))
  const message = date < today ? 'Ждём новое расписание' : !pairs.length ? 'Пар нет' : !left.length ? 'Пары окончены' : ''
  const first = rows[0]
  const active = first && stamp(date,first.start) <= now ? first.num : 0
  const deadline = first && date === today ? stamp(date,active ? first.end : first.start) : null
  return {rows,next,message,date,active,deadline}
}

async function main() {
  const fm = FileManager.local()
  const path = name => fm.joinPath(fm.documentsDirectory(), '11-11-' + name)
  const cache = path('day.json'), photo = path('glass.jpg')
  if (config.runsInApp) {
    const menu = new Alert()
    menu.title = 'Расписание · 11-11'
    menu.addAction('Открыть расписание')
    menu.addAction('Выбрать фрагмент обоев')
    menu.addAction('Вернуть серое стекло')
    const choice = await menu.presentSheet()
    if (choice === 1) fm.writeImage(photo, await Photos.fromLibrary())
    if (choice === 2 && fm.fileExists(photo)) fm.remove(photo)
  }
  let data, offline = true
  try {
    const saved = JSON.parse(fm.readString(cache))
    if (valid(saved)) data = saved
  } catch (_) {}
  for (const url of feeds) {
    try {
      const request = new Request(url + '?t=' + Math.floor(Date.now()/300000))
      request.timeoutInterval = 5
      const fresh = await request.loadJSON()
      if (!valid(fresh)) continue
      if (data && data.date && (!fresh.date || fresh.date < data.date ||
        (fresh.date === data.date && Date.parse(fresh.updated_at) < Date.parse(data.updated_at)))) continue
      if (!fresh.date) {
        const headers = request.response.headers || {}
        const modified = Date.parse(headers['Last-Modified'] || headers['last-modified'])
        fresh.legacyDay = isFinite(modified) ? mskDate(modified) :
          (data && JSON.stringify(data.pairs) === JSON.stringify(fresh.pairs) && data.legacyDay) || mskDate(Date.now())
      }
      offline = false
      data = fresh
      fm.writeString(cache,JSON.stringify(data))
      break
    } catch (_) {}
  }
  const now = Date.now()
  const w = new ListWidget()
  w.url = URLScheme.forRunningScript()
  w.setPadding(10,14,10,14)
  const image = fm.fileExists(photo)
  if (image) w.backgroundImage = fm.readImage(photo)
  const glass = new LinearGradient()
  glass.startPoint = new Point(0,0)
  glass.endPoint = new Point(1,1)
  glass.colors = [new Color('#9AA2AF',image ? .18 : .88),new Color('#555D6B',image ? .26 : .85),new Color('#78808E',image ? .15 : .88)]
  glass.locations = [0,.58,1]
  w.backgroundGradient = glass
  function label(stack, str, size, bold, alpha=1) {
    const t = stack.addText(String(str))
    t.font = bold ? Font.semiboldSystemFont(size) : Font.mediumSystemFont(size)
    t.textColor = new Color('#FFFFFF',alpha)
    t.lineLimit = 1
    t.minimumScaleFactor = .72
    t.shadowColor = new Color('#263040',.45)
    t.shadowRadius = 2
    t.shadowOffset = new Point(0,1)
  }
  const state = data ? plan({...data,date:data.date||data.legacyDay},now) :
    {message:'Нет сети · нажмите для повтора', rows:[], next:now+300000}
  w.refreshAfterDate = new Date(state.next+1000)
  const dateLabel = data && data.date ? data.date.slice(5).split('-').reverse().join('.') : 'Без даты'
  const white = a => new Color('#FFFFFF',a)
  function lens(parent,radius) {
    const box = parent.addStack()
    box.cornerRadius = radius
    box.borderWidth = .7
    box.borderColor = white(.38)
    const shine = new LinearGradient()
    shine.startPoint = new Point(.12,0)
    shine.endPoint = new Point(.85,1)
    shine.colors = [white(.32),white(.09),new Color('#26334A',.12),white(.16)]
    shine.locations = [0,.34,.8,1]
    box.backgroundGradient = shine
    return box
  }
  function subject(p) {
    const room = String(p.room || '')
    let name = p.subject.trim()
    if (room) for (const suffix of [' ('+room+')',' '+room]) {
      if (name.endsWith(suffix)) return name.slice(0,-suffix.length)
    }
    return name
  }
  const compact = Device.screenSize().width < 380
  const first = state.rows[0]
  const rest = state.rows.slice(1)
  const top = w.addStack()
  top.centerAlignContent()
  const badge = lens(top,10)
  badge.setPadding(3,7,3,7)
  label(badge,first ? (state.active ? '●  СЕЙЧАС' : state.deadline ? 'СЛЕДУЮЩАЯ' : 'РАСПИСАНИЕ') : 'РАСПИСАНИЕ',10,true)
  top.addSpacer()
  label(top,(offline && data ? 'КЭШ   ·   ' : '')+'11-11   /   '+dateLabel,11,true,.9)
  w.addSpacer(6)
  if (!first) {
    w.addSpacer()
    const line = lens(w,16)
    line.setPadding(10,8,10,8)
    line.addSpacer()
    label(line,state.message,16,true)
    line.addSpacer()
    w.addSpacer()
  } else {
    const body = w.addStack()
    body.centerAlignContent()
    const left = body.addStack()
    left.layoutVertically()
    const height = compact ? 91 : 105
    left.size = new Size(rest.length ? (compact ? 123 : 136) : 0,height)
    label(left,first.start+'–'+first.end,compact ? 18 : 20,true)
    left.addSpacer(2)
    const title = left.addText(subject(first))
    title.font = Font.semiboldSystemFont(14)
    title.textColor = white(1)
    title.lineLimit = 2
    title.minimumScaleFactor = .75
    if (first.room) label(left,'Каб. '+first.room,11,false,.9)
    left.addSpacer()
    if (state.deadline) {
      const pill = lens(left,13)
      pill.centerAlignContent()
      pill.setPadding(3,7,3,7)
      label(pill,state.active ? 'Ещё  ' : 'Через  ',11,false,.9)
      const timer = pill.addDate(new Date(state.deadline))
      timer.applyTimerStyle()
      timer.font = Font.semiboldMonospacedSystemFont(14)
      timer.textColor = white(1)
      timer.lineLimit = 1
      timer.minimumScaleFactor = .7
    } else label(left,'Пара № '+first.num,11,true,.85)
    body.addSpacer(6)
    const right = lens(body,16)
    right.layoutVertically()
    right.size = new Size(0,height)
    right.setPadding(6,8,6,8)
    const heading = right.addStack()
    label(heading,rest.length ? 'ДАЛЕЕ' : 'ПОСЛЕДНЯЯ',9,true,.85)
    heading.addSpacer()
    label(heading,'МСК',9,true,.75)
    for (const p of rest) {
      right.addSpacer()
      const row = right.addStack()
      row.centerAlignContent()
      const size = rest.length === 5 ? 10 : 11
      label(row,p.start+'  ',size,false,.85)
      label(row,subject(p),size,true)
      row.addSpacer()
      if (p.room) label(row,'  '+p.room,size,true,.92)
    }
    if (!rest.length) {
      right.addSpacer()
      label(right,'После '+first.end,12,true)
      label(right,'пар нет',12,false,.86)
      right.addSpacer()
    }
  }
  if (config.runsInApp) await w.presentMedium()
  Script.setWidget(w)
  Script.complete()
}
await main()
