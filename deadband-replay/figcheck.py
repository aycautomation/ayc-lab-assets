"""Layout lint for matplotlib figures: fail when text collides or spills off the canvas.

Every figure script saves through `checked_save(fig, path)` (and animations call
`check(fig, name)` on their last frame). It draws the figure, collects the bounding box
of every visible text (titles, axis labels, tick labels, annotations, legend text),
and raises FigureLayoutError if any two overlap or if one runs past the figure edge
(the edge of the canvas as drawn, before any tight cropping, so animations are covered). CI runs the figure scripts, so a collision fails
the PR instead of reaching a reader.
"""
from itertools import combinations

PAD_PX = 2  # treat texts closer than this as touching


class FigureLayoutError(AssertionError):
    pass


def _drawn_tick_labels(fig):
    """Tick labels matplotlib actually draws (it keeps off-range ticks around but hidden)."""
    drawn, all_ticks = set(), set()
    for ax in fig.axes:
        for axis in (ax.xaxis, ax.yaxis):
            lo, hi = sorted(axis.get_view_interval())
            for tick in axis.get_major_ticks() + axis.get_minor_ticks():
                for lab in (tick.label1, tick.label2):
                    all_ticks.add(id(lab))
                    if lab.get_visible() and lo - 1e-9 <= tick.get_loc() <= hi + 1e-9:
                        drawn.add(id(lab))
    return drawn, all_ticks


def _texts(fig):
    drawn, ticks = _drawn_tick_labels(fig)
    out, seen = [], set()
    from matplotlib.text import Text
    for t in fig.findobj(lambda a: isinstance(a, Text)):
        if not t.get_visible() or not str(t.get_text()).strip():
            continue
        if t.axes is not None and not t.axes.get_visible():
            continue
        if id(t) in ticks and id(t) not in drawn:
            continue
        if id(t) in seen:
            continue
        seen.add(id(t))
        out.append(t)
    return out


def problems(fig):
    """Return a list of human-readable layout problems. Empty list = clean."""
    fig.canvas.draw()
    r = fig.canvas.get_renderer()
    boxes = []
    for t in _texts(fig):
        bb = t.get_window_extent(r)
        if bb.width <= 0 or bb.height <= 0:
            continue
        boxes.append((t, bb.expanded(1, 1).padded(PAD_PX / 2)))
    found = []
    W, H = fig.bbox.width, fig.bbox.height
    for t, bx in boxes:
        if bx.x0 < 0 or bx.y0 < 0 or bx.x1 > W or bx.y1 > H:
            found.append(f"cut off at the figure edge: {t.get_text()!r}")
    # Text placed in a box (FancyBboxPatch) must fit inside it.
    from matplotlib.patches import FancyBboxPatch
    for p in fig.findobj(lambda a: isinstance(a, FancyBboxPatch)):
        pb = p.get_window_extent(r)
        for t, bx in boxes:
            x, y = t.get_transform().transform(t.get_position())
            if pb.contains(x, y) and not (pb.x0 <= bx.x0 and bx.x1 <= pb.x1 and pb.y0 <= bx.y0 and bx.y1 <= pb.y1):
                found.append(f"spills out of its box: {t.get_text()!r}")
    # A legend inside the plot must not sit on bars.
    from matplotlib.patches import Rectangle
    for ax in fig.axes:
        leg = ax.get_legend()
        if not leg or not leg.get_visible():
            continue
        lb = leg.get_window_extent(r)
        for p in ax.patches:
            if isinstance(p, Rectangle) and p.get_visible() and p.get_width() and p.get_height():
                if lb.overlaps(p.get_window_extent(r)):
                    found.append("legend covers a bar")
                    break
    for (a, ba), (b, bb) in combinations(boxes, 2):
        if ba.overlaps(bb):
            found.append(f"overlap: {a.get_text()!r} and {b.get_text()!r}")
    return found


def check(fig, name):
    errs = problems(fig)
    if errs:
        raise FigureLayoutError(f"{name}:\n  " + "\n  ".join(errs))


def checked_save(fig, path, **kw):
    check(fig, path)
    fig.savefig(path, **kw)
