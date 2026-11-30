---
name: lumaui-inset-well-css
description: Build LumaUI list wells with Inset and scoped content CSS. Use when rows look square, show dividers, or a rounded well shows a square-cornered patch.
status: kept
---

# Construct the well first, then scope the CSS

**Trigger:** A content list looks wrong: square corners, hairline dividers, a selected row that does not match other selections, or a lighter rectangle over a rounded inset.

## Structure

LumaUI does not round each row or separate rows with lines. Put rows inside `Inset(padding="list")`; the recessed well supplies the corners and grouping. Use `ListEmptyState` for the empty case.

Do not add `border`, `border-radius` or `box-shadow` to rows to imitate a chip. Those belong to the kit and follow its light, dark and high-contrast tokens.

## CSS artifact: the child paints over the well

GTK gives `Gtk.ListBox` its own background. That rectangle covers the recessed well and shows square corners. Make the child list transparent with a selector scoped to your own class, and use kit tokens for any radius:

```css
.spitch-list-well > list { background: transparent; }
.spitch-list-well > list > row { border-bottom: 0; }
```

## Verify

Check a selected and an unselected row in light and dark. The well keeps its rounded corners, the selected row uses the kit's chip, and no hairlines appear.
