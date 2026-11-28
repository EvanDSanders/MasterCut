# -*- coding: utf-8 -*-

################################################################################
## Form generated from reading UI file 'RunningConflict.ui'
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
from PySide6.QtWidgets import (QApplication, QDialog, QHBoxLayout, QPushButton,
    QSizePolicy, QSpacerItem, QTextBrowser, QVBoxLayout,
    QWidget)

class Ui_RunningConflict(object):
    def setupUi(self, Dialog):
        if not Dialog.objectName():
            Dialog.setObjectName(u"Dialog")
        Dialog.resize(400, 303)
        self.verticalLayout = QVBoxLayout(Dialog)
        self.verticalLayout.setObjectName(u"verticalLayout")
        self.textBrowser = QTextBrowser(Dialog)
        self.textBrowser.setObjectName(u"textBrowser")
        self.textBrowser.setStyleSheet(u"background-color: rgba(255, 255, 255, 0);")

        self.verticalLayout.addWidget(self.textBrowser)

        self.horizontalLayout = QHBoxLayout()
        self.horizontalLayout.setObjectName(u"horizontalLayout")
        self.horizontalSpacer = QSpacerItem(40, 20, QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)

        self.horizontalLayout.addItem(self.horizontalSpacer)

        self.Kill = QPushButton(Dialog)
        self.Kill.setObjectName(u"Kill")

        self.horizontalLayout.addWidget(self.Kill)

        self.Exit = QPushButton(Dialog)
        self.Exit.setObjectName(u"Exit")

        self.horizontalLayout.addWidget(self.Exit)

        self.OpenExit = QPushButton(Dialog)
        self.OpenExit.setObjectName(u"OpenExit")

        self.horizontalLayout.addWidget(self.OpenExit)


        self.verticalLayout.addLayout(self.horizontalLayout)


        self.retranslateUi(Dialog)

        QMetaObject.connectSlotsByName(Dialog)
    # setupUi

    def retranslateUi(self, Dialog):
        Dialog.setWindowTitle(QCoreApplication.translate("Dialog", u"Dialog", None))
        self.textBrowser.setHtml(QCoreApplication.translate("Dialog", u"<!DOCTYPE HTML PUBLIC \"-//W3C//DTD HTML 4.0//EN\" \"http://www.w3.org/TR/REC-html40/strict.dtd\">\n"
"<html><head><meta name=\"qrichtext\" content=\"1\" /><meta charset=\"utf-8\" /><style type=\"text/css\">\n"
"p, li { white-space: pre-wrap; }\n"
"hr { height: 1px; border-width: 0; }\n"
"li.unchecked::marker { content: \"\\2610\"; }\n"
"li.checked::marker { content: \"\\2612\"; }\n"
"</style></head><body style=\" font-family:'Noto Sans'; font-size:11pt; font-weight:400; font-style:normal;\">\n"
"<p align=\"center\" style=\" margin-top:0px; margin-bottom:0px; margin-left:0px; margin-right:0px; -qt-block-indent:0; text-indent:0px;\"><span style=\" font-size:18pt; font-weight:700;\">MasterCut is already running</span></p>\n"
"<p style=\"-qt-paragraph-type:empty; margin-top:0px; margin-bottom:0px; margin-left:0px; margin-right:0px; -qt-block-indent:0; text-indent:0px; font-size:18pt; font-weight:700;\"><br /></p>\n"
"<p style=\" margin-top:0px; margin-bottom:0px; margin-left:0px; margin-right:0px; -qt-block-inden"
                        "t:0; text-indent:0px;\">The other instance can be killed, with the potential of damaging data to start this instance.</p>\n"
"<p style=\"-qt-paragraph-type:empty; margin-top:0px; margin-bottom:0px; margin-left:0px; margin-right:0px; -qt-block-indent:0; text-indent:0px;\"><br /></p>\n"
"<p style=\" margin-top:0px; margin-bottom:0px; margin-left:0px; margin-right:0px; -qt-block-indent:0; text-indent:0px;\">Otherwise, this instance can be quit, with the option of opening the other.</p></body></html>", None))
#if QT_CONFIG(tooltip)
        self.Kill.setToolTip(QCoreApplication.translate("Dialog", u"<html><head/><body><p>Kill the other instance and start this one. Some data may be damaged.</p></body></html>", None))
#endif // QT_CONFIG(tooltip)
        self.Kill.setText(QCoreApplication.translate("Dialog", u"Kill Other", None))
#if QT_CONFIG(tooltip)
        self.Exit.setToolTip(QCoreApplication.translate("Dialog", u"<html><head/><body><p>Exit this instance.</p></body></html>", None))
#endif // QT_CONFIG(tooltip)
        self.Exit.setText(QCoreApplication.translate("Dialog", u"Exit", None))
#if QT_CONFIG(tooltip)
        self.OpenExit.setToolTip(QCoreApplication.translate("Dialog", u"<html><head/><body><p>Open the running MasterCut instance and exit this one.</p></body></html>", None))
#endif // QT_CONFIG(tooltip)
        self.OpenExit.setText(QCoreApplication.translate("Dialog", u"Open && Exit", None))
    # retranslateUi

