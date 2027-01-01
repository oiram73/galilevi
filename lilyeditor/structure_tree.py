"""Structure tree dock for GalileVi.

Parses the current GNU LilyPond editor text and shows a hierarchical tree of:
  - top-level variable assignments (name = ...)
  - \\score, \\book, \\bookpart blocks
  - \\new Context directives at any depth within those blocks

Clicking an item jumps to the corresponding line in the editor.
"""

import re
from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtWidgets import (
    QDockWidget, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget,
)


_CMD_NEW_RE = re.compile(r'\\new\s+([A-Za-z][\w-]*)')
_CMD_TOP_RE = re.compile(r'\\(score|book|bookpart)\b')
_CMD_PROP_RE = re.compile(r'\\(override|overrideProperty|revert|set|unset)\b')


def _find_matching(text, start, end):
    n = end
    if start >= n:
        return -1
    if text[start] == '{':
        opener, closer, step = '{', '}', 1
    elif text.startswith('<<', start):
        opener, closer, step = '<<', '>>', 2
    else:
        return -1
    depth = 0
    i = start
    while i < n:
        c = text[i]
        if c == '%':
            while i < n and text[i] != '\n':
                i += 1
        elif c == '"':
            i += 1
            while i < n and text[i] != '"':
                if text[i] == '\\' and i + 1 < n:
                    i += 1
                i += 1
            i += 1
        elif text.startswith(opener, i):
            depth += 1
            i += step
        elif text.startswith(closer, i):
            depth -= 1
            if depth == 0:
                return i
            i += step
        else:
            i += 1
    return -1


def _skip_property(text, i, end):
    n = end
    while i < n and text[i].isspace():
        i += 1
    while i < n and (text[i].isalnum() or text[i] in '._-#'):
        i += 1
    while i < n and text[i].isspace():
        i += 1
    if i < n and text[i] == '=':
        i += 1
        while i < n and text[i].isspace():
            i += 1
        if i < n:
            vc = text[i]
            if vc == '{':
                m = _find_matching(text, i, n)
                return m + 1 if m >= 0 else i + 1
            if vc == '#':
                if i + 1 < n and text[i+1] == '{':
                    depth = 1
                    j = i + 2
                    while j < n:
                        if text.startswith('#{', j):
                            depth += 1
                            j += 2
                        elif text.startswith('}#', j):
                            depth -= 1
                            if depth == 0:
                                return j + 2
                            j += 2
                        else:
                            j += 1
                    return j
                if i + 1 < n and text[i+1] == '(':
                    depth = 1
                    j = i + 2
                    while j < n and depth > 0:
                        if text[j] == '(':
                            depth += 1
                        elif text[j] == ')':
                            depth -= 1
                        j += 1
                    return j
                j = i + 1
                while j < n and not text[j].isspace():
                    j += 1
                return j
            if vc == '"':
                j = i + 1
                while j < n and text[j] != '"':
                    if text[j] == '\\' and j + 1 < n:
                        j += 1
                    j += 1
                return j + 1
            j = i
            while j < n and not text[j].isspace():
                j += 1
            return j
    return i


def _line_of(text, pos):
    return text.count('\n', 0, pos) + 1


def _skip_prefixes(text, i, end):
    n = end
    while i < n:
        while i < n and text[i].isspace():
            i += 1
        if i >= n:
            return i
        if text.startswith('\\with', i) and (
            i + 5 >= n or not (text[i+5].isalnum() or text[i+5] == '-')
        ):
            i += 5
            while i < n and text[i].isspace():
                i += 1
            if i < n and text[i] == '{':
                m = _find_matching(text, i, n)
                if m < 0:
                    return i
                i = m + 1
            continue
        if text.startswith('\\relative', i) and (
            i + 9 >= n or not (text[i+9].isalnum() or text[i+9] == '-')
        ):
            i += 9
            while i < n and text[i].isspace():
                i += 1
            while i < n and (text[i].isalpha() or text[i] in "',"):
                i += 1
            continue
        if text.startswith('\\fixed', i) and (
            i + 6 >= n or not (text[i+6].isalnum() or text[i+6] == '-')
        ):
            i += 6
            while i < n and text[i].isspace():
                i += 1
            while i < n and (text[i].isalpha() or text[i] in "',"):
                i += 1
            continue
        return i
    return i


