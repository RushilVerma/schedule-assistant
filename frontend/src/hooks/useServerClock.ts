import { useQuery } from '@tanstack/react-query'
import { useEffect, useState } from 'react'
import { api } from '../services/api'

/**
 * The current time according to the server. The browser clock only measures
 * how long ago the server last answered.
 */
export function useServerClock(): { now: Date; timezone: string } | null {
  const { data, dataUpdatedAt } = useQuery({
    queryKey: ['time'],
    queryFn: api.time,
    refetchInterval: 60_000,
  })
  const [tick, setTick] = useState(() => Date.now())

  useEffect(() => {
    const timer = setInterval(() => setTick(Date.now()), 1000)
    return () => clearInterval(timer)
  }, [])

  if (!data) return null
  const offset = Date.parse(data.utc) - dataUpdatedAt
  return { now: new Date(Math.max(tick, dataUpdatedAt) + offset), timezone: data.timezone }
}
