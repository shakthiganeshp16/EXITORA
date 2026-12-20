import { it, expect } from 'vitest'
import { configuration, accessToken } from './auth'
const env = {
  VITE_API_URL: 'https://demo.execute-api.ap-south-1.amazonaws.com',
  VITE_COGNITO_POOL_ID: 'ap-south-1_demo',
  VITE_COGNITO_CLIENT_ID: 'demo',
  VITE_COGNITO_DOMAIN: 'https://demo.auth.ap-south-1.amazoncognito.com',
}
it('permits anonymous development only on loopback', () => {
  expect(configuration({}, 'http://127.0.0.1:5173')).toBeNull()
  expect(() => configuration({}, 'https://app.example')).toThrow()
  expect(() => configuration(env, 'http://app.example')).toThrow()
})
it('pins token destinations to the expected regional endpoints', async () => {
  expect(configuration(env, 'https://app.example')?.redirect_uri).toBe('https://app.example/')
  for (const key of Object.keys(env))
    expect(() =>
      configuration({ ...env, [key]: 'https://invalid.example' }, 'https://app.example'),
    ).toThrow()
  await expect(accessToken()).rejects.toThrow('Session expired')
})