def _parse_scope(text, start, end):
    nodes = []
    i = start
    n = end
    while i < n:
        c = text[i]
        if c == '%':
            while i < n and text[i] != '\n':
                i += 1
        elif c == '"':
            i += 1
            while i < n and text[i] != '"':
                if text[i] == '\\' and i + 1 < n:
                    i += 1
                i += 1
            i += 1
        elif c == '\\':
            m_prop = _CMD_PROP_RE.match(text, i)
            if m_prop and m_prop.end() <= n:
                i = _skip_property(text, m_prop.end(), n)
                continue
            m = _CMD_NEW_RE.match(text, i)
            if m and m.end() <= n:
                context = m.group(1)
                after = _skip_prefixes(text, m.end(), n)
                node = {
                    'name': '\\new ' + context,
                    'kind': 'new',
                    'context': context,
                    'children': [],
                    'line': _line_of(text, i),
                }
                if after < n and (
                    text[after] == '{' or text.startswith('<<', after)
                ):
                    block_end = _find_matching(text, after, n)
                    if block_end >= 0:
                        step = 1 if text[after] == '{' else 2
                        node['children'] = _parse_scope(
                            text, after + step, block_end
                        )
                        i = block_end + step
                        nodes.append(node)
                        continue
                nodes.append(node)
                i = m.end()
                continue
            m = _CMD_TOP_RE.match(text, i)
            if m and m.end() <= n:
                cmd = m.group(1)
                node = {
                    'name': '\\' + cmd,
                    'kind': cmd,
                    'children': [],
                    'line': _line_of(text, i),
                }
                after = m.end()
                while after < n and text[after].isspace():
                    after += 1
                if after < n and text[after] == '{':
                    block_end = _find_matching(text, after, n)
                    if block_end >= 0:
                        node['children'] = _parse_scope(
                            text, after + 1, block_end
                        )
                        i = block_end + 1
                        nodes.append(node)
                        continue
                nodes.append(node)
                i = m.end()
                continue
            j = i + 1
            while j < n and (text[j].isalnum() or text[j] == '-'):
                j += 1
            i = j
        elif c.isalpha() or c == '_':
            j = i
            while j < n and (text[j].isalnum() or text[j] in '_-'):
                j += 1
            k = j
            while k < n and text[k].isspace():
                k += 1
            if k < n and text[k] == '=':
                name = text[i:j]
                node = {
                    'name': name + ' =',
                    'kind': 'variable',
                    'children': [],
                    'line': _line_of(text, i),
                }
                value_start = k + 1
                while value_start < n and text[value_start].isspace():
                    value_start += 1
                if value_start < n:
                    vc = text[value_start]
                    if vc == '{' or text.startswith('<<', value_start):
                        block_end = _find_matching(text, value_start, n)
                        if block_end >= 0:
                            step = 1 if vc == '{' else 2
                            node['children'] = _parse_scope(
                                text, value_start + step, block_end
                            )
                            i = block_end + step
                            nodes.append(node)
                            continue
                    else:
                        m2 = _CMD_NEW_RE.match(text, value_start)
                        m3 = _CMD_TOP_RE.match(text, value_start)
                        if m2:
                            after = _skip_prefixes(text, m2.end(), n)
                            if after < n and (
                                text[after] == '{'
                                or text.startswith('<<', after)
                            ):
                                block_end = _find_matching(text, after, n)
                                if block_end >= 0:
                                    step = 1 if text[after] == '{' else 2
                                    value_end = block_end + step
                                    node['children'] = _parse_scope(
                                        text, value_start, value_end
                                    )
                                    i = value_end
                                    nodes.append(node)
                                    continue
                            nodes.append(node)
                            i = m2.end()
                            continue
                        if m3:
                            after = m3.end()
                            while after < n and text[after].isspace():
                                after += 1
                            if after < n and text[after] == '{':
                                block_end = _find_matching(text, after, n)
                                if block_end >= 0:
                                    value_end = block_end + 1
                                    node['children'] = _parse_scope(
                                        text, value_start, value_end
                                    )
                                    i = value_end
                                    nodes.append(node)
                                    continue
                            nodes.append(node)
                            i = m3.end()
                            continue
                nodes.append(node)
                i = k + 1
                continue
            i = j
        elif c == '{':
            block_end = _find_matching(text, i, n)
            i = block_end + 1 if block_end >= 0 else i + 1
        elif text.startswith('<<', i):
            block_end = _find_matching(text, i, n)
            i = block_end + 2 if block_end >= 0 else i + 2
        else:
            i += 1
    return nodes


