# -*- coding: utf-8 -*-

################################################################################
## Form generated from reading UI file 'AppConfigure.ui'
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
    QLineEdit, QListWidget, QListWidgetItem, QPushButton,
    QSizePolicy, QSpacerItem, QStackedWidget, QVBoxLayout,
    QWidget)

from src.UI.Settings.AudioSettingsList import AudioSettingsList
from src.UI.Settings.WindowSettingsList import WindowSettingsList

class Ui_AppConfigure(object):
    def setupUi(self, AppConfigure):
        if not AppConfigure.objectName():
            AppConfigure.setObjectName(u"AppConfigure")
        AppConfigure.resize(951, 724)
        self.verticalLayout = QVBoxLayout(AppConfigure)
        self.verticalLayout.setObjectName(u"verticalLayout")
        self.horizontalLayout_5 = QHBoxLayout()
        self.horizontalLayout_5.setObjectName(u"horizontalLayout_5")
        self.DisplayMode = QComboBox(AppConfigure)
        self.DisplayMode.addItem("")
        self.DisplayMode.addItem("")
        self.DisplayMode.addItem("")
        self.DisplayMode.addItem("")
        self.DisplayMode.setObjectName(u"DisplayMode")

        self.horizontalLayout_5.addWidget(self.DisplayMode)

        self.horizontalSpacer_2 = QSpacerItem(40, 20, QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)

        self.horizontalLayout_5.addItem(self.horizontalSpacer_2)

        self.label = QLabel(AppConfigure)
        self.label.setObjectName(u"label")

        self.horizontalLayout_5.addWidget(self.label)

        self.horizontalSpacer = QSpacerItem(40, 20, QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)

        self.horizontalLayout_5.addItem(self.horizontalSpacer)

        self.Save = QPushButton(AppConfigure)
        self.Save.setObjectName(u"Save")

        self.horizontalLayout_5.addWidget(self.Save)

        self.Load = QPushButton(AppConfigure)
        self.Load.setObjectName(u"Load")

        self.horizontalLayout_5.addWidget(self.Load)


        self.verticalLayout.addLayout(self.horizontalLayout_5)

        self.DeviceSwitch = QStackedWidget(AppConfigure)
        self.DeviceSwitch.setObjectName(u"DeviceSwitch")
        self.DeviceSwitch.setEnabled(True)
        sizePolicy = QSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Expanding)
        sizePolicy.setHorizontalStretch(0)
        sizePolicy.setVerticalStretch(0)
        sizePolicy.setHeightForWidth(self.DeviceSwitch.sizePolicy().hasHeightForWidth())
        self.DeviceSwitch.setSizePolicy(sizePolicy)
        self.DeviceSwitchPage1 = QWidget()
        self.DeviceSwitchPage1.setObjectName(u"DeviceSwitchPage1")
        self.verticalLayout_3 = QVBoxLayout(self.DeviceSwitchPage1)
        self.verticalLayout_3.setObjectName(u"verticalLayout_3")
        self.widget_2 = QWidget(self.DeviceSwitchPage1)
        self.widget_2.setObjectName(u"widget_2")
        self.horizontalLayout_2 = QHBoxLayout(self.widget_2)
        self.horizontalLayout_2.setObjectName(u"horizontalLayout_2")
        self.NewWindowLabel_2 = QLabel(self.widget_2)
        self.NewWindowLabel_2.setObjectName(u"NewWindowLabel_2")

        self.horizontalLayout_2.addWidget(self.NewWindowLabel_2)

        self.NewWindowPatern = QLineEdit(self.widget_2)
        self.NewWindowPatern.setObjectName(u"NewWindowPatern")

        self.horizontalLayout_2.addWidget(self.NewWindowPatern)

        self.NewWindowClass = QComboBox(self.widget_2)
        self.NewWindowClass.addItem("")
        self.NewWindowClass.addItem("")
        self.NewWindowClass.addItem("")
        self.NewWindowClass.addItem("")
        self.NewWindowClass.setObjectName(u"NewWindowClass")
        self.NewWindowClass.setMinimumSize(QSize(89, 0))

        self.horizontalLayout_2.addWidget(self.NewWindowClass)

        self.NewWindowAdd = QPushButton(self.widget_2)
        self.NewWindowAdd.setObjectName(u"NewWindowAdd")

        self.horizontalLayout_2.addWidget(self.NewWindowAdd)


        self.verticalLayout_3.addWidget(self.widget_2)

        self.horizontalLayout_4 = QHBoxLayout()
        self.horizontalLayout_4.setObjectName(u"horizontalLayout_4")
        self.RecentWindows = QListWidget(self.DeviceSwitchPage1)
        self.RecentWindows.setObjectName(u"RecentWindows")

        self.horizontalLayout_4.addWidget(self.RecentWindows)

        self.WindowSettingsList = WindowSettingsList(self.DeviceSwitchPage1)
        self.WindowSettingsList.setObjectName(u"WindowSettingsList")
        sizePolicy1 = QSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        sizePolicy1.setHorizontalStretch(0)
        sizePolicy1.setVerticalStretch(0)
        sizePolicy1.setHeightForWidth(self.WindowSettingsList.sizePolicy().hasHeightForWidth())
        self.WindowSettingsList.setSizePolicy(sizePolicy1)

        self.horizontalLayout_4.addWidget(self.WindowSettingsList)


        self.verticalLayout_3.addLayout(self.horizontalLayout_4)

        self.DeviceSwitch.addWidget(self.DeviceSwitchPage1)
        self.DeviceSwitchPage2 = QWidget()
        self.DeviceSwitchPage2.setObjectName(u"DeviceSwitchPage2")
        self.verticalLayout_2 = QVBoxLayout(self.DeviceSwitchPage2)
        self.verticalLayout_2.setObjectName(u"verticalLayout_2")
        self.widget_3 = QWidget(self.DeviceSwitchPage2)
        self.widget_3.setObjectName(u"widget_3")
        self.horizontalLayout_3 = QHBoxLayout(self.widget_3)
        self.horizontalLayout_3.setObjectName(u"horizontalLayout_3")
        self.NewAudioLabel = QLabel(self.widget_3)
        self.NewAudioLabel.setObjectName(u"NewAudioLabel")

        self.horizontalLayout_3.addWidget(self.NewAudioLabel)

        self.NewAudioPatern = QLineEdit(self.widget_3)
        self.NewAudioPatern.setObjectName(u"NewAudioPatern")

        self.horizontalLayout_3.addWidget(self.NewAudioPatern)

        self.NewAudioClass = QComboBox(self.widget_3)
        self.NewAudioClass.addItem("")
        self.NewAudioClass.addItem("")
        self.NewAudioClass.addItem("")
        self.NewAudioClass.addItem("")
        self.NewAudioClass.setObjectName(u"NewAudioClass")
        self.NewAudioClass.setMinimumSize(QSize(89, 0))

        self.horizontalLayout_3.addWidget(self.NewAudioClass)

        self.NewAudioAdd = QPushButton(self.widget_3)
        self.NewAudioAdd.setObjectName(u"NewAudioAdd")

        self.horizontalLayout_3.addWidget(self.NewAudioAdd)


        self.verticalLayout_2.addWidget(self.widget_3)

        self.horizontalLayout = QHBoxLayout()
        self.horizontalLayout.setObjectName(u"horizontalLayout")
        self.AudioSources = QListWidget(self.DeviceSwitchPage2)
        self.AudioSources.setObjectName(u"AudioSources")

        self.horizontalLayout.addWidget(self.AudioSources)

        self.AudioSettingsList = AudioSettingsList(self.DeviceSwitchPage2)
        self.AudioSettingsList.setObjectName(u"AudioSettingsList")
        sizePolicy1.setHeightForWidth(self.AudioSettingsList.sizePolicy().hasHeightForWidth())
        self.AudioSettingsList.setSizePolicy(sizePolicy1)

        self.horizontalLayout.addWidget(self.AudioSettingsList)


        self.verticalLayout_2.addLayout(self.horizontalLayout)

        self.DeviceSwitch.addWidget(self.DeviceSwitchPage2)

        self.verticalLayout.addWidget(self.DeviceSwitch)


        self.retranslateUi(AppConfigure)

        self.DeviceSwitch.setCurrentIndex(1)


        QMetaObject.connectSlotsByName(AppConfigure)
    # setupUi

    def retranslateUi(self, AppConfigure):
        AppConfigure.setWindowTitle(QCoreApplication.translate("AppConfigure", u"Form", None))
        self.DisplayMode.setItemText(0, QCoreApplication.translate("AppConfigure", u"Windows", None))
        self.DisplayMode.setItemText(1, QCoreApplication.translate("AppConfigure", u"Audio Sources", None))
        self.DisplayMode.setItemText(2, QCoreApplication.translate("AppConfigure", u"Split View", None))
        self.DisplayMode.setItemText(3, QCoreApplication.translate("AppConfigure", u"Scroll View", None))

        self.label.setText(QCoreApplication.translate("AppConfigure", u"Apps & Audio", None))
        self.Save.setText(QCoreApplication.translate("AppConfigure", u"Save", None))
        self.Load.setText(QCoreApplication.translate("AppConfigure", u"Load", None))
        self.NewWindowLabel_2.setText(QCoreApplication.translate("AppConfigure", u"Add Window", None))
        self.NewWindowPatern.setText(QCoreApplication.translate("AppConfigure", u"Window String", None))
        self.NewWindowClass.setItemText(0, QCoreApplication.translate("AppConfigure", u"Class", None))
        self.NewWindowClass.setItemText(1, QCoreApplication.translate("AppConfigure", u"Substring", None))
        self.NewWindowClass.setItemText(2, QCoreApplication.translate("AppConfigure", u"Glob", None))
        self.NewWindowClass.setItemText(3, QCoreApplication.translate("AppConfigure", u"RegEx", None))

