# Accessibility

## Colour contrast
Normal text needs a contrast ratio of at least 4.5:1 against its background (3:1 for large text). Light grey text on white is a common failure. Use a contrast checker and darken the text colour.

## Form labels
Every input needs a programmatic label: <label for="id"> or aria-label. Placeholders alone are not labels. Group related controls with fieldset and legend.

## Images and alt text
Meaningful images need descriptive alt text. Decorative images should use alt="" so screen readers skip them. Never use the file name as alt text.

## Document language and structure
Set the lang attribute on the html element (lang="en"). Use landmarks (header, nav, main, footer), a logical heading order, and make sure a link or button always has discernible text.

## Keyboard and focus
All interactive elements must be reachable and operable with the keyboard, with a visible focus outline. Do not remove outline without providing a replacement.
