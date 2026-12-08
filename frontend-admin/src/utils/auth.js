export function getToken() { return sessionStorage.getItem('yd_admin_token') || '' }
export function getUsername() { return sessionStorage.getItem('yd_admin_username') || '' }
export function getAvatarUrl() { return sessionStorage.getItem('yd_admin_avatar') || '' }

export function setAuth({ token, admin }) {
  sessionStorage.setItem('yd_admin_token', token)
  sessionStorage.setItem('yd_admin_username', admin.nickname || admin.username)
  sessionStorage.setItem('yd_admin_avatar', admin.avatar || '')
}

export function clearAuth() {
  for (const key of ['yd_admin_token', 'yd_admin_username', 'yd_admin_avatar']) sessionStorage.removeItem(key)
}