#if QT_CONFIG(tooltip)
        self.NewWindowClass.setToolTip(QCoreApplication.translate("AppConfigure", u"<html><head/><body><p>This is the matching type for how a window is identfied.</p><p>Class: matches the window's class.</p><p>Substring: matches if the window contains the input text.</p><p>Glob: matches using glob syntax. `<span style=\" font-weight:700;\">*</span>`: any number of chars. `<span style=\" font-weight:700;\">?</span>`: 1 char. `<span style=\" font-weight:700;\">[0-9]</span>`: Ranges.</p><p>Regex: standard python Regular Expresion matching.</p></body></html>", None))
#endif // QT_CONFIG(tooltip)
        self.NewWindowAdd.setText(QCoreApplication.translate("AppConfigure", u"Add", None))
        self.NewAudioLabel.setText(QCoreApplication.translate("AppConfigure", u"Add Audio Source", None))
        self.NewAudioPatern.setText(QCoreApplication.translate("AppConfigure", u"Source String", None))
        self.NewAudioClass.setItemText(0, QCoreApplication.translate("AppConfigure", u"Class", None))
        self.NewAudioClass.setItemText(1, QCoreApplication.translate("AppConfigure", u"Substring", None))
        self.NewAudioClass.setItemText(2, QCoreApplication.translate("AppConfigure", u"Glob", None))
        self.NewAudioClass.setItemText(3, QCoreApplication.translate("AppConfigure", u"RegEx", None))

#if QT_CONFIG(tooltip)
        self.NewAudioClass.setToolTip(QCoreApplication.translate("AppConfigure", u"<html><head/><body><p>This is the matching type for how a window is identfied.</p><p>Class: matches the window's class.</p><p>Substring: matches if the window contains the input text.</p><p>Glob: matches using glob syntax. `<span style=\" font-weight:700;\">*</span>`: any number of chars. `<span style=\" font-weight:700;\">?</span>`: 1 char. `<span style=\" font-weight:700;\">[0-9]</span>`: Ranges.</p><p>Regex: standard python Regular Expresion matching.</p></body></html>", None))
#endif // QT_CONFIG(tooltip)
        self.NewAudioAdd.setText(QCoreApplication.translate("AppConfigure", u"Add", None))
    # retranslateUi

