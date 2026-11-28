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
from PySide6.QtWidgets import (QApplication, QComboBox, QHBoxLayout, QLabel,
    QLayout, QLineEdit, QPushButton, QSizePolicy,
    QSpacerItem, QVBoxLayout, QWidget)

from src.UI.Editor.AudioTracks import AudioTracks
from src.UI.Editor.VideoPlayer import VideoPlayer
from src.UI.Editor.VideoTrack import VideoTrack

class Ui_Editor(object):
    def setupUi(self, Editor):
        if not Editor.objectName():
            Editor.setObjectName(u"Editor")
        Editor.resize(1106, 668)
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

        self.Import = QPushButton(self.widget_2)
        self.Import.setObjectName(u"Import")

        self.verticalLayout_2.addWidget(self.Import)

        self.Export = QPushButton(self.widget_2)
        self.Export.setObjectName(u"Export")

        self.verticalLayout_2.addWidget(self.Export)

        self.Save = QPushButton(self.widget_2)
        self.Save.setObjectName(u"Save")

        self.verticalLayout_2.addWidget(self.Save)

        self.SaveNew = QPushButton(self.widget_2)
        self.SaveNew.setObjectName(u"SaveNew")

        self.verticalLayout_2.addWidget(self.SaveNew)

        self.Name = QLineEdit(self.widget_2)
        self.Name.setObjectName(u"Name")
        self.Name.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.verticalLayout_2.addWidget(self.Name)

        self.comboBox = QComboBox(self.widget_2)
        self.comboBox.addItem("")
        self.comboBox.addItem("")
        self.comboBox.addItem("")
        self.comboBox.addItem("")
        self.comboBox.setObjectName(u"comboBox")
        self.comboBox.setLabelDrawingMode(QComboBox.LabelDrawingMode.UseStyle)

        self.verticalLayout_2.addWidget(self.comboBox)

        self.verticalSpacer = QSpacerItem(20, 40, QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Expanding)

        self.verticalLayout_2.addItem(self.verticalSpacer)

        self.PlayBackMode = QComboBox(self.widget_2)
        self.PlayBackMode.setObjectName(u"PlayBackMode")

        self.verticalLayout_2.addWidget(self.PlayBackMode)


        self.horizontalLayout.addWidget(self.widget_2)

        self.Player = VideoPlayer(self.widget)
        self.Player.setObjectName(u"Player")
        sizePolicy1 = QSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        sizePolicy1.setHorizontalStretch(10)
        sizePolicy1.setVerticalStretch(0)
        sizePolicy1.setHeightForWidth(self.Player.sizePolicy().hasHeightForWidth())
        self.Player.setSizePolicy(sizePolicy1)

        self.horizontalLayout.addWidget(self.Player)


        self.verticalLayout.addWidget(self.widget)

        self.widget_4 = QWidget(Editor)
        self.widget_4.setObjectName(u"widget_4")
        self.verticalLayout_3 = QVBoxLayout(self.widget_4)
        self.verticalLayout_3.setObjectName(u"verticalLayout_3")
        self.VideoTrack = VideoTrack(self.widget_4)
        self.VideoTrack.setObjectName(u"VideoTrack")

        self.verticalLayout_3.addWidget(self.VideoTrack)

        self.AudioTracks = AudioTracks(self.widget_4)
        self.AudioTracks.setObjectName(u"AudioTracks")
        self.verticalLayout_4 = QVBoxLayout(self.AudioTracks)
        self.verticalLayout_4.setObjectName(u"verticalLayout_4")

        self.verticalLayout_3.addWidget(self.AudioTracks)


        self.verticalLayout.addWidget(self.widget_4)


        self.retranslateUi(Editor)

        QMetaObject.connectSlotsByName(Editor)
    # setupUi

    def retranslateUi(self, Editor):
        Editor.setWindowTitle(QCoreApplication.translate("Editor", u"Form", None))
        self.label.setText(QCoreApplication.translate("Editor", u"Clip Editor", None))
        self.Import.setText(QCoreApplication.translate("Editor", u"Import", None))
        self.Export.setText(QCoreApplication.translate("Editor", u"Export", None))
        self.Save.setText(QCoreApplication.translate("Editor", u"Save", None))
        self.SaveNew.setText(QCoreApplication.translate("Editor", u"Save New", None))
#if QT_CONFIG(tooltip)
        self.Name.setToolTip(QCoreApplication.translate("Editor", u"<html><head/><body><p>Clip Name</p></body></html>", None))
#endif // QT_CONFIG(tooltip)
        self.Name.setText(QCoreApplication.translate("Editor", u"New Clip", None))
        self.comboBox.setItemText(0, QCoreApplication.translate("Editor", u"MP4", None))
        self.comboBox.setItemText(1, QCoreApplication.translate("Editor", u"MKV", None))
        self.comboBox.setItemText(2, QCoreApplication.translate("Editor", u"MOV", None))
        self.comboBox.setItemText(3, QCoreApplication.translate("Editor", u"GIF", None))

#if QT_CONFIG(tooltip)
        self.comboBox.setToolTip(QCoreApplication.translate("Editor", u"<html><head/><body><p>Clip Format</p></body></html>", None))
#endif // QT_CONFIG(tooltip)
    # retranslateUi

