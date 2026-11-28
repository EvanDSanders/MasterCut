# -*- coding: utf-8 -*-

################################################################################
## Form generated from reading UI file 'WindowSetting.ui'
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
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QHBoxLayout,
    QLabel, QLineEdit, QPushButton, QSizePolicy,
    QVBoxLayout, QWidget)

class Ui_WindowSetting(object):
    def setupUi(self, WindowSetting):
        if not WindowSetting.objectName():
            WindowSetting.setObjectName(u"WindowSetting")
        WindowSetting.resize(659, 86)
        self.verticalLayout_2 = QVBoxLayout(WindowSetting)
        self.verticalLayout_2.setObjectName(u"verticalLayout_2")
        self.horizontalLayout = QHBoxLayout()
        self.horizontalLayout.setObjectName(u"horizontalLayout")
        self.label = QLabel(WindowSetting)
        self.label.setObjectName(u"label")

        self.horizontalLayout.addWidget(self.label)

        self.Name = QLineEdit(WindowSetting)
        self.Name.setObjectName(u"Name")

        self.horizontalLayout.addWidget(self.Name)

        self.Enabled = QCheckBox(WindowSetting)
        self.Enabled.setObjectName(u"Enabled")

        self.horizontalLayout.addWidget(self.Enabled)

        self.Delete = QPushButton(WindowSetting)
        self.Delete.setObjectName(u"Delete")

        self.horizontalLayout.addWidget(self.Delete)


        self.verticalLayout_2.addLayout(self.horizontalLayout)

        self.horizontalLayout_2 = QHBoxLayout()
        self.horizontalLayout_2.setObjectName(u"horizontalLayout_2")
        self.label_2 = QLabel(WindowSetting)
        self.label_2.setObjectName(u"label_2")

        self.horizontalLayout_2.addWidget(self.label_2)

        self.MatchString = QLineEdit(WindowSetting)
        self.MatchString.setObjectName(u"MatchString")

        self.horizontalLayout_2.addWidget(self.MatchString)

        self.MatchType = QComboBox(WindowSetting)
        self.MatchType.addItem("")
        self.MatchType.addItem("")
        self.MatchType.addItem("")
        self.MatchType.addItem("")
        self.MatchType.setObjectName(u"MatchType")
        self.MatchType.setMinimumSize(QSize(89, 0))

        self.horizontalLayout_2.addWidget(self.MatchType)


        self.verticalLayout_2.addLayout(self.horizontalLayout_2)


        self.retranslateUi(WindowSetting)

        QMetaObject.connectSlotsByName(WindowSetting)
    # setupUi

    def retranslateUi(self, WindowSetting):
        WindowSetting.setWindowTitle(QCoreApplication.translate("WindowSetting", u"Form", None))
        self.label.setText(QCoreApplication.translate("WindowSetting", u"App Name", None))
#if QT_CONFIG(tooltip)
        self.Name.setToolTip(QCoreApplication.translate("WindowSetting", u"<html><head/><body><p>This is the name of the setting</p></body></html>", None))
#endif // QT_CONFIG(tooltip)
        self.Name.setText(QCoreApplication.translate("WindowSetting", u"Window A", None))
        self.Enabled.setText(QCoreApplication.translate("WindowSetting", u"Use", None))
        self.Delete.setText(QCoreApplication.translate("WindowSetting", u"Del", None))
        self.label_2.setText(QCoreApplication.translate("WindowSetting", u"Match String", None))
#if QT_CONFIG(tooltip)
        self.MatchString.setToolTip(QCoreApplication.translate("WindowSetting", u"<html><head/><body><p>The string use to match a window using selected matching method.</p></body></html>", None))
#endif // QT_CONFIG(tooltip)
        self.MatchString.setText(QCoreApplication.translate("WindowSetting", u"YourGame.exe", None))
        self.MatchType.setItemText(0, QCoreApplication.translate("WindowSetting", u"Class", None))
        self.MatchType.setItemText(1, QCoreApplication.translate("WindowSetting", u"Substring", None))
        self.MatchType.setItemText(2, QCoreApplication.translate("WindowSetting", u"Glob", None))
        self.MatchType.setItemText(3, QCoreApplication.translate("WindowSetting", u"RegEx", None))

#if QT_CONFIG(tooltip)
        self.MatchType.setToolTip(QCoreApplication.translate("WindowSetting", u"<html><head/><body><p>This is the matching type for how a window is identfied.</p><p>Class: matches the window's class.</p><p>Substring: matches if the window contains the input text.</p><p>Glob: matches using glob syntax. `<span style=\" font-weight:700;\">*</span>`: any number of chars. `<span style=\" font-weight:700;\">?</span>`: 1 char. `<span style=\" font-weight:700;\">[0-9]</span>`: Ranges.</p><p>Regex: standard python Regular Expresion matching.</p></body></html>", None))
#endif // QT_CONFIG(tooltip)
    # retranslateUi

