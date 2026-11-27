# -*- coding: utf-8 -*-

################################################################################
## Form generated from reading UI file 'MainWindow.ui'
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
from PySide6.QtWidgets import (QApplication, QGridLayout, QHBoxLayout, QLabel,
    QMainWindow, QPushButton, QSizePolicy, QSpacerItem,
    QVBoxLayout, QWidget)

from src.UI.Editor.Editor import Editor
from src.UI.Library.Library import Library
from src.UI.Settings.AppConfigure import AppConfigure
from src.UI.Settings.Settings import Settings

class Ui_MainWindow(object):
    def setupUi(self, MainWindow):
        if not MainWindow.objectName():
            MainWindow.setObjectName(u"MainWindow")
        MainWindow.resize(911, 557)
        self.centralwidget = QWidget(MainWindow)
        self.centralwidget.setObjectName(u"centralwidget")
        self.horizontalLayout = QHBoxLayout(self.centralwidget)
        self.horizontalLayout.setObjectName(u"horizontalLayout")
        self.Panels = QWidget(self.centralwidget)
        self.Panels.setObjectName(u"Panels")
        sizePolicy = QSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        sizePolicy.setHorizontalStretch(2)
        sizePolicy.setVerticalStretch(2)
        sizePolicy.setHeightForWidth(self.Panels.sizePolicy().hasHeightForWidth())
        self.Panels.setSizePolicy(sizePolicy)
        self.gridLayout_2 = QGridLayout(self.Panels)
        self.gridLayout_2.setObjectName(u"gridLayout_2")
        self.LibraryPanel = QWidget(self.Panels)
        self.LibraryPanel.setObjectName(u"LibraryPanel")
        self.verticalLayout_3 = QVBoxLayout(self.LibraryPanel)
        self.verticalLayout_3.setObjectName(u"verticalLayout_3")
        self.label_2 = QLabel(self.LibraryPanel)
        self.label_2.setObjectName(u"label_2")
        self.label_2.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.verticalLayout_3.addWidget(self.label_2)

        self.LibraryWidget = Library(self.LibraryPanel)
        self.LibraryWidget.setObjectName(u"LibraryWidget")
        sizePolicy1 = QSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Expanding)
        sizePolicy1.setHorizontalStretch(0)
        sizePolicy1.setVerticalStretch(0)
        sizePolicy1.setHeightForWidth(self.LibraryWidget.sizePolicy().hasHeightForWidth())
        self.LibraryWidget.setSizePolicy(sizePolicy1)

        self.verticalLayout_3.addWidget(self.LibraryWidget)


        self.gridLayout_2.addWidget(self.LibraryPanel, 0, 1, 1, 1)

        self.EditorPanel = QWidget(self.Panels)
        self.EditorPanel.setObjectName(u"EditorPanel")
        self.verticalLayout = QVBoxLayout(self.EditorPanel)
        self.verticalLayout.setObjectName(u"verticalLayout")
        self.label = QLabel(self.EditorPanel)
        self.label.setObjectName(u"label")
        self.label.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.verticalLayout.addWidget(self.label)

        self.EditorWidget = Editor(self.EditorPanel)
        self.EditorWidget.setObjectName(u"EditorWidget")
        sizePolicy1.setHeightForWidth(self.EditorWidget.sizePolicy().hasHeightForWidth())
        self.EditorWidget.setSizePolicy(sizePolicy1)

        self.verticalLayout.addWidget(self.EditorWidget)


        self.gridLayout_2.addWidget(self.EditorPanel, 0, 0, 1, 1)

        self.AppConfigurePanel = QWidget(self.Panels)
        self.AppConfigurePanel.setObjectName(u"AppConfigurePanel")
        self.verticalLayout_4 = QVBoxLayout(self.AppConfigurePanel)
        self.verticalLayout_4.setObjectName(u"verticalLayout_4")
        self.label_3 = QLabel(self.AppConfigurePanel)
        self.label_3.setObjectName(u"label_3")
        sizePolicy2 = QSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Minimum)
        sizePolicy2.setHorizontalStretch(0)
        sizePolicy2.setVerticalStretch(0)
        sizePolicy2.setHeightForWidth(self.label_3.sizePolicy().hasHeightForWidth())
        self.label_3.setSizePolicy(sizePolicy2)
        self.label_3.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.verticalLayout_4.addWidget(self.label_3)

        self.AppConfigureWidget = AppConfigure(self.AppConfigurePanel)
        self.AppConfigureWidget.setObjectName(u"AppConfigureWidget")
        sizePolicy1.setHeightForWidth(self.AppConfigureWidget.sizePolicy().hasHeightForWidth())
        self.AppConfigureWidget.setSizePolicy(sizePolicy1)

        self.verticalLayout_4.addWidget(self.AppConfigureWidget)


        self.gridLayout_2.addWidget(self.AppConfigurePanel, 1, 0, 1, 1)

        self.SettingsPanel = QWidget(self.Panels)
        self.SettingsPanel.setObjectName(u"SettingsPanel")
        self.verticalLayout_5 = QVBoxLayout(self.SettingsPanel)
        self.verticalLayout_5.setObjectName(u"verticalLayout_5")
        self.label_4 = QLabel(self.SettingsPanel)
        self.label_4.setObjectName(u"label_4")
        sizePolicy2.setHeightForWidth(self.label_4.sizePolicy().hasHeightForWidth())
        self.label_4.setSizePolicy(sizePolicy2)
        self.label_4.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.verticalLayout_5.addWidget(self.label_4)

        self.SettingsWidget = Settings(self.SettingsPanel)
        self.SettingsWidget.setObjectName(u"SettingsWidget")
        sizePolicy1.setHeightForWidth(self.SettingsWidget.sizePolicy().hasHeightForWidth())
        self.SettingsWidget.setSizePolicy(sizePolicy1)

        self.verticalLayout_5.addWidget(self.SettingsWidget)


        self.gridLayout_2.addWidget(self.SettingsPanel, 1, 1, 1, 1)


        self.horizontalLayout.addWidget(self.Panels)

        self.QuickActions = QWidget(self.centralwidget)
        self.QuickActions.setObjectName(u"QuickActions")
        sizePolicy3 = QSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        sizePolicy3.setHorizontalStretch(1)
        sizePolicy3.setVerticalStretch(1)
        sizePolicy3.setHeightForWidth(self.QuickActions.sizePolicy().hasHeightForWidth())
        self.QuickActions.setSizePolicy(sizePolicy3)
        self.verticalLayout_2 = QVBoxLayout(self.QuickActions)
        self.verticalLayout_2.setObjectName(u"verticalLayout_2")
        self.label_5 = QLabel(self.QuickActions)
        self.label_5.setObjectName(u"label_5")
        sizePolicy4 = QSizePolicy(QSizePolicy.Policy.MinimumExpanding, QSizePolicy.Policy.Expanding)
        sizePolicy4.setHorizontalStretch(0)
        sizePolicy4.setVerticalStretch(0)
        sizePolicy4.setHeightForWidth(self.label_5.sizePolicy().hasHeightForWidth())
        self.label_5.setSizePolicy(sizePolicy4)
        self.label_5.setMaximumSize(QSize(16777215, 24))
        self.label_5.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.verticalLayout_2.addWidget(self.label_5)

        self.pushButton = QPushButton(self.QuickActions)
        self.pushButton.setObjectName(u"pushButton")

        self.verticalLayout_2.addWidget(self.pushButton)

        self.pushButton_2 = QPushButton(self.QuickActions)
        self.pushButton_2.setObjectName(u"pushButton_2")

        self.verticalLayout_2.addWidget(self.pushButton_2)

        self.pushButton_3 = QPushButton(self.QuickActions)
        self.pushButton_3.setObjectName(u"pushButton_3")

        self.verticalLayout_2.addWidget(self.pushButton_3)

        self.verticalSpacer = QSpacerItem(20, 40, QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Expanding)

        self.verticalLayout_2.addItem(self.verticalSpacer)

        self.pushButton_4 = QPushButton(self.QuickActions)
        self.pushButton_4.setObjectName(u"pushButton_4")

        self.verticalLayout_2.addWidget(self.pushButton_4)

        self.pushButton_5 = QPushButton(self.QuickActions)
        self.pushButton_5.setObjectName(u"pushButton_5")

        self.verticalLayout_2.addWidget(self.pushButton_5)


        self.horizontalLayout.addWidget(self.QuickActions)

        MainWindow.setCentralWidget(self.centralwidget)

        self.retranslateUi(MainWindow)

        QMetaObject.connectSlotsByName(MainWindow)
    # setupUi

    def retranslateUi(self, MainWindow):
        MainWindow.setWindowTitle(QCoreApplication.translate("MainWindow", u"MainWindow", None))
        self.label_2.setText(QCoreApplication.translate("MainWindow", u"Library", None))
        self.label.setText(QCoreApplication.translate("MainWindow", u"Editor", None))
        self.label_3.setText(QCoreApplication.translate("MainWindow", u"Configure Apps", None))
        self.label_4.setText(QCoreApplication.translate("MainWindow", u"Settings", None))
        self.label_5.setText(QCoreApplication.translate("MainWindow", u"Quick Actions", None))
        self.pushButton.setText(QCoreApplication.translate("MainWindow", u"Start Recording Desktop", None))
        self.pushButton_2.setText(QCoreApplication.translate("MainWindow", u"Start Recording (Pick)", None))
        self.pushButton_3.setText(QCoreApplication.translate("MainWindow", u"Take Clip", None))
        self.pushButton_4.setText(QCoreApplication.translate("MainWindow", u"Return to Tray", None))
        self.pushButton_5.setText(QCoreApplication.translate("MainWindow", u"Exit Now", None))
    # retranslateUi

