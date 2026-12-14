import { Investigation } from "./Investigation"
import { AuditReport } from "./AuditReport"
import { Remediation } from "./Remediation"
import { useEffect, useState, type FormEvent } from 'react'
import { levels } from './dashboard'
import { incidentLabel, listIncidents, loadCase, observations, pageSize, saveIncident, utc,
  type Detail, type Evidence, type Incident, type Severity, type Changes } from './incidents'
import './incidents.css'

const message = (error:unknown) => error instanceof Error ? error.message : 'Request failed.'
function useRead<T>(load:()=>Promise<T>, key:string) {
  const [attempt,retry] = useState(0)
  const [result,set] = useState<{key:string;data?:T;error?:string}>()
  const version = key+'|'+attempt
  useEffect(()=>{
    let current = true
    load().then(data=>{if(current)set({key:version,data})})
      .catch(error=>{if(current)set({key:version,error:message(error)})})
    return ()=>{current=false}
  },[version])
  return {...(result?.key===version ? result : {}),reload:()=>retry(n=>n+1)}
}
function Feedback({error,reload}:{error?:string;reload:()=>void}) {
  return error ? <div role="alert" className="error">{error}<button onClick={reload}>Retry</button></div>
    : <p role="status">Loading incident records…</p>
}
function SeverityOptions() {return <>{levels.map(s=><option key={s}>{s}</option>)}</>}
function Create() {
  const [error,setError]=useState('')
  const [busy,setBusy]=useState(false)
  async function submit(event:FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if(busy)return
    const form=new FormData(event.currentTarget)
    const field=(key:string)=>String(form.get(key)??'').trim()
    if(!field('title') || !field('asset')) {setError('Enter a title and an asset.');return}
    setBusy(true)
    setError('')
    try {
      const result=await saveIncident({title:field('title'),asset:field('asset'),severity:field('severity') as Severity,description:field('description')})
      location.hash='incidents/'+result.id
    } catch(e){setError(message(e)+' Check the incident list before submitting again.');setBusy(false)}
  }
  return <section><h2>Create incident</h2><form onSubmit={submit}>
    <label>Title<input name="title" required maxLength={160}/></label>
    <label>Affected asset<input name="asset" required maxLength={128}/></label>
    <label>Severity<select name="severity" defaultValue="medium"><SeverityOptions/></select></label>
    <label>Description<textarea name="description" maxLength={2000} rows={3}/></label>
    {error && <p role="alert" className="error">{error}</p>}
    <button disabled={busy}>{busy?'Saving…':'Save incident'}</button>
  </form></section>
}
function Queue(){
  const [severity,setSeverity]=useState(''), [status,setStatus]=useState(''), [page,setPage]=useState(0)
  const rows=useRead<Incident[]>(()=>listIncidents(severity,status,page),[severity,status,page].join('/'))
  return <section><div className="heading"><h2>Incident queue</h2><a className="action" href="#incidents/new">Create incident</a></div>
    <div className="filters"><label>Severity<select value={severity} onChange={e=>{setSeverity(e.target.value);setPage(0)}}>
      <option value="">All severities</option><SeverityOptions/></select></label>
      <label>Status<select value={status} onChange={e=>{setStatus(e.target.value);setPage(0)}}>
      <option value="">All statuses</option><option>open</option><option>investigating</option><option>resolved</option></select></label></div>
    {!rows.data ? <Feedback {...rows}/> : <>
      {rows.data.length===0 && <p role="status">No incidents match these filters.</p>}
      {rows.data.slice(0,pageSize).map(i=><a key={i.id} className="queue-row" href={'#incidents/'+i.id}>
        <span className={'badge '+i.severity}>{i.severity}</span><div><b>{i.title}</b>
        <small>{incidentLabel(i.id)} · {i.asset}</small></div><span>{i.status}</span></a>)}
      <div className="paging"><button disabled={page===0} onClick={()=>setPage(page-1)}>Previous</button>
        <small>Page {page+1}</small><button disabled={rows.data.length<=pageSize} onClick={()=>setPage(page+1)}>Next</button></div>
    </>}
  </section>
}
function Explorer({e}:{e:Evidence}){
  const [type,setType]=useState(''),[at,setAt]=useState('')
  const all=observations(e,'','')
  const rows=observations(e,type,at)
  return <section><h2>Evidence explorer</h2><p>Simulated signals from {e.asset} · {e.logs.length} logs · {e.metrics.length} measurements</p>
    {all.length>0 && <div className="filters"><label>Evidence type<select value={type} onChange={ev=>setType(ev.target.value)}>
      <option value="">Logs and metrics</option><option value="Log">Logs</option><option value="Metric">Metrics</option></select></label>
      <label>Observation time<select value={at} onChange={ev=>setAt(ev.target.value)}><option value="">All times</option>
      {[...new Set(all.map(r=>r.at))].map(t=><option key={t} value={t}>{utc(t)}</option>)}</select></label></div>}
    {!rows.length && <p role="status">{all.length?'No observations match these filters.':'No evidence has been recorded for this incident.'}</p>}
    {[...new Set(rows.map(r=>r.at))].map(t=><div key={t} className="signal-group"><h3>{utc(t)}</h3>
      {rows.filter(r=>r.at===t).map(r=><div className="signal" key={r.id}>
        <small>{r.type} · {r.label}</small><span>{r.text}</span><code>{r.id}</code></div>)}</div>)}
  </section>
}
function RecordView({initial,evidence,reload}:{initial:Detail;evidence:Evidence;reload:()=>void}){
  const [incident,setIncident]=useState(initial),[severity,setSeverity]=useState(initial.severity)
  const [busy,setBusy]=useState(false),[error,setError]=useState('')
  const [reportRevision,setReportRevision]=useState(0)
  useEffect(()=>{setIncident(initial);setSeverity(initial.severity)},[initial])
  async function change(body:Changes){
    setBusy(true);setError('')
    try{const result=await saveIncident(body,incident.id);setIncident(result);setSeverity(result.severity)}
    catch(e){setError(message(e))}finally{setBusy(false)}
  }
  return <>
    <section><small>{incidentLabel(incident.id)} · {incident.asset}</small><h2>{incident.title}</h2>
      <p>{incident.description || 'No description supplied.'}</p>
      <p>Created {utc(incident.created_at)} · Status <b>{incident.status}</b></p>
      <div className="filters"><label>Assigned severity<select disabled={busy} value={severity} onChange={e=>setSeverity(e.target.value as Severity)}><SeverityOptions/></select></label>
        <button disabled={busy || severity===incident.severity} onClick={()=>change({severity})}>Save severity</button>
        {incident.status==='open' && <button disabled={busy} onClick={()=>change({status:'investigating'})}>Mark investigating</button>}
      </div>{error && <div className="error" role="alert">{error}<button onClick={reload}>Reload incident</button></div>}
    </section>
    <section><h2>Incident history</h2><ol>{incident.history.map(h=><li key={h.id}><time dateTime={h.at}>{utc(h.at)}</time> · {h.kind} · {h.status} · {h.severity}</li>)}</ol></section>
    <Investigation id={incident.id}/>
    <Remediation id={incident.id} eligible={incident.status === 'open' || incident.status === 'investigating'}
      onVerified={()=>{reload();setReportRevision(n=>n+1)}}/>
    <AuditReport id={incident.id} revision={reportRevision}/>
    <Explorer e={evidence}/>
  </>
}
function CasePage({id}:{id:number}){
  const result=useRead(()=>loadCase(id),String(id))
  return result.data ? <RecordView initial={result.data.incident} evidence={result.data.evidence} reload={result.reload}/> : <Feedback {...result}/>
}
export function IncidentWorkspace({route}:{route:string}){
  const id=route.slice('incidents/'.length)
  return <main className="workspace"><header><div><h1>Incident workspace</h1><span className="demo">Simulation</span></div>
    {route!=='incidents' && <a href="#incidents">← Incident queue</a>}</header>
    {route==='incidents'?<Queue/>:id==='new'?<Create/>:/^[1-9]\d*$/.test(id) && Number.isSafeInteger(Number(id))?<CasePage key={id} id={Number(id)}/>:<p role="alert">Invalid incident address.</p>}
  </main>
}
