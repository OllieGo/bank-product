import client from './client'

export const fetchScheduledJobs = () => client.get('/scheduled-jobs')

export const createScheduledJob = (payload) => client.post('/scheduled-jobs', payload)

export const updateScheduledJob = (id, payload) => client.patch(`/scheduled-jobs/${id}`, payload)

export const deleteScheduledJob = (id) => client.delete(`/scheduled-jobs/${id}`)

export const runScheduledJob = (id) => client.post(`/scheduled-jobs/${id}/run`)

export const fetchScheduledJobRuns = (id, params) =>
  client.get(`/scheduled-jobs/${id}/runs`, { params })
