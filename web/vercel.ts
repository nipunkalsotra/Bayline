const rawOrigin = process.env.BAYLINE_RENDER_ORIGIN
if (!rawOrigin || !URL.canParse(rawOrigin)) {
  throw new Error('Set BAYLINE_RENDER_ORIGIN to the verified Render HTTPS origin in Vercel.')
}

const render = new URL(rawOrigin)
if (render.protocol !== 'https:' || render.username || render.password || render.port ||
    render.pathname !== '/' || render.search || render.hash) {
  throw new Error('BAYLINE_RENDER_ORIGIN must be an HTTPS origin without credentials, a port, or a path.')
}

const apiRoutes = [
  '/healthz',
  '/api/workspaces',
  '/api/threads',
  '/api/runs/:runId',
  '/api/tickets',
  '/api/tickets/:ticketId',
  '/api/tickets/:ticketId/handoffs',
]

export const config = {
  framework: 'vite',
  installCommand: 'npm ci',
  buildCommand: 'npm run build',
  outputDirectory: 'dist',
  rewrites: [
    ...apiRoutes.map(source => ({ source, destination: `${render.origin}${source}` })),
    { source: '/app', destination: '/index.html' },
  ],
  headers: apiRoutes.map(source => ({
    source,
    headers: [{ key: 'Cache-Control', value: 'no-store' }],
  })),
}
