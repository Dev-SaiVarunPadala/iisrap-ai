import { useEffect, useState } from 'react'

type Proposal={id:string;incident_id:number;investigation_id:string;incident_version:number;
  action:string;target:string;risk:'low'|'medium';expected_impact:string;status:'pending'|'approved'|'rejected';created_at:string}
type Decision={proposal:Proposal;actor:string;decision:'approved'|'rejected';decided_at:string}
type Execution={id:string;outcome:'succeeded'|'failed';detail:string}
type Verification={id:string;status:'recovered'|'not_recovered'|'insufficient_evidence';summary:string;evidence_ids:string[]}
const base=(id:number)=>'/api/incidents/'+id+'/remediations'
async function request(path:string,init?:RequestInit){
  const response=await fetch(path,{cache:'no-store',signal:AbortSignal.timeout(8000),...init})
  if(!response.ok)throw new Error(response.status===409?'The proposal is stale or already decided. Reload the incident.':'Remediation request failed.')
  return response.json()
}
export function Remediation({id,eligible,onVerified}:{id:number;eligible:boolean;onVerified?:()=>void}){
  const [proposal,setProposal]=useState<Proposal>()
  const [actor,setActor]=useState('')
  const [busy,setBusy]=useState(false)
  const [error,setError]=useState('')
  const [execution,setExecution]=useState<Execution>()
  const [verification,setVerification]=useState<Verification>()
  async function load(){
    try{setProposal(await request(base(id)+'/latest'))}
    catch(e){if(e instanceof Error && !e.message.startsWith('Remediation request'))setError(e.message)}
  }
  useEffect(()=>{let active=true
    request(base(id)+'/latest').then(value=>{if(active)setProposal(value)})
      .catch(()=>{if(active)setProposal(undefined)})
    return ()=>{active=false}
  },[id])
  useEffect(()=>{let active=true
    if(proposal?.status==='approved')request(base(id)+'/'+proposal.id+'/execution')
      .then(value=>{if(active)setExecution(value)})
      .catch(()=>{if(active)setExecution(undefined)})
    return ()=>{active=false}
  },[id,proposal?.id,proposal?.status])
  useEffect(()=>{let active=true
    if(proposal&&execution)request(base(id)+'/'+proposal.id+'/verification')
      .then(value=>{if(active)setVerification(value)})
      .catch(()=>{if(active)setVerification(undefined)})
    return ()=>{active=false}
  },[id,proposal?.id,execution?.id])
  async function propose(){
    setBusy(true);setError('')
    try{setProposal(await request(base(id),{method:'POST'}))}
    catch(e){setError(e instanceof Error?e.message:'Request failed.')}
    finally{setBusy(false)}
  }
  async function decide(decision:'approved'|'rejected'){
    if(!proposal || !actor.trim() || busy)return
    setBusy(true);setError('')
    try{const result:Decision=await request(base(id)+'/'+proposal.id+'/decision',{
      method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({actor:actor.trim(),decision})
    });setProposal(result.proposal)}
    catch(e){setError(e instanceof Error?e.message:'Request failed.');await load()}
    finally{setBusy(false)}
  }
  async function execute(){
    if(!proposal||busy)return
    setBusy(true);setError('')
    try{setExecution(await request(base(id)+'/'+proposal.id+'/execute',{method:'POST',headers:{'Content-Type':'application/json'},body:'{}'}))}
    catch(e){setError(e instanceof Error?e.message:'Request failed.')}
    finally{setBusy(false)}
  }
  async function verify(){
    if(!proposal||!execution||busy)return
    setBusy(true);setError('')
    try{setVerification(await request(base(id)+'/'+proposal.id+'/verify',{method:'POST'}));onVerified?.()}
    catch(e){setError(e instanceof Error?e.message:'Request failed.')}
    finally{setBusy(false)}
  }
  return <section><h2>Remediation approval</h2>
    {!proposal && <><p>Proposals use only the latest validated investigation and a predefined simulated action.</p>
      <button disabled={!eligible||busy} onClick={propose}>{busy?'Saving…':'Prepare remediation proposal'}</button>
      {!eligible&&<p>Run an investigation with a supported action first.</p>}</>}
    {proposal && <><p><b>{proposal.action}</b> for {proposal.target}</p>
      <p>Risk · {proposal.risk}</p><p>Expected impact · {proposal.expected_impact}</p>
      <p>Status · {proposal.status}</p><small>Proposal {proposal.id} · investigation {proposal.investigation_id} · incident version {proposal.incident_version}</small>
      {proposal.status==='pending'&&<><label>Your approver name<input maxLength={120} value={actor} onChange={e=>setActor(e.target.value)}/></label>
        <div className="filters"><button disabled={!actor.trim()||busy} onClick={()=>decide('approved')}>Approve this action</button>
          <button disabled={!actor.trim()||busy} onClick={()=>decide('rejected')}>Reject this action</button></div>
        <p>Approval records a decision. The separate simulation step controls execution.</p></>}
      {proposal.status==='approved'&&<><button disabled={busy||!!execution} onClick={execute}>{busy?'Executing simulation…':'Execute approved simulation'}</button>
        <p>Execution changes simulated evidence only. Recovery is checked separately.</p></>}
      {execution&&<p role="status">Simulation {execution.outcome}: {execution.detail}</p>}
      {execution&&<section><h3>Recovery verification</h3><button disabled={busy||!!verification} onClick={verify}>Verify recovery</button>
        {verification&&<><p role="status">{verification.status}: {verification.summary}</p>
          <p>Evidence IDs · {verification.evidence_ids.join(', ')||'None'}</p></>}</section>}
    </>}
    {error&&<p role="alert" className="error">{error}<button onClick={load}>Reload proposal</button></p>}
  </section>
}
