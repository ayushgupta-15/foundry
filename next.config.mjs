// Where the API lives. Locally it is the FastAPI server on port 8000; when hosted, set API_URL.
const api = (process.env.API_URL || 'http://127.0.0.1:8000').replace(/\/$/, '')

export default {
  experimental: {proxyTimeout: 120_000},
  async rewrites() {
    return [{source: '/api/:path*', destination: `${api}/:path*`}]
  }
}
