import { expect, it } from 'vitest'
import { checkHealth } from './health'

it('checks the same-origin endpoint and accepts a valid API response', async () => {
  let url = ''
  const result = await checkHealth(async input => {
    url = String(input)
    return Response.json({ service: 'iisrap-api', status: 'ok' })
  })
  expect(url).toBe('/api/health')
  expect(result).toBe(true)
})

it.each([
  Response.json({ status: 'ok', service: 'other' }),
  Response.json({ status: 'down', service: 'iisrap-api' }),
  Response.json({ status: 'ok', service: 'iisrap-api' }, { status: 503 }),
  new Response('invalid JSON'),
  Response.json(null),
])('rejects invalid or unsuccessful response %#', async response => {
  expect(await checkHealth(async () => response)).toBe(false)
})

it('handles a failed connection', async () => {
  expect(await checkHealth(async () => { throw new TypeError('offline') })).toBe(false)
})
