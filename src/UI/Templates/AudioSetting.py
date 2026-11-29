# -*- coding: utf-8 -*-

################################################################################
## Form generated from reading UI file 'AudioSetting.ui'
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

class Ui_AudioSetting(object):
    def setupUi(self, AudioSetting):
        if not AudioSetting.objectName():
            AudioSetting.setObjectName(u"AudioSetting")
        AudioSetting.resize(659, 86)
        self.verticalLayout_2 = QVBoxLayout(AudioSetting)
        self.verticalLayout_2.setObjectName(u"verticalLayout_2")
        self.horizontalLayout = QHBoxLayout()
        self.horizontalLayout.setObjectName(u"horizontalLayout")
        self.SourceType = QLabel(AudioSetting)
        self.SourceType.setObjectName(u"SourceType")

        self.horizontalLayout.addWidget(self.SourceType)

        self.label = QLabel(AudioSetting)
        self.label.setObjectName(u"label")

        self.horizontalLayout.addWidget(self.label)

        self.Name = QLineEdit(AudioSetting)
        self.Name.setObjectName(u"Name")

        self.horizontalLayout.addWidget(self.Name)

        self.Enabled = QCheckBox(AudioSetting)
        self.Enabled.setObjectName(u"Enabled")

        self.horizontalLayout.addWidget(self.Enabled)

        self.Delete = QPushButton(AudioSetting)
        self.Delete.setObjectName(u"Delete")

        self.horizontalLayout.addWidget(self.Delete)


        self.verticalLayout_2.addLayout(self.horizontalLayout)

        self.horizontalLayout_2 = QHBoxLayout()
        self.horizontalLayout_2.setObjectName(u"horizontalLayout_2")
        self.label_2 = QLabel(AudioSetting)
        self.label_2.setObjectName(u"label_2")

        self.horizontalLayout_2.addWidget(self.label_2)

        self.MatchString = QLineEdit(AudioSetting)
        self.MatchString.setObjectName(u"MatchString")

        self.horizontalLayout_2.addWidget(self.MatchString)

        self.MatchType = QComboBox(AudioSetting)
        self.MatchType.addItem("")
        self.MatchType.addItem("")
        self.MatchType.addItem("")
        self.MatchType.addItem("")
        self.MatchType.setObjectName(u"MatchType")
        self.MatchType.setMinimumSize(QSize(89, 0))

        self.horizontalLayout_2.addWidget(self.MatchType)


        self.verticalLayout_2.addLayout(self.horizontalLayout_2)


        self.retranslateUi(AudioSetting)

        QMetaObject.connectSlotsByName(AudioSetting)
    # setupUi

    def retranslateUi(self, AudioSetting):
        AudioSetting.setWindowTitle(QCoreApplication.translate("AudioSetting", u"Form", None))
        self.SourceType.setText(QCoreApplication.translate("AudioSetting", u"In", None))
        self.label.setText(QCoreApplication.translate("AudioSetting", u"Source Name", None))
#if QT_CONFIG(tooltip)
        self.Name.setToolTip(QCoreApplication.translate("AudioSetting", u"<html><head/><body><p>This is the name of the setting</p></body></html>", None))
#endif // QT_CONFIG(tooltip)
        self.Name.setText(QCoreApplication.translate("AudioSetting", u"Source A", None))
        self.Enabled.setText(QCoreApplication.translate("AudioSetting", u"Use", None))
        self.Delete.setText(QCoreApplication.translate("AudioSetting", u"Del", None))
        self.label_2.setText(QCoreApplication.translate("AudioSetting", u"Match String", None))
#if QT_CONFIG(tooltip)
        self.MatchString.setToolTip(QCoreApplication.translate("AudioSetting", u"<html><head/><body><p>The string use to match a device using selected matching method.</p></body></html>", None))
#endif // QT_CONFIG(tooltip)
        self.MatchString.setText(QCoreApplication.translate("AudioSetting", u"Game Pro Out", None))
        self.MatchType.setItemText(0, QCoreApplication.translate("AudioSetting", u"Class", None))
        self.MatchType.setItemText(1, QCoreApplication.translate("AudioSetting", u"Substring", None))
        self.MatchType.setItemText(2, QCoreApplication.translate("AudioSetting", u"Glob", None))
        self.MatchType.setItemText(3, QCoreApplication.translate("AudioSetting", u"RegEx", None))

#if QT_CONFIG(tooltip)
        self.MatchType.setToolTip(QCoreApplication.translate("AudioSetting", u"<html><head/><body><p>This is the matching type for how a device is identified.</p><p>Class: matches the device's node name.</p><p>Substring: matches if the device description contains the input text.</p><p>Glob: matches using glob syntax. `<span style=\" font-weight:700;\">*</span>`: any number of chars. `<span style=\" font-weight:700;\">?</span>`: 1 char. `<span style=\" font-weight:700;\">[0-9]</span>`: Ranges.</p><p>Regex: standard python Regular Expresion matching.</p></body></html>", None))
#endif // QT_CONFIG(tooltip)
    # retranslateUi

