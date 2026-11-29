# -*- coding: utf-8 -*-

################################################################################
## Form generated from reading UI file 'AudioSettingsList.ui'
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

class Ui_AudioSettingsList(object):
    def setupUi(self, AudioSettingsList):
        if not AudioSettingsList.objectName():
            AudioSettingsList.setObjectName(u"AudioSettingsList")
        AudioSettingsList.resize(400, 318)
        self.verticalLayout_2 = QVBoxLayout(AudioSettingsList)
        self.verticalLayout_2.setObjectName(u"verticalLayout_2")
        self.label = QLabel(AudioSettingsList)
        self.label.setObjectName(u"label")
        sizePolicy = QSizePolicy(QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Minimum)
        sizePolicy.setHorizontalStretch(0)
        sizePolicy.setVerticalStretch(0)
        sizePolicy.setHeightForWidth(self.label.sizePolicy().hasHeightForWidth())
        self.label.setSizePolicy(sizePolicy)
        self.label.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.verticalLayout_2.addWidget(self.label)

        self.Scroll = QScrollArea(AudioSettingsList)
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


        self.retranslateUi(AudioSettingsList)

        QMetaObject.connectSlotsByName(AudioSettingsList)
    # setupUi

    def retranslateUi(self, AudioSettingsList):
        AudioSettingsList.setWindowTitle(QCoreApplication.translate("AudioSettingsList", u"Form", None))
        self.label.setText(QCoreApplication.translate("AudioSettingsList", u"Recording Audio Sources", None))
    # retranslateUi

