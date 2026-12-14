import { useEffect, useRef, useState } from 'react'
import { createRoot } from 'react-dom/client'
import { checkHealth } from './health'
import { condition, latest, loadDashboard, resources, type Overview } from './dashboard'
import { Severity, Trends } from './Charts'
import Icon from './Icon'
import { IncidentWorkspace } from './IncidentWorkspace'
import './style.css'

const links = [
  ['overview','Overview'], ['incidents','Incidents'], ['activity','Recent activity'],
  ['server','Infrastructure'], ['chart','Performance'],
] as const
const cards = [
  ['total','Total incidents'], ['open','Open incidents'],
  ['critical','Critical incidents'], ['resolved','Resolved'],
] as const

function Panels({data}:{data:Overview}) {
  return <>
    <div className="cards">{cards.map(([key,title]) =>
      <section key={key}><div className={'tile '+key}><Icon name={key==='critical'?'alert':key==='resolved'?'check':key}/></div>
        <div>{title}<strong>{data[key]}</strong></div>
      </section>)}</div>
    <div className="panels">
      <Trends assets={data.assets}/><Severity data={data}/>
      <section id="activity"><div className="heading"><h2>Recent activity</h2><small>UTC</small></div>
        {!data.activity.length && <p>No incident events yet.</p>}
        {data.activity.map((event,i) => <div className="event" key={i}>
          <span className={'badge '+event.severity}>{event.severity}</span>
          <div><a href={'#incidents/'+event.incident_id}><b>{event.title}</b></a><small>INC-{String(event.incident_id).padStart(3,'0')} · {event.asset} · {event.kind}</small></div>
          <time dateTime={event.at}>{event.at.slice(5,10)}<br/>{event.at.slice(11,16)}</time>
        </div>)}
      </section>
      <section id="server"><div className="heading"><h2>Infrastructure health</h2><small>{data.assets.length} hosts</small></div>
        {!data.assets.length && <p>No monitored hosts yet.</p>}
        {data.assets.map(asset => <div className="host" key={asset.name}>
          <Icon name="server"/><div><b>{asset.name}</b><small>{resources.map(k=>k.toUpperCase()+' '+(latest(asset,k)??'—')+'%').join(' · ')}</small></div>
          <span className={'state '+condition(asset)}>{condition(asset)}</span>
        </div>)}
      </section>
    </div>
    <section id="chart"><h2>Remediation performance</h2>
      <div className="outcomes">
        <div>Remediation success rate<strong>{data.success_percent === null ? '—' : data.success_percent.toFixed(1)+'%'}</strong>
          <small>{data.success_percent === null ? 'No verified attempts' : 'Across verified attempts'}</small></div>
        <div>Mean time to resolution<strong>{data.mttr_minutes === null ? '—' : data.mttr_minutes.toFixed(1)+' min'}</strong>
          <small>{data.mttr_minutes === null ? 'No timed resolutions' : 'Across currently resolved incidents'}</small></div>
      </div>
    </section>
  </>
}

function Dashboard() {
  const [data,setData] = useState<Overview>()
  const [connected,setConnected] = useState(false)
  const [pending,setPending] = useState(true)
  const [error,setError] = useState(false)
  const [updated,setUpdated] = useState('')
  const [menu,setMenu] = useState(false)
  const [active,setActive] = useState(location.hash.slice(1)||'overview')
  const inWorkspace = active === 'incidents' || active.startsWith('incidents/')
  const help = useRef<HTMLDialogElement>(null)
  async function refresh() {
    setPending(true)
    const [online,result] = await Promise.all([checkHealth(),loadDashboard().catch(()=>null)])
    setConnected(online)
    setError(!result)
    if (result) {
      setData(result)
      setUpdated(new Date().toLocaleTimeString())
    }
    setPending(false)
  }
  useEffect(()=>{
    const change = () => setActive(location.hash.slice(1)||'overview')
    window.addEventListener('hashchange',change)
    return ()=>window.removeEventListener('hashchange',change)
  },[])
  useEffect(()=>{
    if (!inWorkspace) {
      void refresh().then(()=>{
        document.getElementById(location.hash.slice(1))?.scrollIntoView()
      })
    } else {
      window.scrollTo(0,0)
      void checkHealth().then(ok=>{setConnected(ok);setPending(false)})
    }
  },[inWorkspace])
  return <div id="overview" onKeyDown={e=>{if(e.key==='Escape')setMenu(false)}}>
    <aside className={menu?'expanded':''}>
      <div className="brand"><svg width="33" height="33" viewBox="0 0 36 36" aria-hidden="true">
        <rect width="36" height="36" rx="10" fill="#3875ff"/>
        <path d="M5 19h7l4-10 5 18 4-10h6" fill="none" stroke="white" strokeWidth="2.8" strokeLinejoin="round"/>
      </svg>IISRAP <span>AI</span></div>
      <button className="mobile" aria-label="Toggle navigation" aria-expanded={menu} onClick={()=>setMenu(!menu)}><Icon name="menu"/></button>
      <nav aria-label="Workspace navigation"><small>Workspace</small>
        {links.map(([key,label])=><a key={key} href={'#'+key} onClick={()=>setMenu(false)}
          aria-current={active===key || (inWorkspace && key==='incidents')?'location':undefined}><Icon name={key==='incidents'?'total':key}/>{label}</a>)}
      </nav>
      <div className="bottom">
        <button onClick={()=>help.current?.showModal()}><Icon name="help"/>Metric guide</button>
        <div role="status"><i className={pending?'high':connected?'resolved':'critical'}/>{pending?'Checking API':connected?'API connected':'API unavailable'}</div>
      </div>
    </aside>
    {inWorkspace ? <IncidentWorkspace key={active} route={active}/> : <main>
      <header><div><h1>Operations overview</h1><span className="demo"><Icon name="flask"/>Simulation</span></div>
        <div><small aria-live="polite">{updated && 'Updated '+updated}</small>
          <button disabled={pending} onClick={refresh}><Icon name="refresh"/>{pending?'Refreshing…':'Refresh'}</button>
        </div>
      </header>
      {error && <p className="error" role="alert">Dashboard unavailable. {data && 'Showing the previous snapshot. '}Check the local API and refresh.</p>}
      {data ? <Panels data={data}/> : pending && <p role="status">Loading incident data…</p>}
    </main>}
    <dialog ref={help} aria-labelledby="guide"><h2 id="guide">Metric guide</h2>
      <p>Open includes investigating incidents. Critical counts all incidents assigned critical severity. Severity covers the full incident list.</p>
      <p>Hosts use their latest simulated samples. Service downtime takes priority. CPU, memory or disk usage of 90% or more is critical. Warning starts at 80%.</p>
      <p>Success counts passed recovery checks divided by all completed checks. Resolution time averages creation to last resolution for currently resolved incidents. A dash means no eligible observations.</p>
      <p>Refresh time is local. Chart and incident times are UTC. Dates in activity use month-day.</p>
      <button onClick={()=>help.current?.close()}>Close</button>
    </dialog>
  </div>
}

createRoot(document.getElementById('root')!).render(<Dashboard />)
