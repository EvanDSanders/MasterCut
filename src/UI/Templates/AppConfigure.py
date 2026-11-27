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
    QSizePolicy, QVBoxLayout, QWidget)

from src.UI.Settings.WindowSettingsList import WindowSettingsList

class Ui_AppConfigure(object):
    def setupUi(self, AppConfigure):
        if not AppConfigure.objectName():
            AppConfigure.setObjectName(u"AppConfigure")
        AppConfigure.resize(686, 405)
        self.verticalLayout = QVBoxLayout(AppConfigure)
        self.verticalLayout.setObjectName(u"verticalLayout")
        self.widget = QWidget(AppConfigure)
        self.widget.setObjectName(u"widget")
        self.horizontalLayout = QHBoxLayout(self.widget)
        self.horizontalLayout.setObjectName(u"horizontalLayout")
        self.BackMenu = QPushButton(self.widget)
        self.BackMenu.setObjectName(u"BackMenu")

        self.horizontalLayout.addWidget(self.BackMenu)

        self.NewWindowLabel = QLabel(self.widget)
        self.NewWindowLabel.setObjectName(u"NewWindowLabel")

        self.horizontalLayout.addWidget(self.NewWindowLabel)

        self.NewWindowPatern = QLineEdit(self.widget)
        self.NewWindowPatern.setObjectName(u"NewWindowPatern")

        self.horizontalLayout.addWidget(self.NewWindowPatern)

        self.NewWindowClass = QComboBox(self.widget)
        self.NewWindowClass.addItem("")
        self.NewWindowClass.addItem("")
        self.NewWindowClass.addItem("")
        self.NewWindowClass.addItem("")
        self.NewWindowClass.setObjectName(u"NewWindowClass")
        self.NewWindowClass.setMinimumSize(QSize(89, 0))

        self.horizontalLayout.addWidget(self.NewWindowClass)

        self.NewWindowAdd = QPushButton(self.widget)
        self.NewWindowAdd.setObjectName(u"NewWindowAdd")

        self.horizontalLayout.addWidget(self.NewWindowAdd)


        self.verticalLayout.addWidget(self.widget)

        self.widget_2 = QWidget(AppConfigure)
        self.widget_2.setObjectName(u"widget_2")
        sizePolicy = QSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Expanding)
        sizePolicy.setHorizontalStretch(0)
        sizePolicy.setVerticalStretch(0)
        sizePolicy.setHeightForWidth(self.widget_2.sizePolicy().hasHeightForWidth())
        self.widget_2.setSizePolicy(sizePolicy)
        self.horizontalLayout_2 = QHBoxLayout(self.widget_2)
        self.horizontalLayout_2.setObjectName(u"horizontalLayout_2")
        self.RecentWindows = QListWidget(self.widget_2)
        self.RecentWindows.setObjectName(u"RecentWindows")

        self.horizontalLayout_2.addWidget(self.RecentWindows)

        self.WindowSettingsList = WindowSettingsList(self.widget_2)
        self.WindowSettingsList.setObjectName(u"WindowSettingsList")
        sizePolicy1 = QSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        sizePolicy1.setHorizontalStretch(0)
        sizePolicy1.setVerticalStretch(0)
        sizePolicy1.setHeightForWidth(self.WindowSettingsList.sizePolicy().hasHeightForWidth())
        self.WindowSettingsList.setSizePolicy(sizePolicy1)

        self.horizontalLayout_2.addWidget(self.WindowSettingsList)


        self.verticalLayout.addWidget(self.widget_2)


        self.retranslateUi(AppConfigure)

        QMetaObject.connectSlotsByName(AppConfigure)
    # setupUi

    def retranslateUi(self, AppConfigure):
        AppConfigure.setWindowTitle(QCoreApplication.translate("AppConfigure", u"Form", None))
        self.BackMenu.setText(QCoreApplication.translate("AppConfigure", u"Back", None))
        self.NewWindowLabel.setText(QCoreApplication.translate("AppConfigure", u"Add Window", None))
        self.NewWindowPatern.setText(QCoreApplication.translate("AppConfigure", u"Window String", None))
        self.NewWindowClass.setItemText(0, QCoreApplication.translate("AppConfigure", u"Class", None))
        self.NewWindowClass.setItemText(1, QCoreApplication.translate("AppConfigure", u"Substring", None))
        self.NewWindowClass.setItemText(2, QCoreApplication.translate("AppConfigure", u"Glob", None))
        self.NewWindowClass.setItemText(3, QCoreApplication.translate("AppConfigure", u"RegEx", None))

#if QT_CONFIG(tooltip)
        self.NewWindowClass.setToolTip(QCoreApplication.translate("AppConfigure", u"<html><head/><body><p>This is the matching type for how a window is identfied.</p><p>Class: matches the window's class.</p><p>Substring: matches if the window contains the input text.</p><p>Glob: matches using glob syntax. `<span style=\" font-weight:700;\">*</span>`: any number of chars. `<span style=\" font-weight:700;\">?</span>`: 1 char. `<span style=\" font-weight:700;\">[0-9]</span>`: Ranges.</p><p>Regex: standard python Regular Expresion matching.</p></body></html>", None))
#endif // QT_CONFIG(tooltip)
        self.NewWindowAdd.setText(QCoreApplication.translate("AppConfigure", u"Add", None))
    # retranslateUi

