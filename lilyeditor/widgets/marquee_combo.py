"""QComboBox con testo scorrevole (ping-pong) quando non entra."""
from PyQt6.QtCore import QTimer, QEvent
from PyQt6.QtGui import QPalette
from PyQt6.QtWidgets import (
    QComboBox, QStyle, QStyleOptionComboBox, QStylePainter,
)


class MarqueeComboBox(QComboBox):
    SPEED = 1
    INTERVAL_MS = 40

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._offset = 0
        self._direction = 1
        self._max_off = 0
        self._need_scroll = False
        self._timer = QTimer(self)
        self._timer.setInterval(self.INTERVAL_MS)
        self._timer.timeout.connect(self._tick)

    def _avail_width(self):
        opt = QStyleOptionComboBox()
        self.initStyleOption(opt)
        arrow_w = self.style().subControlRect(
            QStyle.ComplexControl.CC_ComboBox, opt,
            QStyle.SubControl.SC_ComboBoxArrow, self).width()
        return max(0, self.width() - arrow_w - 8)

    def _update_scrolling(self):
        fm = self.fontMetrics()
        tw = fm.horizontalAdvance(self.currentText())
        avail = self._avail_width()
        if self.isEnabled() and tw > avail and avail > 0:
            self._max_off = tw - avail + 8
            self._need_scroll = True
            if not self._timer.isActive():
                self._timer.start()
        else:
            self._need_scroll = False
            self._max_off = 0
            self._offset = 0
            self._direction = 1
            self._timer.stop()
        self.update()

    def _tick(self):
        if not self._need_scroll or self._max_off <= 0:
            return
        self._offset += self._direction * self.SPEED
        if self._offset >= self._max_off:
            self._offset = self._max_off
            self._direction = -1
        elif self._offset <= 0:
            self._offset = 0
            self._direction = 1
        self.update()

    def addItem(self, *args, **kwargs):
        super().addItem(*args, **kwargs)
        self._update_scrolling()

    def insertItem(self, *args, **kwargs):
        super().insertItem(*args, **kwargs)
        self._update_scrolling()

    def clear(self):
        super().clear()
        self._update_scrolling()

    def setCurrentIndex(self, index):
        super().setCurrentIndex(index)
        self._update_scrolling()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._update_scrolling()

    def showEvent(self, event):
        super().showEvent(event)
        self._update_scrolling()

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == QEvent.Type.EnabledChange:
            self._update_scrolling()

    def paintEvent(self, event):
        painter = QStylePainter(self)
        painter.setPen(self.palette().color(QPalette.ColorRole.Text))
        opt = QStyleOptionComboBox()
        self.initStyleOption(opt)
        painter.drawComplexControl(QStyle.ComplexControl.CC_ComboBox, opt)
        if self._need_scroll:
            rect = self.style().subControlRect(
                QStyle.ComplexControl.CC_ComboBox, opt,
                QStyle.SubControl.SC_ComboBoxEditField, self)
            fm = self.fontMetrics()
            text = self.currentText()
            painter.setClipRect(rect)
            x = rect.left() - self._offset
            y = rect.top() + (rect.height() - fm.height()) // 2 + fm.ascent()
            painter.drawText(x, y, text)
            painter.setClipping(False)
        else:
            painter.drawControl(QStyle.ControlElement.CE_ComboBoxLabel, opt)
