'use client'
import {useEffect, useState, useCallback} from 'react'

// A random id kept in this browser. A hosted API uses it to give each visitor their own private data.
function sessionId() {
  let id = localStorage.getItem('foundry-session')
  if (!id) {
    id = Array.from(crypto.getRandomValues(new Uint8Array(24)), b => b.toString(16).padStart(2, '0')).join('')
    localStorage.setItem('foundry-session', id)
  }
  return id
}

export async function api(path, method = 'GET', payload) {
  const file = payload instanceof Blob
  const res = await fetch('/api/' + path, {
    method, cache: 'no-store',
    headers: {'X-Session': sessionId(), ...(payload && !file ? {'Content-Type': 'application/json'} : {})},
    body: payload === undefined ? undefined : file ? payload : JSON.stringify(payload),
  })
  if (!res.ok) {
    const err = await res.json().catch(() => ({}))
    throw Error(typeof err.detail === 'string' ? err.detail : 'Request failed. Is the API running?')
  }
  return res.json()
}

export function useLoad(path) {
  const [data, setData] = useState(null)
  const [error, setError] = useState('')
  const reload = useCallback(() => {
    setError('')
    return api(path).then(setData).catch(e => setError(e.message))
  }, [path])
  useEffect(() => { reload() }, [reload])
  return {data, error, reload, setData}
}

export const STATUS_TONE = {
  'Draft': 'idle', 'Local preview': 'info', 'Test sent': 'info', 'Contacted': 'info',
  'Replied': 'good', 'Meeting booked': 'good', 'Not interested': 'idle', 'Follow-up due': 'warn', 'Closed': 'idle',
}
