import { useEffect, useState } from 'react'
import { utc } from './incidents'

type Event={id:number;at:string;kind:string;source_id:string;actor_type:string;metadata:Record<string,string>}
type Report={simulated:true;incident:{id:number;title:string;asset:string;status:string;severity:string};
  timeline:Event[];investigations:{investigation_id:string;findings:{summary:string;facts:{id:string}[]}}[];
  proposals:{id:string;action:string;target:string;status:string;decision:{actor:string;actor_type:string;decision:string}|null;
    execution:{outcome:string}|null;verification:{status:string;summary:string;evidence_ids:string[]}|null}[]}

export function checkedAuditReport(value:Report,id:number):Report {
  if(value?.simulated!==true || value.incident?.id!==id || !Array.isArray(value.timeline)
    || !Array.isArray(value.investigations) || !Array.isArray(value.proposals)
    || value.timeline.some(event=>!Number.isInteger(event.id)||!event.at||!event.kind||!event.source_id))
    throw new Error("Invalid audit report.")
  return value
}

async function read(path:string){
  const response=await fetch(path,{cache:'no-store',signal:AbortSignal.timeout(8000)})
  if(!response.ok)throw new Error('Audit records unavailable.')
  return response.json()
}

export function AuditReport({id,revision=0}:{id:number;revision?:number}){
  const [report,setReport]=useState<Report>()
  const [error,setError]=useState('')
  const [busy,setBusy]=useState(true)
  const [attempt,retry]=useState(0)
  useEffect(()=>{let active=true;setBusy(true);setReport(undefined);setError('')
    read('/api/incidents/'+id+'/report').then(value=>{if(active)setReport(checkedAuditReport(value,id))})
      .catch(e=>{if(active)setError(e instanceof Error?e.message:'Report unavailable.')})
      .finally(()=>{if(active)setBusy(false)})
    return ()=>{active=false}
  },[id,attempt,revision])
  return <section><div className="heading"><h2>Audit and incident report</h2>
    <button onClick={()=>retry(n=>n+1)} disabled={busy}>Refresh report</button>
    <a href={'/api/incidents/'+id+'/report'} download={'incident-'+id+'.json'}>Export JSON</a></div>
    {busy&&<p role="status">Loading audit report…</p>}
    {error&&<p role="alert">{error}<button onClick={()=>{setError('');retry(n=>n+1)}}>Retry</button></p>}
    {report&&!busy&&<><p>Simulated data · {report.incident.title} · {report.incident.status}</p>
      <h3>Lifecycle timeline</h3>{report.timeline.length===0?<p>No audit events recorded for this incident.</p>:
        <ol>{report.timeline.map(event=><li key={event.id}><time dateTime={event.at}>{utc(event.at)}</time> · {event.kind}
          <small> Source {event.source_id}{event.actor_type==='demo_attribution'?' · Demo approver attribution':''}</small></li>)}</ol>}
      <h3>Investigation</h3>{report.investigations.length===0?<p>No saved investigation.</p>:report.investigations.map(item=>
        <p key={item.investigation_id}>{item.findings.summary} · Evidence {item.findings.facts.map(f=>f.id).join(', ')||'none'}</p>)}
      <h3>Remediation and recovery</h3>{report.proposals.length===0?<p>No proposal recorded.</p>:report.proposals.map(item=>
        <div key={item.id}><p>{item.action} · {item.target} · {item.status}</p>
          <p>Decision · {item.decision?item.decision.decision+' by '+item.decision.actor+' (demo attribution)':'Pending'}</p>
          <p>Execution · {item.execution?.outcome??'Unavailable'}</p>
          <p>Verification · {item.verification?.status??'Unavailable'} · {item.verification?.summary??''}</p>
          <p>Evidence IDs · {item.verification?.evidence_ids.join(', ')||'none'}</p></div>)}</>}
  </section>
}
