import {readFileSync} from 'node:fs'
import assert from 'node:assert/strict'
import vm from 'node:vm'
const source=readFileSync(new URL('Schedule.js',import.meta.url),'utf8')
new vm.Script('(async()=>{'+source+'})()')
const {valid,plan,stamp}=vm.runInNewContext(source.split('async function main')[0]+';({valid,plan,stamp})')
const date='2026-12-19'
const d={date,group:'11-11',pairs:['08:30','10:10','12:30','14:10','15:50','17:30'].map((start,i)=>({num:i+1,subject:'Физика',start,end:['10:00','11:40','14:00','15:40','17:20','19:00'][i]}))}
const at=t=>plan(d,stamp(date,t))
d.pairs.splice(2,0,{num:0,subject:'Обед',start:'11:40',end:'12:30'})
assert.ok(valid(d))
assert.ok(!valid({...d,group:'11-12'}))
assert.equal(at('07:00').rows.length,6)
assert.equal(at('07:00').deadline,stamp(date,'08:30'))
assert.equal(at('08:30').deadline,stamp(date,'10:00'))
assert.equal(at('11:41').deadline,stamp(date,'12:30'))
assert.equal(at('19:00').deadline,null)
assert.equal(plan(d,stamp('2026-12-18','09:00')).deadline,null)
assert.equal(at('08:30').active,1)
assert.equal(at('09:59').next,stamp(date,'10:00'))
assert.equal(at('10:00').rows[4].num,6)
assert.equal(at('11:40').active,0)
assert.equal(at('11:40').rows[0].num,3)
assert.equal(at('12:30').active,3)
assert.equal(at('19:00').message,'Пары окончены')
d.pairs[3].subject='Окно'
assert.equal(at('12:30').rows[0].num,4)
assert.equal(plan(d,stamp('2026-12-20','09:00')).rows.length,0)
assert.equal(plan(d,stamp('2026-12-18','09:00')).active,0)
console.log('iOS schedule checks OK')
