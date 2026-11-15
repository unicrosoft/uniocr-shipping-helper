"""Opt-in calendar layout measurements; no UI changes or storage writes."""
import time

from PySide6.QtCore import QPoint, QRect, Qt
from PySide6.QtWidgets import QApplication


STATUSES = ('pass', 'fail', 'space_constraint', 'not_applicable', 'not_run')
RATIO_NAME = 'actual month list detail 60 40'


def finding(name, status, reason, **values):
    if status not in STATUSES:
        raise ValueError('Unknown verification status')
    return dict(name=name, status=status, reason=reason, **values)


def ratio_finding(metrics):
    """Keep the original strict bounds; never accept an infeasible layout."""
    if metrics['page_size'][0] < 1100:
        return finding(RATIO_NAME, 'not_applicable',
                       'Compact layout has side-by-side panes; vertical 60:40 does not apply.')
    sizes = metrics['split_sizes']
    extent = sum(sizes)
    if len(sizes) != 2 or min(sizes) <= 0 or extent <= 0:
        return finding(RATIO_NAME, 'fail', 'A required pane is missing or collapsed.')
    low, high = metrics['first_size_range']
    if not (0 <= low <= sizes[0] <= high <= extent):
        return finding(RATIO_NAME, 'fail', 'Measured legal handle range is inconsistent.')
    # Integer sizes strictly inside 0.57 < first/total < 0.63.
    allowed_low = max(low, 57 * extent // 100 + 1)
    allowed_high = min(high, (63 * extent - 1) // 100)
    details = dict(ratio=sizes[0] / extent, legal_first_range=[low, high],
                   strict_ratio_first_range=[allowed_low, allowed_high])
    if allowed_low > allowed_high:
        return finding(RATIO_NAME, 'space_constraint',
                       'Minimum/maximum pane sizes leave no legal size within the original bounds.', **details)
    passed = 57 * extent < 100 * sizes[0] < 63 * extent
    return finding(RATIO_NAME, 'pass' if passed else 'fail',
                   'Original strict 57%-63% bounds; no DPI-dependent tolerance.', **details)


def assess(metrics):
    compact = metrics['page_size'][0] < 1100
    axes = (metrics['outer_orientation'], metrics['inner_orientation'])
    expected = ('Vertical', 'Horizontal') if compact else ('Horizontal', 'Vertical')
    checks = [finding('month responsive directions', 'pass' if axes == expected else 'fail',
                      'Directions must follow actual CalendarPage logical width.', expected=list(expected), actual=list(axes))]
    if axes != expected:
        checks.append(finding(RATIO_NAME, 'not_run', 'Unexpected directions; ratio is not meaningful.'))
    else:
        checks.append(ratio_finding(metrics))
    checks.append(finding('month pane geometry', 'pass' if metrics['panes_usable'] else 'fail',
                          'Both panes must be visible, positive, contained and non-overlapping.'))
    list_status = ('pass' if metrics['list_readable'] else
                   'space_constraint' if metrics.get('list_has_insufficient_space') else 'fail')
    checks.append(finding('month complete list row or empty message', list_status,
                          'A complete selectable row, or the existing empty-date message, must be visible.'))
    checks.append(finding('month readable document line',
                          'pass' if metrics['document_readable'] else 'fail',
                          'Document viewport must fit a rendered line and document margins.'))
    checks.append(finding('month fixed edit delete actions',
                          'pass' if metrics['actions_reachable'] else 'fail',
                          'Actions must remain visible inside the page, outside its scrolling document.'))
    return dict(metrics=metrics, findings=checks)


def counts(samples):
    if any(f['status'] not in STATUSES for s in samples for f in s['findings']):
        raise ValueError('Unknown verification status must not become an implicit pass')
    return {status: sum(f['status'] == status for s in samples for f in s['findings'])
            for status in STATUSES}


def summary(samples):
    values = counts(samples)
    return dict(status_counts=values, failures=values['fail'],
                all_applicable_passed=values['pass'] > 0 and not any(values[s] for s in ('fail', 'space_constraint', 'not_run')),
                scope='Calendar page geometry only; not a new physical display or whole-EXE certification.')


def measure(page):
    split = page.month_side
    vertical = split.orientation() == Qt.Orientation.Vertical
    sizes = split.sizes()
    handle = split.handle(1)
    position = handle.y() if vertical else handle.x()
    low, high = split.getRange(1)
    extent = sum(sizes)
    legal = [max(0, sizes[0] + low - position), min(extent, sizes[0] + high - position)]

    def box(widget):
        return QRect(widget.mapTo(page, QPoint()), widget.size())

    panes = [split.widget(i) for i in range(2)]
    boxes = [box(w) for w in panes]
    panes_usable = all(w.isVisibleTo(page) and r.width() > 0 and r.height() > 0
                       and page.rect().contains(r) for w, r in zip(panes, boxes)) and not boxes[0].intersects(boxes[1])
    listing = page.month_list
    viewport = listing.viewport().rect()
    complete_rows = sum(viewport.contains(listing.visualItemRect(listing.item(i)))
                        for i in range(listing.count()))
    row_requirement = (min(listing.visualItemRect(listing.item(i)).height() for i in range(listing.count()))
                       + 2 * listing.spacing()) if listing.count() else 0
    list_readable = complete_rows > 0 if listing.count() else page.empty.isVisibleTo(page) and bool(page.empty.text())
    document = page.month_detail.document
    text = document.document()
    line_height = float(document.fontMetrics().height())
    block_layout = text.firstBlock().layout()
    if block_layout is not None and block_layout.lineCount():
        line_height = max(line_height, block_layout.lineAt(0).height())
    needed = line_height + 2 * text.documentMargin()
    doc_box = box(document)
    actions = [page.month_detail.edit, page.month_detail.delete]
    actions_reachable = all(w.isVisibleTo(page) and w.width() > 0 and w.height() > 0
                            and page.rect().contains(box(w)) and not doc_box.intersects(box(w)) for w in actions)
    min_hints = [[w.minimumSizeHint().width(), w.minimumSizeHint().height()] for w in panes]
    return dict(layout='wide' if page.width() >= 1100 else 'compact',
                dpr=page.devicePixelRatioF(), page_size=[page.width(), page.height()],
                outer_orientation=page.month_page.orientation().name, inner_orientation=split.orientation().name,
                split_sizes=sizes, handle_width=split.handleWidth(), handle_position=position,
                legal_handle_range=[low, high], first_size_range=legal,
                pane_minimum_hints=min_hints,
                pane_minimums=[[w.minimumWidth(), w.minimumHeight()] for w in panes],
                pane_maximums=[[w.maximumWidth(), w.maximumHeight()] for w in panes],
                pane_boxes=[[r.x(), r.y(), r.width(), r.height()] for r in boxes],
                panes_usable=panes_usable, list_count=listing.count(), complete_visible_rows=complete_rows,
                list_readable=bool(list_readable),
                list_row_requirement=row_requirement,
                list_has_insufficient_space=bool(listing.count() and viewport.height() < row_requirement),
                list_viewport=[listing.viewport().width(), listing.viewport().height()],
                document_viewport=[document.viewport().width(), document.viewport().height()],
                document_line_requirement=needed, document_readable=document.viewport().height() >= needed,
                actions_reachable=actions_reachable,
                document_scroll_max=document.verticalScrollBar().maximum(),
                list_scroll_max=listing.verticalScrollBar().maximum())


def stable_assessment(page, *, timeout=5):
    """Wait for repeated geometry, including queued relayout, under a deadline."""
    app = QApplication.instance()
    previous = None
    same = 0
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        app.processEvents()
        value = measure(page)
        same = same + 1 if value == previous else 0
        if same >= 3:
            return assess(value)
        previous = value
        time.sleep(.01)
    return dict(metrics=previous, findings=[finding('month stable measurement', 'not_run',
                'Layout did not settle before the measurement deadline; no pass recorded.')])
