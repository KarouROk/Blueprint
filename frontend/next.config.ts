import type { NextConfig } from 'next';

const config: NextConfig = {
  // Build a static site (frontend/out) that `blueprint serve` hosts next to its API.
  output: 'export',
  // Every page is a folder with an index.html, which `blueprint serve` (and any static host) serves as is.
  trailingSlash: true,
};

// A static export has no server of its own, so `next dev` forwards API calls to `blueprint serve`.
if (process.env.NODE_ENV === 'development') {
  config.rewrites = async () => [{ source: '/api/:path*', destination: 'http://127.0.0.1:8000/api/:path*' }];
}

export default config;
