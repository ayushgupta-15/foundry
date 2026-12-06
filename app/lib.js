'use client'
import {useEffect, useState, useCallback} from 'react'

export async function api(path, method = 'GET', payload) {
  const file = payload instanceof Blob
  const res = await fetch('/api/' + path, {
    method, cache: 'no-store',
    headers: payload && !file ? {'Content-Type': 'application/json'} : {},
    body: payload === undefined ? undefined : file ? payload : JSON.stringify(payload),
  })
  if (!res.ok) {
    const err = await res.json().catch(() => ({}))
    throw Error(typeof err.detail === 'string' ? err.detail : 'Request failed. Is the API running on port 8000?')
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
