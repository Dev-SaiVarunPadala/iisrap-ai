export async function checkHealth(request: typeof fetch = fetch): Promise<boolean> {
  try {
    const response = await request('/api/health', {
      cache: 'no-store',
      signal: AbortSignal.timeout(5000),
    })
    if (!response.ok) return false
    const data: unknown = await response.json()
    return typeof data === 'object' && data !== null &&
      'service' in data && data.service === 'iisrap-api' &&
      'status' in data && data.status === 'ok'
  } catch {
    // A timeout, network failure or invalid JSON cannot establish liveness.
    return false
  }
}
