# Security

## Security headers
Add Content-Security-Policy to restrict script sources, X-Content-Type-Options: nosniff, Referrer-Policy: strict-origin-when-cross-origin, Permissions-Policy to disable unused browser features, and X-Frame-Options: DENY or CSP frame-ancestors to prevent clickjacking. Add Strict-Transport-Security on HTTPS sites.

## HTTPS and mixed content
Serve the site over HTTPS and redirect HTTP to HTTPS. Mixed content means an HTTPS page loads http:// resources, which browsers may block. Change every resource URL to https://.

## Exposed credentials
Never place API keys, tokens or passwords in front-end code, HTML or public files. Anything shipped to the browser is public. Rotate any exposed key immediately, move secrets to server-side environment variables, and proxy third-party API calls through your backend.

## Links and resources
Broken internal links hurt users and trust. Fix the href, create the missing page or add a redirect. For broken images verify the path and file name case, and that the file is deployed. Add rel="noopener noreferrer" to links using target="_blank".

## JavaScript errors
Console errors and uncaught exceptions usually mean a missing file, a typo or an undefined variable. Reproduce with DevTools, fix the failing code and guard optional features with checks.
