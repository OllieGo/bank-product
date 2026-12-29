import client from './client'

export const createCrawlTask = (payload) => client.post('/crawl/tasks', payload)

export const fetchCrawlTasks = (params) => client.get('/crawl/tasks', { params })

export const fetchCrawlTask = (id) => client.get(`/crawl/tasks/${id}`)