# -*- coding: utf-8 -*-

################################################################################
## Form generated from reading UI file 'WindowSettingsList.ui'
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
from PySide6.QtWidgets import (QApplication, QFrame, QLabel, QScrollArea,
    QSizePolicy, QVBoxLayout, QWidget)

class Ui_WindowSettingsList(object):
    def setupUi(self, WindowSettingsList):
        if not WindowSettingsList.objectName():
            WindowSettingsList.setObjectName(u"WindowSettingsList")
        WindowSettingsList.resize(400, 318)
        self.verticalLayout_2 = QVBoxLayout(WindowSettingsList)
        self.verticalLayout_2.setObjectName(u"verticalLayout_2")
        self.label = QLabel(WindowSettingsList)
        self.label.setObjectName(u"label")
        sizePolicy = QSizePolicy(QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Minimum)
        sizePolicy.setHorizontalStretch(0)
        sizePolicy.setVerticalStretch(0)
        sizePolicy.setHeightForWidth(self.label.sizePolicy().hasHeightForWidth())
        self.label.setSizePolicy(sizePolicy)
        self.label.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.verticalLayout_2.addWidget(self.label)

        self.Scroll = QScrollArea(WindowSettingsList)
        self.Scroll.setObjectName(u"Scroll")
        self.Scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.Scroll.setWidgetResizable(True)
        self.widget = QWidget()
        self.widget.setObjectName(u"widget")
        self.widget.setGeometry(QRect(0, 0, 380, 280))
        self.verticalLayout = QVBoxLayout(self.widget)
        self.verticalLayout.setObjectName(u"verticalLayout")
        self.Scroll.setWidget(self.widget)

        self.verticalLayout_2.addWidget(self.Scroll)


        self.retranslateUi(WindowSettingsList)

        QMetaObject.connectSlotsByName(WindowSettingsList)
    # setupUi

    def retranslateUi(self, WindowSettingsList):
        WindowSettingsList.setWindowTitle(QCoreApplication.translate("WindowSettingsList", u"Form", None))
        self.label.setText(QCoreApplication.translate("WindowSettingsList", u"Recording Windows", None))
    # retranslateUi

