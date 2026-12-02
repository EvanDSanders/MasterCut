# -*- coding: utf-8 -*-

################################################################################
## Form generated from reading UI file 'MainWindow.ui'
##
## Created by: Qt User Interface Compiler version 6.12.0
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
from PySide6.QtWidgets import (QApplication, QCheckBox, QFrame, QGridLayout,
    QHBoxLayout, QLabel, QMainWindow, QPushButton,
    QSizePolicy, QSpacerItem, QVBoxLayout, QWidget)

from src.UI.AnimatedLogo import AnimatedLogo
from src.UI.Settings.AppConfigure import AppConfigure
from src.UI.Editor.Editor import Editor
from src.UI.Library.Library import Library
from src.UI.Settings.Settings import Settings

class Ui_MainWindow(object):
    def setupUi(self, MainWindow):
        if not MainWindow.objectName():
            MainWindow.setObjectName(u"MainWindow")
        MainWindow.resize(1547, 945)
        self.centralwidget = QWidget(MainWindow)
        self.centralwidget.setObjectName(u"centralwidget")
        self.verticalLayout_7 = QVBoxLayout(self.centralwidget)
        self.verticalLayout_7.setObjectName(u"verticalLayout_7")
        self.horizontalLayout_2 = QHBoxLayout()
        self.horizontalLayout_2.setObjectName(u"horizontalLayout_2")
        self.BackMenu = QPushButton(self.centralwidget)
        self.BackMenu.setObjectName(u"BackMenu")

        self.horizontalLayout_2.addWidget(self.BackMenu)

        self.horizontalSpacer = QSpacerItem(40, 20, QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)

        self.horizontalLayout_2.addItem(self.horizontalSpacer)

        self.Title = QLabel(self.centralwidget)
        self.Title.setObjectName(u"Title")

        self.horizontalLayout_2.addWidget(self.Title)

        self.line = QFrame(self.centralwidget)
        self.line.setObjectName(u"line")
        sizePolicy = QSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        sizePolicy.setHorizontalStretch(0)
        sizePolicy.setVerticalStretch(0)
        sizePolicy.setHeightForWidth(self.line.sizePolicy().hasHeightForWidth())
        self.line.setSizePolicy(sizePolicy)
        self.line.setFrameShape(QFrame.Shape.HLine)
        self.line.setFrameShadow(QFrame.Shadow.Sunken)

        self.horizontalLayout_2.addWidget(self.line)

        self.Status = QLabel(self.centralwidget)
        self.Status.setObjectName(u"Status")

        self.horizontalLayout_2.addWidget(self.Status)

        self.horizontalSpacer_2 = QSpacerItem(40, 20, QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)

        self.horizontalLayout_2.addItem(self.horizontalSpacer_2)

        self.MasterCutEnabled = QCheckBox(self.centralwidget)
        self.MasterCutEnabled.setObjectName(u"MasterCutEnabled")

        self.horizontalLayout_2.addWidget(self.MasterCutEnabled)


        self.verticalLayout_7.addLayout(self.horizontalLayout_2)

        self.verticalWidget = QWidget(self.centralwidget)
        self.verticalWidget.setObjectName(u"verticalWidget")
        self.horizontalLayout = QHBoxLayout(self.verticalWidget)
        self.horizontalLayout.setObjectName(u"horizontalLayout")
        self.Panels = QWidget(self.verticalWidget)
        self.Panels.setObjectName(u"Panels")
        sizePolicy1 = QSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        sizePolicy1.setHorizontalStretch(3)
        sizePolicy1.setVerticalStretch(2)
        sizePolicy1.setHeightForWidth(self.Panels.sizePolicy().hasHeightForWidth())
        self.Panels.setSizePolicy(sizePolicy1)
        self.gridLayout_2 = QGridLayout(self.Panels)
        self.gridLayout_2.setObjectName(u"gridLayout_2")
        self.LibraryPanel = QWidget(self.Panels)
        self.LibraryPanel.setObjectName(u"LibraryPanel")
        self.verticalLayout_3 = QVBoxLayout(self.LibraryPanel)
        self.verticalLayout_3.setObjectName(u"verticalLayout_3")
        self.LibraryLabel = QLabel(self.LibraryPanel)
        self.LibraryLabel.setObjectName(u"LibraryLabel")
        self.LibraryLabel.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.verticalLayout_3.addWidget(self.LibraryLabel)

        self.LibraryWidget = Library(self.LibraryPanel)
        self.LibraryWidget.setObjectName(u"LibraryWidget")
        sizePolicy2 = QSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Expanding)
        sizePolicy2.setHorizontalStretch(0)
        sizePolicy2.setVerticalStretch(0)
        sizePolicy2.setHeightForWidth(self.LibraryWidget.sizePolicy().hasHeightForWidth())
        self.LibraryWidget.setSizePolicy(sizePolicy2)

        self.verticalLayout_3.addWidget(self.LibraryWidget)


        self.gridLayout_2.addWidget(self.LibraryPanel, 1, 1, 1, 1)

        self.EditorPanel = QWidget(self.Panels)
        self.EditorPanel.setObjectName(u"EditorPanel")
        self.verticalLayout = QVBoxLayout(self.EditorPanel)
        self.verticalLayout.setObjectName(u"verticalLayout")
        self.EditorLabel = QLabel(self.EditorPanel)
        self.EditorLabel.setObjectName(u"EditorLabel")
        self.EditorLabel.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.verticalLayout.addWidget(self.EditorLabel)

        self.EditorWidget = Editor(self.EditorPanel)
        self.EditorWidget.setObjectName(u"EditorWidget")
        sizePolicy2.setHeightForWidth(self.EditorWidget.sizePolicy().hasHeightForWidth())
        self.EditorWidget.setSizePolicy(sizePolicy2)

        self.verticalLayout.addWidget(self.EditorWidget)


        self.gridLayout_2.addWidget(self.EditorPanel, 1, 0, 1, 1)

        self.AppConfigurePanel = QWidget(self.Panels)
        self.AppConfigurePanel.setObjectName(u"AppConfigurePanel")
        self.verticalLayout_4 = QVBoxLayout(self.AppConfigurePanel)
        self.verticalLayout_4.setObjectName(u"verticalLayout_4")
        self.AppConfigureLabel = QLabel(self.AppConfigurePanel)
        self.AppConfigureLabel.setObjectName(u"AppConfigureLabel")
        sizePolicy3 = QSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Minimum)
        sizePolicy3.setHorizontalStretch(0)
        sizePolicy3.setVerticalStretch(0)
        sizePolicy3.setHeightForWidth(self.AppConfigureLabel.sizePolicy().hasHeightForWidth())
        self.AppConfigureLabel.setSizePolicy(sizePolicy3)
        self.AppConfigureLabel.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.verticalLayout_4.addWidget(self.AppConfigureLabel)

        self.AppConfigureWidget = AppConfigure(self.AppConfigurePanel)
        self.AppConfigureWidget.setObjectName(u"AppConfigureWidget")
        sizePolicy2.setHeightForWidth(self.AppConfigureWidget.sizePolicy().hasHeightForWidth())
        self.AppConfigureWidget.setSizePolicy(sizePolicy2)

        self.verticalLayout_4.addWidget(self.AppConfigureWidget)


        self.gridLayout_2.addWidget(self.AppConfigurePanel, 2, 0, 1, 1)

        self.SettingsPanel = QWidget(self.Panels)
        self.SettingsPanel.setObjectName(u"SettingsPanel")
        self.verticalLayout_5 = QVBoxLayout(self.SettingsPanel)
        self.verticalLayout_5.setObjectName(u"verticalLayout_5")
        self.SettingsLabel = QLabel(self.SettingsPanel)
        self.SettingsLabel.setObjectName(u"SettingsLabel")
        sizePolicy3.setHeightForWidth(self.SettingsLabel.sizePolicy().hasHeightForWidth())
        self.SettingsLabel.setSizePolicy(sizePolicy3)
        self.SettingsLabel.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.verticalLayout_5.addWidget(self.SettingsLabel)

        self.SettingsWidget = Settings(self.SettingsPanel)
        self.SettingsWidget.setObjectName(u"SettingsWidget")
        sizePolicy2.setHeightForWidth(self.SettingsWidget.sizePolicy().hasHeightForWidth())
        self.SettingsWidget.setSizePolicy(sizePolicy2)

        self.verticalLayout_5.addWidget(self.SettingsWidget)


        self.gridLayout_2.addWidget(self.SettingsPanel, 2, 1, 1, 1)


        self.horizontalLayout.addWidget(self.Panels)

        self.QuickActions = QWidget(self.verticalWidget)
        self.QuickActions.setObjectName(u"QuickActions")
        sizePolicy4 = QSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        sizePolicy4.setHorizontalStretch(1)
        sizePolicy4.setVerticalStretch(1)
        sizePolicy4.setHeightForWidth(self.QuickActions.sizePolicy().hasHeightForWidth())
        self.QuickActions.setSizePolicy(sizePolicy4)
        self.verticalLayout_2 = QVBoxLayout(self.QuickActions)
        self.verticalLayout_2.setObjectName(u"verticalLayout_2")
        self.QuickActionsLabel = QLabel(self.QuickActions)
        self.QuickActionsLabel.setObjectName(u"QuickActionsLabel")
        sizePolicy5 = QSizePolicy(QSizePolicy.Policy.MinimumExpanding, QSizePolicy.Policy.Expanding)
        sizePolicy5.setHorizontalStretch(0)
        sizePolicy5.setVerticalStretch(0)
        sizePolicy5.setHeightForWidth(self.QuickActionsLabel.sizePolicy().hasHeightForWidth())
        self.QuickActionsLabel.setSizePolicy(sizePolicy5)
        self.QuickActionsLabel.setMaximumSize(QSize(16777215, 24))
        self.QuickActionsLabel.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.verticalLayout_2.addWidget(self.QuickActionsLabel)

        self.RecordDesktop = QPushButton(self.QuickActions)
        self.RecordDesktop.setObjectName(u"RecordDesktop")

        self.verticalLayout_2.addWidget(self.RecordDesktop)

        self.RecordPick = QPushButton(self.QuickActions)
        self.RecordPick.setObjectName(u"RecordPick")

        self.verticalLayout_2.addWidget(self.RecordPick)

        self.QuickClip = QPushButton(self.QuickActions)
        self.QuickClip.setObjectName(u"QuickClip")

        self.verticalLayout_2.addWidget(self.QuickClip)

        self.verticalSpacer_2 = QSpacerItem(20, 40, QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Expanding)

        self.verticalLayout_2.addItem(self.verticalSpacer_2)

        self.AppLogo = AnimatedLogo(self.QuickActions)
        self.AppLogo.setObjectName(u"AppLogo")

        self.verticalLayout_2.addWidget(self.AppLogo)

        self.verticalSpacer = QSpacerItem(20, 40, QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Expanding)

        self.verticalLayout_2.addItem(self.verticalSpacer)

        self.ToTray = QPushButton(self.QuickActions)
        self.ToTray.setObjectName(u"ToTray")

        self.verticalLayout_2.addWidget(self.ToTray)

        self.Exit = QPushButton(self.QuickActions)
        self.Exit.setObjectName(u"Exit")

        self.verticalLayout_2.addWidget(self.Exit)


        self.horizontalLayout.addWidget(self.QuickActions)


        self.verticalLayout_7.addWidget(self.verticalWidget)

        MainWindow.setCentralWidget(self.centralwidget)

        self.retranslateUi(MainWindow)

        QMetaObject.connectSlotsByName(MainWindow)
    # setupUi

    def retranslateUi(self, MainWindow):
        MainWindow.setWindowTitle(QCoreApplication.translate("MainWindow", u"MainWindow", None))
        self.BackMenu.setText(QCoreApplication.translate("MainWindow", u"Back", None))
        self.Title.setText(QCoreApplication.translate("MainWindow", u"Master Cut", None))
        self.Status.setText(QCoreApplication.translate("MainWindow", u"Not Recording", None))
        self.MasterCutEnabled.setText(QCoreApplication.translate("MainWindow", u"MasterCut Enabled", None))
        self.LibraryLabel.setText(QCoreApplication.translate("MainWindow", u"Clip Library", None))
        self.EditorLabel.setText(QCoreApplication.translate("MainWindow", u"Clip Editor", None))
        self.AppConfigureLabel.setText(QCoreApplication.translate("MainWindow", u"Configure Apps and Audio", None))
        self.SettingsLabel.setText(QCoreApplication.translate("MainWindow", u"Settings", None))
        self.QuickActionsLabel.setText(QCoreApplication.translate("MainWindow", u"Quick Actions", None))
        self.RecordDesktop.setText(QCoreApplication.translate("MainWindow", u"Start Recording Desktop (Follows mouse)", None))
        self.RecordPick.setText(QCoreApplication.translate("MainWindow", u"Start Recording Any (Pick window)", None))
        self.QuickClip.setText(QCoreApplication.translate("MainWindow", u"Take Clip", None))
        self.AppLogo.setText(QCoreApplication.translate("MainWindow", u"TextLabel", None))
        self.ToTray.setText(QCoreApplication.translate("MainWindow", u"Return to Tray", None))
        self.Exit.setText(QCoreApplication.translate("MainWindow", u"Exit Now", None))
    # retranslateUi

