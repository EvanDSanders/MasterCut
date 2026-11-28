# -*- coding: utf-8 -*-

################################################################################
## Form generated from reading UI file 'Editor.ui'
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
from PySide6.QtWidgets import (QApplication, QHBoxLayout, QLabel, QLayout,
    QLineEdit, QPushButton, QSizePolicy, QSpacerItem,
    QVBoxLayout, QWidget)

from src.UI.Editor.AudioTrack import AudioTrack
from src.UI.Editor.VideoPlayer import VideoPlayer
from src.UI.Editor.VideoTrack import VideoTrack

class Ui_Editor(object):
    def setupUi(self, Editor):
        if not Editor.objectName():
            Editor.setObjectName(u"Editor")
        Editor.resize(854, 504)
        self.verticalLayout = QVBoxLayout(Editor)
        self.verticalLayout.setObjectName(u"verticalLayout")
        self.widget = QWidget(Editor)
        self.widget.setObjectName(u"widget")
        self.horizontalLayout = QHBoxLayout(self.widget)
        self.horizontalLayout.setObjectName(u"horizontalLayout")
        self.widget_2 = QWidget(self.widget)
        self.widget_2.setObjectName(u"widget_2")
        self.widget_2.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
        self.verticalLayout_2 = QVBoxLayout(self.widget_2)
        self.verticalLayout_2.setObjectName(u"verticalLayout_2")
        self.verticalLayout_2.setSizeConstraint(QLayout.SizeConstraint.SetDefaultConstraint)
        self.BackMenu = QPushButton(self.widget_2)
        self.BackMenu.setObjectName(u"BackMenu")

        self.verticalLayout_2.addWidget(self.BackMenu)

        self.label = QLabel(self.widget_2)
        self.label.setObjectName(u"label")
        sizePolicy = QSizePolicy(QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Minimum)
        sizePolicy.setHorizontalStretch(0)
        sizePolicy.setVerticalStretch(0)
        sizePolicy.setHeightForWidth(self.label.sizePolicy().hasHeightForWidth())
        self.label.setSizePolicy(sizePolicy)
        self.label.setMaximumSize(QSize(16777215, 24))
        self.label.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.verticalLayout_2.addWidget(self.label)

        self.pushButton_2 = QPushButton(self.widget_2)
        self.pushButton_2.setObjectName(u"pushButton_2")

        self.verticalLayout_2.addWidget(self.pushButton_2)

        self.pushButton = QPushButton(self.widget_2)
        self.pushButton.setObjectName(u"pushButton")

        self.verticalLayout_2.addWidget(self.pushButton)

        self.pushButton_3 = QPushButton(self.widget_2)
        self.pushButton_3.setObjectName(u"pushButton_3")

        self.verticalLayout_2.addWidget(self.pushButton_3)

        self.pushButton_4 = QPushButton(self.widget_2)
        self.pushButton_4.setObjectName(u"pushButton_4")

        self.verticalLayout_2.addWidget(self.pushButton_4)

        self.lineEdit = QLineEdit(self.widget_2)
        self.lineEdit.setObjectName(u"lineEdit")
        self.lineEdit.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.verticalLayout_2.addWidget(self.lineEdit)

        self.verticalSpacer = QSpacerItem(20, 40, QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Expanding)

        self.verticalLayout_2.addItem(self.verticalSpacer)


        self.horizontalLayout.addWidget(self.widget_2)

        self.widget_3 = VideoPlayer(self.widget)
        self.widget_3.setObjectName(u"widget_3")
        sizePolicy1 = QSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        sizePolicy1.setHorizontalStretch(10)
        sizePolicy1.setVerticalStretch(0)
        sizePolicy1.setHeightForWidth(self.widget_3.sizePolicy().hasHeightForWidth())
        self.widget_3.setSizePolicy(sizePolicy1)
        self.widget_3.setStyleSheet(u"background-color: rgba(170, 170, 255, 100);\n"
"border-radius: 10px;\n"
"color: rgb(170, 170, 255);\n"
"border: 2px solid rgb(170, 170, 255);\n"
"")

        self.horizontalLayout.addWidget(self.widget_3)


        self.verticalLayout.addWidget(self.widget)

        self.widget_4 = QWidget(Editor)
        self.widget_4.setObjectName(u"widget_4")
        self.verticalLayout_3 = QVBoxLayout(self.widget_4)
        self.verticalLayout_3.setObjectName(u"verticalLayout_3")
        self.VideoTrack = VideoTrack(self.widget_4)
        self.VideoTrack.setObjectName(u"VideoTrack")
        self.VideoTrack.setStyleSheet(u"background-color: rgba(152, 255, 161, 100);\n"
"border-radius: 10px;\n"
"color: rgb(152, 255, 161);\n"
"border: 2px solid rgb(152, 255, 161);\n"
"\n"
"")

        self.verticalLayout_3.addWidget(self.VideoTrack)

        self.AudioTracks = AudioTrack(self.widget_4)
        self.AudioTracks.setObjectName(u"AudioTracks")
        self.AudioTracks.setStyleSheet(u"background-color: rgba(255, 134, 172, 100);\n"
"border-radius: 10px;\n"
"color: rgb(255, 134, 172);\n"
"border: 2px solid rgb(255, 134, 172);\n"
"")
        self.verticalLayout_4 = QVBoxLayout(self.AudioTracks)
        self.verticalLayout_4.setObjectName(u"verticalLayout_4")

        self.verticalLayout_3.addWidget(self.AudioTracks)


        self.verticalLayout.addWidget(self.widget_4)


        self.retranslateUi(Editor)

        QMetaObject.connectSlotsByName(Editor)
    # setupUi

    def retranslateUi(self, Editor):
        Editor.setWindowTitle(QCoreApplication.translate("Editor", u"Form", None))
        self.BackMenu.setText(QCoreApplication.translate("Editor", u"Back", None))
        self.label.setText(QCoreApplication.translate("Editor", u"Clip Editor", None))
        self.pushButton_2.setText(QCoreApplication.translate("Editor", u"Import", None))
        self.pushButton.setText(QCoreApplication.translate("Editor", u"Export", None))
        self.pushButton_3.setText(QCoreApplication.translate("Editor", u"Save", None))
        self.pushButton_4.setText(QCoreApplication.translate("Editor", u"Save New", None))
        self.lineEdit.setText(QCoreApplication.translate("Editor", u"New Clip", None))
    # retranslateUi

