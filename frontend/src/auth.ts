import { InMemoryWebStorage, UserManager, WebStorageStateStore } from 'oidc-client-ts'

export function configuration(env: Record<string, string | undefined>, origin: string) {
  const pool = env.VITE_COGNITO_POOL_ID,
    client = env.VITE_COGNITO_CLIENT_ID,
    domain = env.VITE_COGNITO_DOMAIN
  const api = env.VITE_API_URL?.replace(/\/+$/, '')
  const local = /^http:\/\/(localhost|127\.0\.0\.1)(:\d+)?$/.test(origin)
  if (
    local &&
    !pool &&
    !client &&
    !domain &&
    (!api || /^http:\/\/(localhost|127\.0\.0\.1)(:\d+)?$/.test(api))
  )
    return null
  if (
    !origin.startsWith('https://') ||
    !/^ap-south-1_[a-zA-Z0-9]+$/.test(pool || '') ||
    !client ||
    !/^\w+$/.test(client) ||
    !domain ||
    !/^https:\/\/[a-z0-9-]+\.auth\.ap-south-1\.amazoncognito\.com$/.test(domain) ||
    !/^https:\/\/[a-z0-9]+\.execute-api\.ap-south-1\.amazonaws\.com$/.test(api || '')
  )
    throw Error('Incomplete or invalid Mumbai deployment configuration.')
  return {
    authority: 'https://cognito-idp.ap-south-1.amazonaws.com/' + pool,
    client_id: client,
    redirect_uri: origin + '/',
    domain,
  }
}

export const hosted =
  Boolean(import.meta.env.VITE_COGNITO_POOL_ID) ||
  !['127.0.0.1', 'localhost'].includes(location.hostname)
export let publicDemo = hosted
export function enterSellerWorkspace() {
  publicDemo = false
}
export function signIn() {
  return manager?.signinRedirect().catch(() => location.assign('/?signin=failed'))
}

let manager: UserManager | undefined
let logoutUrl: string
export function configure() {
  const settings = configuration(import.meta.env, location.origin)
  if (!settings) return
  const { domain, ...oidc } = settings
  logoutUrl =
    domain +
    '/logout?' +
    new URLSearchParams({ client_id: oidc.client_id, logout_uri: oidc.redirect_uri })
  manager = new UserManager({
    ...oidc,
    response_type: 'code',
    scope: 'openid',
    automaticSilentRenew: false,
    loadUserInfo: false,
    metadata: {
      issuer: oidc.authority,
      authorization_endpoint: domain + '/oauth2/authorize',
      token_endpoint: domain + '/oauth2/token',
      revocation_endpoint: domain + '/oauth2/revoke',
    },
    userStore: new WebStorageStateStore({ store: new InMemoryWebStorage() }),
    stateStore: new WebStorageStateStore({ store: sessionStorage }),
  })
  return manager
}
export async function accessToken() {
  const user = await manager?.getUser()
  if (!user?.access_token || user.expired) throw Error('Session expired. Sign in again.')
  return user.access_token
}
export async function signOut() {
  if (!manager) return
  try {
    await manager.revokeTokens(['refresh_token'])
  } catch {
    /* Clear the local session even if offline. */
  }
  await manager.removeUser()
  location.replace(logoutUrl)
}
