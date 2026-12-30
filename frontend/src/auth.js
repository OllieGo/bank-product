import { reactive } from 'vue'

import { fetchMe } from './api/auth'

export const auth = reactive({
  loaded: false,
  authenticated: false,
  auth_enabled: true,
  username: null,
  display_name: null,
})

export async function loadAuth(force = false) {
  if (auth.loaded && !force) return auth
  try {
    const data = await fetchMe()
    Object.assign(auth, data, { loaded: true })
  } catch {
    Object.assign(auth, { loaded: true, authenticated: false, username: null, display_name: null })
  }
  return auth
}

export function resetAuth() {
  Object.assign(auth, { loaded: true, authenticated: false, username: null, display_name: null })
}
