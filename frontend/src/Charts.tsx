import { useState } from 'react'
import { distribution, latest, resources, type Asset, type Overview } from './dashboard'

const labels = { cpu:'CPU', memory:'Memory', disk:'Disk' }
const clock = (at:string) => at.slice(11,16)

export function Trends({assets}:{assets:Asset[]}) {
  const [host, setHost] = useState('')
  const [focus, setFocus] = useState<number | null>(null)
  const asset = assets.find(a => a.name === host) ?? assets[0]
  if (!asset) return <section><h2>Resource usage</h2><p>No samples available.</p></section>
  const times = [...new Set(asset.samples.map(s => s.at))]
  const x = (i:number) => times.length === 1 ? 50 : 100*i/(times.length-1)
  const value = (key:typeof resources[number], i:number) =>
    asset.samples.find(s => s.at === times[i] && s.name === key)?.value
  return <section className="trends">
    <div className="heading"><h2>Resource usage</h2>
      <select aria-label="Resource usage host" value={asset.name} onChange={e => {
        setHost(e.target.value)
        setFocus(null)
      }}>{assets.map(a => <option key={a.name}>{a.name}</option>)}</select>
    </div>
    <div className="legend">{resources.map(key =>
      <span key={key}><i className={key}/>{labels[key]} <b>{(focus === null ? latest(asset,key) : value(key,focus)) ?? '—'}%</b></span>)}</div>
    <div className="plot" onMouseLeave={() => setFocus(null)}>
      {[100,75,50,25,0].map(n => <div className="gridline" key={n} style={{top:(100-n)+'%'}}><span>{n}%</span></div>)}
      <svg className="series" viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">
        <defs><linearGradient id="area" x2="0" y2="1"><stop stopColor="#518cff" stopOpacity=".27"/><stop offset="1" stopColor="#518cff" stopOpacity=".01"/></linearGradient></defs>
        {resources.map(key => {
          const points = times.flatMap((_,i) => {
            const n = value(key,i)
            return n === undefined ? [] : [x(i)+','+(100-n)]
          }).join(' ')
          return <g key={key} className={key}>
            {key === 'cpu' && times.length > 1 && <polygon points={'0,100 '+points+' 100,100'} fill="url(#area)"/>}
            <polyline points={points} fill="none" stroke="currentColor" strokeWidth="2.5" vectorEffect="non-scaling-stroke"/>
          </g>
        })}
      </svg>
      {times.map((time,i) => <div key={time} className="sample" style={{left:x(i)+'%'}}>
        {resources.map(key => {
          const n = value(key,i)
          return n !== undefined && <i key={key} className={key} style={{top:(100-n)+'%'}}/>
        })}
        <button className={focus === i ? 'point selected':'point'} onMouseEnter={()=>setFocus(i)}
          onClick={()=>setFocus(i)} onFocus={()=>setFocus(i)} onBlur={()=>setFocus(null)}
          aria-label={time+' '+resources.map(k => labels[k]+' '+(value(k,i)??'unknown')+'%').join(', ')}>
          {clock(time)}
        </button>
      </div>)}
    </div>
    <div className="sample-date">{times[0]?.slice(0,10)} · UTC</div>
  </section>
}

export function Severity({data}:{data:Overview}) {
  const parts = distribution(data)
  return <section><h2>Severity distribution</h2>
    <div className="distribution">
      <div className="ring">
        <svg viewBox="0 0 120 120" aria-hidden="true">
          <circle cx="60" cy="60" r="50" fill="none" stroke="#26364c" strokeWidth="13"/>
          {parts.filter(p=>p.count).map(({level,start,percent})=>
            <circle key={level} className={level} cx="60" cy="60" r="50" pathLength="100"
              fill="none" stroke="currentColor" strokeWidth="13" transform="rotate(-90 60 60)"
              strokeDasharray={Math.max(percent*.9,percent-(percent===100?0:1))+' 100'} strokeDashoffset={-start}/>)}
        </svg>
        <div><b>{data.total}</b>Incidents</div>
      </div>
      <div className="breakdown">{parts.map(({level,count,percent})=>
        <div key={level}><i className={level}/>{level}<b>{count}</b><span>{Math.round(percent)}%</span></div>)}</div>
    </div>
  </section>
}
