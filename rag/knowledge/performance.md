# Performance

## Largest Contentful Paint (LCP)
LCP should be under 2.5 seconds. Optimise the hero image: compress it, serve WebP or AVIF, set width and height, and preload it. Remove render-blocking CSS and JavaScript, use a CDN and enable compression (gzip or brotli).

## Cumulative Layout Shift (CLS)
CLS should be under 0.1. Always set width and height attributes (or aspect-ratio) on images and embeds, reserve space for ads and banners, and avoid inserting content above existing content. Use font-display: swap with matching fallback fonts.

## Total Blocking Time (TBT)
TBT should be under 200 ms. Split large JavaScript bundles, defer non-critical scripts with defer or async, remove unused libraries and avoid long synchronous tasks on page load.

## Images and caching
Lazy-load below-the-fold images with loading="lazy". Serve correctly sized images with srcset. Set long Cache-Control headers for static assets with hashed filenames.
