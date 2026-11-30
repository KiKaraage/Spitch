---
name: lumaui-multi-pane-width-budget
description: Budget the width actually available to LumaUI panes before reflowing or yielding chrome. Use when the play panes or Home's scroller clip or stretch at tablet and desktop widths.
status: kept
---

# Budget the chrome, then reflow or yield

**Trigger:** Two panes or a wide table clip horizontally, or a max-width clamp does nothing.

## Lesson

Compute the width available to the content, not just the window tier:

```python
available = window_width
if sidebar_is_shown:
    available -= sidebar_width
# a details pane, if one is ever added, also takes its width
narrow = available < content_threshold
```

Then do two things:

1. **Reflow** when narrow: reduce page margins, let long values wrap or ellipsize, and stack panes.
2. **Yield** chrome when even that is not enough: hide secondary chrome at narrow widths and restore it when space returns. Guard an automatic hide so a manual toggle is not immediately undone.

Spitch currently has no sidebar or details pane. Its two play panes are equal halves above 600sp and stacked below; Home's scroller needs a max width at tablet sizes (t-vw80e).

## Why

A tier only says phone, compact or regular. It does not know how much space the content actually has. Clipping is usually a child with an oversized minimum width; see `lumaui-label-width`.

## Verify

Probe at 360, 500, 1024 and 1280 px with the widest bundled sentence in the advanced level. Text must wrap, not crop.
