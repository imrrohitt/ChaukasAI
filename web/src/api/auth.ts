import { api } from './client'

export interface LoginResponse {
  access_token: string
  refresh_token: string
  token_type: string
  user: UserData
}

export interface UserData {
  id: number
  email: string
  name: string
  avatar: string | null
  status: string
  last_login_at: string | null
  created_at: string
  updated_at: string
  account: { id: number; name: string; slug: string; plan: string | null } | null
  role: { id: number; name: string; slug: string } | null
  permissions?: string[]
  role_slugs?: string[]
  full_access?: boolean
}

export function login(email: string, password: string) {
  return api<LoginResponse>('/auth/login', 'POST', { email, password })
}

export function getProfile() {
  return api<UserData>('/profile')
}
