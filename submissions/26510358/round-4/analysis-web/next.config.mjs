// Static export into ../app/analysis (the kit serves app/ as files; the owner desk serves /analysis itself).
// `npm run dev` proxies the desk and the kit SDK from the local preview stub instead.
const dev = process.env.NODE_ENV === 'development';
const STUB = process.env.STUB || 'http://127.0.0.1:18871';
export default dev
  ? {async rewrites() { return ['/owner/:p*', '/api/:p*', '/miniapp.js'].map(s => ({source: s, destination: STUB + s})) }}
  : {output: 'export', basePath: '/analysis', images: {unoptimized: true}};
