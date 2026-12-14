import { expect,it } from 'vitest'
import { checkedReport,type Report } from './Investigation'
const empty={incident_id:1,investigation_id:'test',findings:{facts:[],hypotheses:[]}} as unknown as Report
it('accepts scoped abstention reports',()=>expect(checkedReport(empty,1)).toBe(empty))
it('rejects reports for other incidents',()=>expect(()=>checkedReport(empty,2)).toThrow())
it('rejects dangling claim references',()=>{
  const bad={...empty,findings:{facts:[],hypotheses:[{evidence_ids:['foreign']}]}} as unknown as Report
  expect(()=>checkedReport(bad,1)).toThrow()
})
