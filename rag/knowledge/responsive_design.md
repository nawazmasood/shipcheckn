# Responsive Design

## Horizontal overflow on mobile
Horizontal scrolling happens when an element is wider than the viewport. Replace fixed pixel widths with max-width: 100%, percentages, flexbox or CSS grid. Set img, video and table to max-width: 100%. Wrap wide tables or code blocks in a container with overflow-x: auto. Use DevTools device mode and look for elements whose right edge exceeds the viewport width.

## Viewport meta tag
Mobile browsers need <meta name="viewport" content="width=device-width, initial-scale=1"> in the head. Without it the page renders at about 980px wide and is scaled down, making text tiny and breaking media queries.

## Fluid layouts and media queries
Design mobile-first: write base styles for small screens, then add min-width media queries (for example 768px and 1024px). Prefer relative units (rem, %, vw) and flex-wrap or grid auto-fit so columns stack on narrow screens.

## Touch targets and readable text
Interactive elements should be at least 44x44 CSS pixels with spacing between them. Body text should be at least 16px so browsers do not zoom on focus.
