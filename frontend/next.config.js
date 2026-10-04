/** @type {import('next').NextConfig} */
const nextConfig = {
  output: 'export',
  images: { unoptimized: true },
  // Local dev only: forward /api to the FastAPI backend. Ignored by the static export.
  ...(process.env.NODE_ENV === 'development'
    ? {
        async rewrites() {
          return [{ source: '/api/:path*', destination: 'http://127.0.0.1:8000/api/:path*' }];
        },
      }
    : {}),
};

module.exports = nextConfig;
