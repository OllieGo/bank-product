import client from './client'

export const fetchProducts = (params) => client.get('/products', { params })

export const fetchProductDetail = (code) => client.get(`/products/${encodeURIComponent(code)}`)