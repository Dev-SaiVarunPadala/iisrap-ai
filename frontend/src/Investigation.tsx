import { useEffect, useState } from 'react'
import type { Evidence } from './incidents'

type Hypothesis = {explanation:string; rationale:string; limitation:string; alternative:string;
  confidence:string; evidence_ids:string[]}
export type Report = {investigation_id:string; incident_id:number; provider:string; ruleset_version:string;
  findings:{summary:string; facts:(Evidence['metrics'][number]|Evidence['logs'][number])[];
    hypotheses:Hypothesis[]; recommended_action:string|null}; trace:{source:string;fallback_reason:string|null;latency_ms:number}|null}

export function checkedReport(data:Report, id:number):Report {
  if(data?.incident_id!==id || !data.investigation_id || !Array.isArray(data.findings?.facts)
    || !Array.isArray(data.findings.hypotheses)) throw new Error('Invalid incident report')
  const ids=new Set(data.findings.facts.map(f=>f.id))
  if(data.findings.hypotheses.some(h=>!Array.isArray(h.evidence_ids)||h.evidence_ids.some(ref=>!ids.has(ref))))
    throw new Error('Report cites missing evidence')
  return data
}

export function Investigation({id}:{id:number}) {
  const [report,setReport]=useState<Report>()
  const [busy,setBusy]=useState(true)
  const [error,setError]=useState('')
  const path='/api/incidents/'+id+'/investigations'
  useEffect(()=>{
    const controller=new AbortController()
    async function load(){
      try{
        const response=await fetch(path+'/latest',{signal:AbortSignal.any([controller.signal,AbortSignal.timeout(8000)])})
        if(response.status===404)return
        if(!response.ok)throw new Error()
        const result=checkedReport(await response.json(),id)
        if(!controller.signal.aborted)setReport(result)
      }catch{if(!controller.signal.aborted)setError('Could not load the saved investigation.')}
      finally{if(!controller.signal.aborted)setBusy(false)}
    }
    void load()
    return ()=>controller.abort()
  },[id,path])
  async function investigate(){
    setBusy(true);setError('')
    try {
      const response=await fetch(path,{method:'POST',signal:AbortSignal.timeout(12000)})
      if(!response.ok)throw new Error()
      setReport(checkedReport(await response.json(),id))
    }catch{setError('Investigation unavailable. Check the local API and retry.')}
    finally{setBusy(false)}
  }
  return <section><div className="heading"><h2>Investigation</h2><button disabled={busy} onClick={investigate}>{busy?'Loading…':'Investigate incident'}</button></div>
    {error && <p role="alert">{error}</p>}
    {!report && !busy && !error && <p>Run the offline investigation to assess the available evidence.</p>}
    {report && <><p>{report.provider} · Rules {report.ruleset_version}{report.trace && ' · '+report.trace.latency_ms+' ms'}
      {report.trace?.fallback_reason && ' · Fallback: '+report.trace.fallback_reason}</p><p>{report.findings.summary}</p>
      <h3>Observed facts</h3><ul>{report.findings.facts.map(f=><li key={f.id} id={'fact-'+f.id}>
        {'message' in f?f.message:f.name+' '+f.value+' '+f.unit} <code>{f.id}</code></li>)}</ul>
      <h3>Hypotheses</h3>{report.findings.hypotheses.map(h=><div key={h.explanation}>
        <b>{h.explanation}</b><p>Confidence · {h.confidence}. {h.rationale}</p>
        <p>Limitation · {h.limitation}</p><p>Alternative · {h.alternative}</p>
        <details><summary>Supporting observations ({h.evidence_ids.length})</summary><ul>{h.evidence_ids.map(ref=>{
          const fact=report.findings.facts.find(f=>f.id===ref)!
          return <li key={ref}><code>{ref}</code> · {'message' in fact?fact.message:fact.name+' '+fact.value+' '+fact.unit}</li>
        })}</ul></details></div>)}
      <p>Recommended simulation · {report.findings.recommended_action??'None'}</p></>}
  </section>
}
