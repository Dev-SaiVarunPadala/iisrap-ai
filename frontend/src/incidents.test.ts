import { afterEach, expect, it, vi } from 'vitest'
import { listIncidents, loadCase, observations, saveIncident } from './incidents'

const row={id:1,title:'Worker load',asset:'test',severity:'high' as const,status:'open' as const,
  created_at:'2026-12-08T08:10:00Z',description:'',history:[]}
const evidence={id:1,asset:'test',simulated:true as const,metrics:[
  {id:'m1',at:row.created_at,name:'cpu',unit:'%',value:96}],logs:[
  {id:'l1',at:row.created_at,level:'ERROR',message:'retry timeout'},
  {id:'l0',at:'2026-12-08T08:05:00Z',level:'WARN',message:'retry'}]}
afterEach(()=>vi.unstubAllGlobals())
it('requests both filters and a lookahead row from the correct offset', async()=>{
  const request=vi.fn().mockResolvedValue(Response.json([row]))
  vi.stubGlobal('fetch',request)
  expect(await listIncidents('high','open',1)).toEqual([row])
  expect(request.mock.calls[0][0]).toBe('/api/incidents?limit=11&offset=10&severity=high&status=open')
})
it('creates incidents and updates triage via scoped API routes',async()=>{
  const request=vi.fn().mockImplementation(()=>Promise.resolve(Response.json(row)))
  vi.stubGlobal('fetch',request)
  await saveIncident({title:row.title,asset:row.asset,severity:'high',description:''})
  await saveIncident({status:'investigating'},1)
  expect(request.mock.calls[0][1].method).toBe('POST')
  expect(request.mock.calls[1].slice(0,1)).toEqual(['/api/incidents/1'])
  expect(request.mock.calls[1][1]).toMatchObject({method:'PATCH',body:'{"status":"investigating"}'})
})
it.each([{id:2},{asset:'other'},{simulated:false},{logs:[{}]}])('rejects mismatched or malformed evidence %j',async invalid=>{
  vi.stubGlobal('fetch',vi.fn().mockResolvedValueOnce(Response.json(row))
    .mockResolvedValueOnce(Response.json({...evidence,...invalid})))
  await expect(loadCase(1)).rejects.toThrow('Invalid incident evidence')
})
it('correlates logs and metrics by timestamp and preserves original evidence IDs',()=>{
  expect(observations(evidence,'',row.created_at).map(r=>r.id)).toEqual(['l1','m1'])
  expect(observations(evidence,'Log','').map(r=>r.id)).toEqual(['l1','l0'])
  expect(observations(evidence,'Metric','')[0].text).toBe('96 %')
  expect(observations({...evidence,logs:[],metrics:[]},'','')).toEqual([])
})
it('surfaces conflicts without retrying writes',async()=>{
  const request=vi.fn().mockResolvedValue(new Response(null,{status:409}))
  vi.stubGlobal('fetch',request)
  await expect(saveIncident({severity:'low'},1)).rejects.toThrow('Reload')
  expect(request).toHaveBeenCalledTimes(1)
})
it('accepts a resolved incident returned by the API and rejects an unknown status',async()=>{
  const resolved={...row,status:'resolved',history:[{id:2,at:row.created_at,kind:'resolved',status:'resolved',severity:'high'}]}
  vi.stubGlobal('fetch',vi.fn().mockResolvedValue(Response.json([resolved])))
  expect((await listIncidents('','resolved',0))[0].status).toBe('resolved')
  vi.stubGlobal('fetch',vi.fn().mockResolvedValue(Response.json([{...resolved,status:'invalid'}])))
  await expect(listIncidents('','',0)).rejects.toThrow('Invalid incident list')
})
