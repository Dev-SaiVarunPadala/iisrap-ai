import { expect, it } from 'vitest'
import { checkedAuditReport } from './AuditReport'

const report={simulated:true as const,incident:{id:2,title:'Disk pressure',asset:'logs-01',status:'resolved',severity:'critical'},
  timeline:[{id:1,at:'2026-12-08T08:10:00Z',kind:'resolved',source_id:'3',actor_type:'system',metadata:{}}],
  investigations:[],proposals:[]}
it('accepts a scoped synthetic report with an ordered source event',()=>{
  expect(checkedAuditReport(report,2)).toBe(report)
})
it('rejects another incident and untraceable events',()=>{
  expect(()=>checkedAuditReport(report,1)).toThrow()
  expect(()=>checkedAuditReport({...report,timeline:[{...report.timeline[0],source_id:''}]},2)).toThrow()
})
