import { expect, it } from 'vitest'
import { condition, distribution, latest, loadDashboard, type Asset } from './dashboard'

const asset: Asset = {name:'test', samples:[
  {name:'cpu',value:21,at:'08:00'}, {name:'cpu',value:96,at:'08:05'},
  {name:'service_up',value:1,at:'08:05'},
]}
it('uses the latest measured value', () => {
  expect(latest(asset,'cpu')).toBe(96)
  expect(condition(asset)).toBe('Critical')
})
it('prioritizes outages over saturation', () => {
  expect(condition({...asset,samples:[...asset.samples,{name:'service_up',value:0,at:'08:10'}]})).toBe('Unavailable')
})
it('does not assume missing telemetry is healthy', () => {
  expect(condition({name:'unknown', samples:[]})).toBe('Unknown')
})
it('handles an empty severity chart', () => {
  expect(distribution({total:0,severity:{critical:0,high:0,medium:0,low:0}})
    .every(s => s.percent === 0)).toBe(true)
})
it('uses unrounded percentages for chart boundaries', () => {
  const parts = distribution({total:3,severity:{critical:2,high:1,medium:0,low:0}})
  expect(parts[1].start).toBeCloseTo(66.667)
  expect(parts[2].start).toBeCloseTo(100)
})
it('rejects unrelated responses', async () => {
  await expect(loadDashboard(async () => Response.json({status:'ok'}))).rejects.toThrow()
})
it('rejects failed requests', async () => {
  await expect(loadDashboard(async () => new Response(null,{status:503}))).rejects.toThrow()
})

it('accepts an empty dashboard and rejects inconsistent counts or malformed events', async () => {
  const empty = {
    simulated:true, assets:[], activity:[], total:0, critical:0, resolved:0, open:0,
    severity:{critical:0,high:0,medium:0,low:0}, success_percent:null, mttr_minutes:null,
  }
  expect(await loadDashboard(async () => Response.json(empty))).toEqual(empty)
  for (const invalid of [{total:1},{activity:[null]},{mttr_minutes:'unknown'}]) {
    await expect(loadDashboard(async () => Response.json({...empty,...invalid}))).rejects.toThrow()
  }
})
