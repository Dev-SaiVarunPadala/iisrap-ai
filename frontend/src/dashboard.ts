export const levels = ['critical','high','medium','low'] as const
export const resources = ['cpu','memory','disk'] as const
export type Resource = typeof resources[number]
type Sample = { name: Resource | 'service_up'; at: string; value: number }
export type Asset = { name: string; samples: Sample[] }
export type Overview = {
  total: number; open: number; resolved: number; critical: number
  severity: Record<typeof levels[number], number>
  success_percent: number | null; mttr_minutes: number | null
  activity: {incident_id: number; title: string; asset: string; kind: string;
    severity: string; at: string; status: string}[]
  assets: Asset[]
  simulated: true
}

export function latest(asset: Asset, metric: Sample['name']) {
  return asset.samples.filter(s => s.name === metric).at(-1)?.value
}

export function condition(asset: Asset) {
  const values = resources.map(key => latest(asset, key))
  if (latest(asset, 'service_up') === 0) return 'Unavailable'
  if (values.some(value => value !== undefined && value >= 90)) return 'Critical'
  if (values.some(value => value !== undefined && value >= 80)) return 'Warning'
  if (latest(asset, 'service_up') !== 1 || values.includes(undefined)) return 'Unknown'
  return 'Healthy'
}

export function distribution(data: Pick<Overview, 'total' | 'severity'>) {
  let start = 0
  return levels.map(level => {
    const count = data.severity[level]
    const percent = data.total ? 100 * count / data.total : 0
    const segment = { level, count, percent, start }
    start += percent
    return segment
  })
}

export async function loadDashboard(request: typeof fetch = fetch): Promise<Overview> {
  const response = await request('/api/dashboard', { cache: 'no-store', signal: AbortSignal.timeout(5000) })
  if (!response.ok) throw new Error('Dashboard unavailable')
  const data = await response.json()
  const count = (n: unknown) => typeof n === 'number' && Number.isSafeInteger(n) && n >= 0
  const metric = (n: unknown) => n === null || (typeof n === 'number' && Number.isFinite(n) && n >= 0)
  if (data?.simulated !== true || !Array.isArray(data.assets) || !Array.isArray(data.activity)
      || ![data.total, data.open, data.critical, data.resolved].every(count)
      || data.open + data.resolved !== data.total || data.critical !== data.severity?.critical
      || !metric(data.mttr_minutes) || !metric(data.success_percent) || data.success_percent > 100
      || !levels.every(key => count(data.severity?.[key]))
      || levels.reduce((sum, key) => sum + data.severity[key], 0) !== data.total
      || !data.assets.every((a: Asset) => typeof a?.name === 'string' && Array.isArray(a.samples)
        && a.samples.every(s => typeof s?.at === 'string' && Number.isFinite(s.value)))
      || !data.activity.every((e: Overview['activity'][number]) => count(e?.incident_id)
        && [e.at, e.title, e.asset, e.kind, e.severity].every(v => typeof v === 'string'))) {
    throw new Error('Invalid dashboard response')
  }
  return data
}