def parse_structure(text):
    return _parse_scope(text, 0, len(text))


class StructureTreeDock(QDockWidget):
    def __init__(self, parent_window):
        super().__init__("Struttura", parent_window)
        self.setObjectName("StructureDockWidget")
        self._parent_window = parent_window
        self._last_text = None
        self._last_tab_id = None

        container = QWidget()
        vl = QVBoxLayout(container)
        vl.setContentsMargins(0, 0, 0, 0)
        vl.setSpacing(0)

        self.tree = QTreeWidget()
        self.tree.setHeaderHidden(True)
        self.tree.setIndentation(14)
        self.tree.setExpandsOnDoubleClick(False)
        self.tree.setUniformRowHeights(True)
        self.tree.itemClicked.connect(self._on_item_clicked)
        fnt = self.tree.font()
        pt = fnt.pointSize()
        if pt > 0:
            fnt.setPointSize(max(8, pt - 1))
            self.tree.setFont(fnt)
        vl.addWidget(self.tree)

        self.setWidget(container)

        self._poll = QTimer(self)
        self._poll.setInterval(800)
        self._poll.timeout.connect(self._refresh)
        self._poll.start()

    def _refresh(self):
        try:
            ed = self._parent_window.get_current_editor()
        except Exception:
            ed = None
        if ed is None:
            if self.tree.topLevelItemCount():
                self.tree.clear()
            self._last_text = None
            self._last_tab_id = None
            return
        tab_id = id(ed)
        try:
            text = ed.toPlainText()
        except Exception:
            text = ""
        if text == self._last_text and tab_id == self._last_tab_id:
            return
        self._last_text = text
        self._last_tab_id = tab_id

        try:
            nodes = parse_structure(text)
        except Exception:
            nodes = []

        self.tree.clear()
        for node in nodes:
            item = QTreeWidgetItem([node['name']])
            item.setData(0, Qt.ItemDataRole.UserRole, node.get('line', 1))
            self._add_children(item, node.get('children', []))
            self.tree.addTopLevelItem(item)

    def _add_children(self, parent_item, children):
        for child in children:
            item = QTreeWidgetItem([child['name']])
            item.setData(0, Qt.ItemDataRole.UserRole, child.get('line', 1))
            self._add_children(item, child.get('children', []))
            parent_item.addChild(item)

    def _on_item_clicked(self, item, column):
        line = item.data(0, Qt.ItemDataRole.UserRole)
        if line is None:
            return
        try:
            ed = self._parent_window.get_current_editor()
        except Exception:
            ed = None
        if ed is None:
            return
        try:
            block = ed.document().findBlockByNumber(int(line) - 1)
            if block.isValid():
                cursor = ed.textCursor()
                cursor.setPosition(block.position())
                ed.setTextCursor(cursor)
                ed.centerCursor()
                ed.setFocus()
        except Exception:
            pass
