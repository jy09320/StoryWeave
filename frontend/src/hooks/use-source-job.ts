import { useEffect } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { readJob } from '@/services/canon'

export function useSourceJob(owner: string, projectId: string, id?: string | null) {
  const client = useQueryClient()
  const job = useQuery({
    queryKey: ['canon', owner, projectId, 'job', id], enabled: !!id,
    queryFn: ({ signal }) => readJob(id!, signal), retry: false, gcTime: 0,
    refetchInterval: query => ['running', 'queued'].includes(query.state.data?.status ?? '') ? 1500 : false,
  })
  const result = job.data?.result?.code
  useEffect(() => {
    if (result === 'review') void client.invalidateQueries({ queryKey: ['canon', owner, projectId, 'state'] })
  }, [result, owner, projectId, id, client])
  return job
}
