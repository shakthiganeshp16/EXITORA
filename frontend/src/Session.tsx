import { useState, useEffect, type ReactNode } from 'react'
import { configure, enterSellerWorkspace } from './auth'
import { Button, Logo } from './ui'

export default function Session({ children }: { children: ReactNode }) {
  const [status, set] = useState<
    'loading' | 'local' | 'ready' | 'signed out' | 'configuration' | 'error'
  >('loading')
  const [login, bind] = useState<() => void>()
  useEffect(() => {
    let manager
    try {
      manager = configure()
    } catch {
      set('configuration')
      return
    }
    if (!manager) {
      set('local')
      return
    }
    const session = manager
    bind(() => () => {
      set('loading')
      session.signinRedirect().catch(() => set('error'))
    })
    const unsubscribe = session.events.addAccessTokenExpired(() => {
      void session.removeUser()
      location.replace('/')
    })
    const url = new URL(location.href)
    if (url.searchParams.has('code') || url.searchParams.has('error')) {
      history.replaceState(null, '', '/')
      session
        .signinRedirectCallback(url.href)
        .then((user) => {
          if (!user.access_token || user.expired) throw Error()
          enterSellerWorkspace()
          history.replaceState(null, '', '/#data')
          set('ready')
        })
        .catch(() => set('error'))
    } else set(url.searchParams.has('signin') ? 'error' : 'signed out')
    return unsubscribe
  }, [])
  if (status === 'local' || status === 'ready' || status === 'signed out') return children
  return (
    <main className="min-h-dvh grid place-items-center p-4">
      <div className="panel stack max-w-md">
        <Logo />
        <h1>Seasonal inventory intelligence</h1>
        {status === 'configuration' ? (
          <p role="alert">Deployment settings are incomplete. Contact the workspace owner.</p>
        ) : status === 'loading' ? (
          <p role="status">Connecting…</p>
        ) : (
          <>
            <p>
              Use your individual invitation to enter your workspace. Judges can load the synthetic demo
              in Data Management.
            </p>
            {status === 'error' && <p role="alert">Sign-in failed or expired. Please try again.</p>}
            <a href="/">Return to public demo</a>
            <Button onClick={login}>Sign in with Cognito</Button>
          </>
        )}
      </div>
    </main>
  )
}
