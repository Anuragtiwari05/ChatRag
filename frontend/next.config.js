// next.config.js
// Next.js settings for this project.

/** @type {import('next').NextConfig} */
const nextConfig = {
  // 'export' makes `npm run build` write plain HTML, CSS and JS files into
  // frontend/out. FastAPI serves that folder, so no Node server is needed.
  output: 'export',
  // Each page is written as <route>/index.html, which is what FastAPI's static
  // file server looks for when someone opens /pdf, /youtube or /article.
  trailingSlash: true,
  images: { unoptimized: true },

  // Local development only: while `npm run dev` runs on port 3000, forward
  // /api calls to the FastAPI backend on port 8000. Ignored by the static export.
  ...(process.env.NODE_ENV === 'development'
    ? {
        async rewrites() {
          return [{ source: '/api/:path*', destination: 'http://127.0.0.1:8000/api/:path*' }];
        },
      }
    : {}),
};

module.exports = nextConfig;
