import client from './client'

export const fetchFilters = () => client.get('/meta/filters')