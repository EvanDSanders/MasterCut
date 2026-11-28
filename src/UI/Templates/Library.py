# -*- coding: utf-8 -*-

################################################################################
## Form generated from reading UI file 'Library.ui'
##
## Created by: Qt User Interface Compiler version 6.9.0
##
## WARNING! All changes made in this file will be lost when recompiling UI file!
################################################################################

from PySide6.QtCore import (QCoreApplication, QDate, QDateTime, QLocale,
    QMetaObject, QObject, QPoint, QRect,
    QSize, QTime, QUrl, Qt)
from PySide6.QtGui import (QBrush, QColor, QConicalGradient, QCursor,
    QFont, QFontDatabase, QGradient, QIcon,
    QImage, QKeySequence, QLinearGradient, QPainter,
    QPalette, QPixmap, QRadialGradient, QTransform)
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QGridLayout,
    QHBoxLayout, QLabel, QScrollArea, QSizePolicy,
    QVBoxLayout, QWidget)

class Ui_Library(object):
    def setupUi(self, Library):
        if not Library.objectName():
            Library.setObjectName(u"Library")
        Library.resize(516, 463)
        self.verticalLayout = QVBoxLayout(Library)
        self.verticalLayout.setObjectName(u"verticalLayout")
        self.widget = QWidget(Library)
        self.widget.setObjectName(u"widget")
        self.horizontalLayout = QHBoxLayout(self.widget)
        self.horizontalLayout.setObjectName(u"horizontalLayout")
        self.label = QLabel(self.widget)
        self.label.setObjectName(u"label")
        self.label.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.horizontalLayout.addWidget(self.label)

        self.App = QComboBox(self.widget)
        self.App.addItem("")
        self.App.setObjectName(u"App")

        self.horizontalLayout.addWidget(self.App)

        self.comboBox = QComboBox(self.widget)
        self.comboBox.addItem("")
        self.comboBox.addItem("")
        self.comboBox.addItem("")
        self.comboBox.addItem("")
        self.comboBox.setObjectName(u"comboBox")

        self.horizontalLayout.addWidget(self.comboBox)

        self.checkBox = QCheckBox(self.widget)
        self.checkBox.setObjectName(u"checkBox")
        self.checkBox.setChecked(True)

        self.horizontalLayout.addWidget(self.checkBox)


        self.verticalLayout.addWidget(self.widget)

        self.ScrollArea = QScrollArea(Library)
        self.ScrollArea.setObjectName(u"ScrollArea")
        self.ScrollArea.setWidgetResizable(True)
        self.scrollAreaWidgetContents = QWidget()
        self.scrollAreaWidgetContents.setObjectName(u"scrollAreaWidgetContents")
        self.scrollAreaWidgetContents.setGeometry(QRect(0, 0, 496, 390))
        self.gridLayout = QGridLayout(self.scrollAreaWidgetContents)
        self.gridLayout.setObjectName(u"gridLayout")
        self.ScrollArea.setWidget(self.scrollAreaWidgetContents)

        self.verticalLayout.addWidget(self.ScrollArea)


        self.retranslateUi(Library)

        QMetaObject.connectSlotsByName(Library)
    # setupUi

    def retranslateUi(self, Library):
        Library.setWindowTitle(QCoreApplication.translate("Library", u"Form", None))
        self.label.setText(QCoreApplication.translate("Library", u"Clip Library", None))
        self.App.setItemText(0, QCoreApplication.translate("Library", u"All Apps", None))

        self.comboBox.setItemText(0, QCoreApplication.translate("Library", u"Time", None))
        self.comboBox.setItemText(1, QCoreApplication.translate("Library", u"Name", None))
        self.comboBox.setItemText(2, QCoreApplication.translate("Library", u"Size", None))
        self.comboBox.setItemText(3, QCoreApplication.translate("Library", u"Length", None))

        self.checkBox.setText(QCoreApplication.translate("Library", u"Desending", None))
    # retranslateUi

