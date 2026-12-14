import { levels } from './dashboard'

export type Severity = typeof levels[number]
export type Status = 'open' | 'investigating' | 'resolved'
export type Incident = {
  id:number; title:string; asset:string; severity:Severity; status:Status; created_at:string; description:string
}
type History = { id:number; at:string; kind:string; status:Status; severity:Severity }
export type Detail = Incident & {history:History[]}
type Reading = {id:string; at:string; name:string; value:number; unit:string}
type Log = {id:string; at:string; level:string; message:string}
export type Evidence = {id:number; asset:string; simulated:true; metrics:Reading[]; logs:Log[]}
export type Draft = Pick<Incident,'title'|'asset'|'severity'|'description'>
export type Changes = { severity?:Severity; status?:'investigating' }
export const pageSize = 10

const root = '/api/incidents'
async function json(path:string, options:RequestInit = {}) {
  const response = await fetch(path, {cache:'no-store', signal:AbortSignal.timeout(8000), ...options})
  if (!response.ok) {
    const messages:Record<number,string> = {
      404:'Incident not found.', 409:'This incident changed. Reload before editing.',
      422:'Review the incident fields and try again.',
    }
    throw new Error(messages[response.status] ?? 'The incident API is unavailable.')
  }
  return response.json()
}
const validTime = (at:unknown) => typeof at === 'string' && Number.isFinite(Date.parse(at))
function isIncident(row:Incident) {
  return row && Number.isSafeInteger(row.id) && row.id > 0 && levels.includes(row.severity)
    && ['open','investigating','resolved'].includes(row.status) && validTime(row.created_at)
    && [row.title,row.asset,row.description].every(s=>typeof s==='string')
}
function detail(row:Detail, id?:number):Detail {
  if (!isIncident(row) || (id !== undefined && row.id !== id) || !Array.isArray(row.history)
    || !row.history.every(h=>h && Number.isInteger(h.id) && validTime(h.at)
      && typeof h.kind==='string' && levels.includes(h.severity) && ['open','investigating','resolved'].includes(h.status))) {
    throw new Error('Invalid incident details.')
  }
  return row
}
export async function listIncidents(severity:string, status:string, page:number):Promise<Incident[]> {
  const query = new URLSearchParams({limit:String(pageSize+1),offset:String(page*pageSize)})
  if (severity) query.set('severity',severity)
  if (status) query.set('status',status)
  const rows = await json(root+'?'+query)
  if (!Array.isArray(rows) || !rows.every(isIncident)) throw new Error('Invalid incident list.')
  return rows
}
export async function loadCase(id:number) {
  const [row, signals] = await Promise.all([json(root+'/'+id),json(root+'/'+id+'/evidence')])
  const incident = detail(row,id)
  const e:Evidence = signals
  if (!e || e.id !== id || e.asset !== incident.asset || e.simulated !== true
      || !Array.isArray(e.metrics) || !e.metrics.every(m=>m && validTime(m.at) && Number.isFinite(m.value)
        && [m.id,m.name,m.unit].every(s=>typeof s === 'string'))
      || !Array.isArray(e.logs) || !e.logs.every(l=>l && validTime(l.at)
        && [l.id,l.level,l.message].every(s=>typeof s === 'string'))) throw new Error('Invalid incident evidence.')
  return {incident,evidence:e}
}
export async function saveIncident(body:Draft|Changes, id?:number) {
  const row = await json(id === undefined ? root : root+'/'+id, {
    method:id === undefined ? 'POST':'PATCH', headers:{'Content-Type':'application/json'},body:JSON.stringify(body),
  })
  return detail(row,id)
}
export function observations(e:Evidence, type:string, time:string) {
  const rows = [
    ...e.logs.map(l=>({id:l.id,at:l.at,type:'Log',label:l.level,text:l.message})),
    ...e.metrics.map(m=>({id:m.id,at:m.at,type:'Metric',label:m.name,text:m.value+' '+m.unit})),
  ]
  return rows.filter(r=>(!type || r.type===type) && (!time || r.at===time))
    .sort((a,b)=>b.at.localeCompare(a.at) || a.type.localeCompare(b.type) || a.id.localeCompare(b.id))
}
export const incidentLabel = (id:number) => 'INC-'+String(id).padStart(3,'0')
export const utc = (at:string) => new Date(at).toISOString().slice(0,19).replace('T',' ')+' UTC'
