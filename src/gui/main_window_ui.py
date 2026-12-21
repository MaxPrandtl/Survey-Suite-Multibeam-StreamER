# -*- coding: utf-8 -*-

################################################################################
## Form generated from reading UI file 'main_window.ui'
##
## Created by: Qt User Interface Compiler version 6.10.0
##
## WARNING! All changes made in this file will be lost when recompiling UI file!
################################################################################

from PySide6.QtCore import (QCoreApplication, QDate, QDateTime, QLocale,
    QMetaObject, QObject, QPoint, QRect,
    QSize, QTime, QUrl, Qt)
from PySide6.QtGui import (QAction, QBrush, QColor, QConicalGradient,
    QCursor, QFont, QFontDatabase, QGradient,
    QIcon, QImage, QKeySequence, QLinearGradient,
    QPainter, QPalette, QPixmap, QRadialGradient,
    QTransform)
from PySide6.QtWidgets import (QApplication, QFrame, QGroupBox, QHBoxLayout,
    QLabel, QMainWindow, QMenu, QMenuBar,
    QSizePolicy, QSpacerItem, QStatusBar, QToolBar,
    QVBoxLayout, QWidget)

class Ui_MainWindow(object):
    def setupUi(self, MainWindow):
        if not MainWindow.objectName():
            MainWindow.setObjectName(u"MainWindow")
        MainWindow.resize(1283, 900)
        self.actionOpenDatabase = QAction(MainWindow)
        self.actionOpenDatabase.setObjectName(u"actionOpenDatabase")
        self.actionExportCSV = QAction(MainWindow)
        self.actionExportCSV.setObjectName(u"actionExportCSV")
        self.actionExit = QAction(MainWindow)
        self.actionExit.setObjectName(u"actionExit")
        self.actionToggleToolbar = QAction(MainWindow)
        self.actionToggleToolbar.setObjectName(u"actionToggleToolbar")
        self.actionToggleToolbar.setCheckable(True)
        self.actionToggleToolbar.setChecked(True)
        self.actionToggleStatusBar = QAction(MainWindow)
        self.actionToggleStatusBar.setObjectName(u"actionToggleStatusBar")
        self.actionToggleStatusBar.setCheckable(True)
        self.actionToggleStatusBar.setChecked(True)
        self.actionFullScreen = QAction(MainWindow)
        self.actionFullScreen.setObjectName(u"actionFullScreen")
        self.actionFullScreen.setCheckable(True)
        self.actionSettings = QAction(MainWindow)
        self.actionSettings.setObjectName(u"actionSettings")
        self.actionAddPin = QAction(MainWindow)
        self.actionAddPin.setObjectName(u"actionAddPin")
        self.actionManagePins = QAction(MainWindow)
        self.actionManagePins.setObjectName(u"actionManagePins")
        self.actionRefreshMap = QAction(MainWindow)
        self.actionRefreshMap.setObjectName(u"actionRefreshMap")
        self.actionStart = QAction(MainWindow)
        self.actionStart.setObjectName(u"actionStart")
        icon = QIcon(QIcon.fromTheme(u"media-playback-start"))
        self.actionStart.setIcon(icon)
        self.actionPause = QAction(MainWindow)
        self.actionPause.setObjectName(u"actionPause")
        self.actionPause.setEnabled(False)
        icon1 = QIcon(QIcon.fromTheme(u"media-playback-pause"))
        self.actionPause.setIcon(icon1)
        self.actionStop = QAction(MainWindow)
        self.actionStop.setObjectName(u"actionStop")
        self.actionStop.setEnabled(False)
        icon2 = QIcon(QIcon.fromTheme(u"media-playback-stop"))
        self.actionStop.setIcon(icon2)
        self.actionRefresh = QAction(MainWindow)
        self.actionRefresh.setObjectName(u"actionRefresh")
        icon3 = QIcon(QIcon.fromTheme(u"view-refresh"))
        self.actionRefresh.setIcon(icon3)
        self.actionAbout = QAction(MainWindow)
        self.actionAbout.setObjectName(u"actionAbout")
        self.actionDocumentation = QAction(MainWindow)
        self.actionDocumentation.setObjectName(u"actionDocumentation")
        self.centralwidget = QWidget(MainWindow)
        self.centralwidget.setObjectName(u"centralwidget")
        self.horizontalLayout = QHBoxLayout(self.centralwidget)
        self.horizontalLayout.setSpacing(0)
        self.horizontalLayout.setObjectName(u"horizontalLayout")
        self.horizontalLayout.setContentsMargins(0, 0, 0, 0)
        self.mapViewerContainer = QWidget(self.centralwidget)
        self.mapViewerContainer.setObjectName(u"mapViewerContainer")
        self.mapViewerLayout = QVBoxLayout(self.mapViewerContainer)
        self.mapViewerLayout.setSpacing(0)
        self.mapViewerLayout.setObjectName(u"mapViewerLayout")
        self.mapViewerLayout.setContentsMargins(0, 0, 0, 0)

        self.horizontalLayout.addWidget(self.mapViewerContainer)

        self.dataPanel = QWidget(self.centralwidget)
        self.dataPanel.setObjectName(u"dataPanel")
        self.dataPanel.setMinimumSize(QSize(300, 0))
        self.dataPanel.setMaximumSize(QSize(400, 16777215))
        self.dataPanel.setStyleSheet(u"QWidget#dataPanel {\n"
"    background-color: #2b2b2b;\n"
"    border-left: 1px solid #555;\n"
"}")
        self.verticalLayout_5 = QVBoxLayout(self.dataPanel)
        self.verticalLayout_5.setObjectName(u"verticalLayout_5")
        self.groupBox = QGroupBox(self.dataPanel)
        self.groupBox.setObjectName(u"groupBox")
        self.verticalLayout_3 = QVBoxLayout(self.groupBox)
        self.verticalLayout_3.setObjectName(u"verticalLayout_3")
        self.vesselNameLabel = QLabel(self.groupBox)
        self.vesselNameLabel.setObjectName(u"vesselNameLabel")
        self.vesselNameLabel.setStyleSheet(u"QLabel {\n"
"    font-size: 13px;\n"
"    font-weight: bold;\n"
"    color: #4CAF50;\n"
"}")

        self.verticalLayout_3.addWidget(self.vesselNameLabel)

        self.line = QFrame(self.groupBox)
        self.line.setObjectName(u"line")
        self.line.setFrameShape(QFrame.Shape.HLine)
        self.line.setFrameShadow(QFrame.Shadow.Sunken)

        self.verticalLayout_3.addWidget(self.line)

        self.verticalLayout = QVBoxLayout()
        self.verticalLayout.setObjectName(u"verticalLayout")
        self.attitudeHeader = QLabel(self.groupBox)
        self.attitudeHeader.setObjectName(u"attitudeHeader")
        self.attitudeHeader.setStyleSheet(u"QLabel {\n"
"    font-size: 14px;\n"
"    font-weight: bold;\n"
"    color: #ffffff;\n"
"    margin-top: 10px;\n"
"}")

        self.verticalLayout.addWidget(self.attitudeHeader)

        self.rollLabel = QLabel(self.groupBox)
        self.rollLabel.setObjectName(u"rollLabel")
        self.rollLabel.setStyleSheet(u"QLabel {\n"
"    font-size: 12px;\n"
"    font-weight: bold;\n"
"    color: #dddddd;\n"
"}")

        self.verticalLayout.addWidget(self.rollLabel)

        self.pitchLabel = QLabel(self.groupBox)
        self.pitchLabel.setObjectName(u"pitchLabel")
        self.pitchLabel.setStyleSheet(u"QLabel {\n"
"    font-size: 12px;\n"
"    font-weight: bold;\n"
"    color: #dddddd;\n"
"}")

        self.verticalLayout.addWidget(self.pitchLabel)

        self.headingLabel = QLabel(self.groupBox)
        self.headingLabel.setObjectName(u"headingLabel")
        self.headingLabel.setStyleSheet(u"QLabel {\n"
"    font-size: 12px;\n"
"    font-weight: bold;\n"
"    color: #dddddd;\n"
"}")

        self.verticalLayout.addWidget(self.headingLabel)


        self.verticalLayout_3.addLayout(self.verticalLayout)

        self.verticalLayout_2 = QVBoxLayout()
        self.verticalLayout_2.setObjectName(u"verticalLayout_2")
        self.positionHeader = QLabel(self.groupBox)
        self.positionHeader.setObjectName(u"positionHeader")
        self.positionHeader.setStyleSheet(u"QLabel {\n"
"    font-size: 14px;\n"
"    font-weight: bold;\n"
"    color: #ffffff;\n"
"    margin-top: 10px;\n"
"}")

        self.verticalLayout_2.addWidget(self.positionHeader)

        self.latitudeLabel = QLabel(self.groupBox)
        self.latitudeLabel.setObjectName(u"latitudeLabel")
        self.latitudeLabel.setStyleSheet(u"QLabel {\n"
"    font-size: 12px;\n"
"    font-weight: bold;\n"
"    color: #dddddd;\n"
"}")

        self.verticalLayout_2.addWidget(self.latitudeLabel)

        self.longitudeLabel = QLabel(self.groupBox)
        self.longitudeLabel.setObjectName(u"longitudeLabel")
        self.longitudeLabel.setStyleSheet(u"QLabel {\n"
"    font-size: 12px;\n"
"    font-weight: bold;\n"
"    color: #dddddd;\n"
"}")

        self.verticalLayout_2.addWidget(self.longitudeLabel)

        self.altitudeLabel = QLabel(self.groupBox)
        self.altitudeLabel.setObjectName(u"altitudeLabel")
        self.altitudeLabel.setStyleSheet(u"QLabel {\n"
"    font-size: 12px;\n"
"    font-weight: bold;\n"
"    color: #dddddd;\n"
"}")

        self.verticalLayout_2.addWidget(self.altitudeLabel)

        self.fixTypeLabel = QLabel(self.groupBox)
        self.fixTypeLabel.setObjectName(u"fixTypeLabel")
        self.fixTypeLabel.setStyleSheet(u"QLabel {\n"
"    font-size: 12px;\n"
"    font-weight: bold;\n"
"    color: #dddddd;\n"
"}")

        self.verticalLayout_2.addWidget(self.fixTypeLabel)


        self.verticalLayout_3.addLayout(self.verticalLayout_2)

        self.line_2 = QFrame(self.groupBox)
        self.line_2.setObjectName(u"line_2")
        self.line_2.setFrameShape(QFrame.Shape.HLine)
        self.line_2.setFrameShadow(QFrame.Shadow.Sunken)

        self.verticalLayout_3.addWidget(self.line_2)

        self.timestampLabel = QLabel(self.groupBox)
        self.timestampLabel.setObjectName(u"timestampLabel")
        self.timestampLabel.setStyleSheet(u"QLabel {\n"
"    font-size: 11px;\n"
"    color: #aaaaaa;\n"
"}")

        self.verticalLayout_3.addWidget(self.timestampLabel)


        self.verticalLayout_5.addWidget(self.groupBox)

        self.groupBox_2 = QGroupBox(self.dataPanel)
        self.groupBox_2.setObjectName(u"groupBox_2")
        self.verticalLayout_4 = QVBoxLayout(self.groupBox_2)
        self.verticalLayout_4.setObjectName(u"verticalLayout_4")
        self.TargetNameLabel = QLabel(self.groupBox_2)
        self.TargetNameLabel.setObjectName(u"TargetNameLabel")
        self.TargetNameLabel.setStyleSheet(u"QLabel {\n"
"    font-size: 13px;\n"
"    font-weight: bold;\n"
"    color: #4CAF50;\n"
"}")

        self.verticalLayout_4.addWidget(self.TargetNameLabel)

        self.line_3 = QFrame(self.groupBox_2)
        self.line_3.setObjectName(u"line_3")
        self.line_3.setFrameShape(QFrame.Shape.HLine)
        self.line_3.setFrameShadow(QFrame.Shadow.Sunken)

        self.verticalLayout_4.addWidget(self.line_3)

        self.verticalLayout_6 = QVBoxLayout()
        self.verticalLayout_6.setObjectName(u"verticalLayout_6")
        self.positionHeader_target = QLabel(self.groupBox_2)
        self.positionHeader_target.setObjectName(u"positionHeader_target")
        self.positionHeader_target.setStyleSheet(u"QLabel {\n"
"    font-size: 14px;\n"
"    font-weight: bold;\n"
"    color: #ffffff;\n"
"    margin-top: 10px;\n"
"}")

        self.verticalLayout_6.addWidget(self.positionHeader_target)

        # Geo Coordinates
        self.geoCoordLabel = QLabel(self.groupBox_2)
        self.geoCoordLabel.setObjectName(u"geoCoordLabel")
        self.geoCoordLabel.setStyleSheet(u"QLabel { font-size: 11px; color: #dddddd; }")
        self.verticalLayout_6.addWidget(self.geoCoordLabel)

        self.latitudeLabel_2 = QLabel(self.groupBox_2)
        self.latitudeLabel_2.setObjectName(u"latitudeLabel_2")
        self.latitudeLabel_2.setStyleSheet(u"QLabel {\n"
"    font-size: 12px;\n"
"    font-weight: bold;\n"
"    color: #dddddd;\n"
"}")

        self.verticalLayout_6.addWidget(self.latitudeLabel_2)

        self.altitudeLabel_2 = QLabel(self.groupBox_2)
        self.altitudeLabel_2.setObjectName(u"altitudeLabel_2")
        self.altitudeLabel_2.setStyleSheet(u"QLabel {\n"
"    font-size: 12px;\n"
"    font-weight: bold;\n"
"    color: #dddddd;\n"
"}")

        self.verticalLayout_6.addWidget(self.altitudeLabel_2)

        # XYZ Section
        self.xyzHeaderLabel = QLabel(self.groupBox_2)
        self.xyzHeaderLabel.setObjectName(u"xyzHeaderLabel")
        self.xyzHeaderLabel.setStyleSheet(u"QLabel { font-size: 12px; font-weight: bold; color: #ffffff; margin-top: 8px; }")
        self.verticalLayout_6.addWidget(self.xyzHeaderLabel)

        self.xyzLabel = QLabel(self.groupBox_2)
        self.xyzLabel.setObjectName(u"xyzLabel")
        self.xyzLabel.setStyleSheet(u"QLabel { font-size: 11px; color: #dddddd; }")
        self.verticalLayout_6.addWidget(self.xyzLabel)

        # NED Section
        self.nedHeaderLabel = QLabel(self.groupBox_2)
        self.nedHeaderLabel.setObjectName(u"nedHeaderLabel")
        self.nedHeaderLabel.setStyleSheet(u"QLabel { font-size: 12px; font-weight: bold; color: #ffffff; margin-top: 8px; }")
        self.verticalLayout_6.addWidget(self.nedHeaderLabel)

        self.nedLabel = QLabel(self.groupBox_2)
        self.nedLabel.setObjectName(u"nedLabel")
        self.nedLabel.setStyleSheet(u"QLabel { font-size: 11px; color: #dddddd; }")
        self.verticalLayout_6.addWidget(self.nedLabel)

        # Signal Quality Section
        self.signalHeaderLabel = QLabel(self.groupBox_2)
        self.signalHeaderLabel.setObjectName(u"signalHeaderLabel")
        self.signalHeaderLabel.setStyleSheet(u"QLabel { font-size: 12px; font-weight: bold; color: #ffffff; margin-top: 8px; }")
        self.verticalLayout_6.addWidget(self.signalHeaderLabel)

        self.rssiLabel = QLabel(self.groupBox_2)
        self.rssiLabel.setObjectName(u"rssiLabel")
        self.rssiLabel.setStyleSheet(u"QLabel { font-size: 11px; color: #dddddd; }")
        self.verticalLayout_6.addWidget(self.rssiLabel)

        self.integrityLabel = QLabel(self.groupBox_2)
        self.integrityLabel.setObjectName(u"integrityLabel")
        self.integrityLabel.setStyleSheet(u"QLabel { font-size: 11px; color: #dddddd; }")
        self.verticalLayout_6.addWidget(self.integrityLabel)

        self.accuracyLabel = QLabel(self.groupBox_2)
        self.accuracyLabel.setObjectName(u"accuracyLabel")
        self.accuracyLabel.setStyleSheet(u"QLabel { font-size: 11px; color: #dddddd; }")
        self.verticalLayout_6.addWidget(self.accuracyLabel)


        self.verticalLayout_4.addLayout(self.verticalLayout_6)

        self.line_4 = QFrame(self.groupBox_2)
        self.line_4.setObjectName(u"line_4")
        self.line_4.setFrameShape(QFrame.Shape.HLine)
        self.line_4.setFrameShadow(QFrame.Shadow.Sunken)

        self.verticalLayout_4.addWidget(self.line_4)

        self.timestampLabel_target = QLabel(self.groupBox_2)
        self.timestampLabel_target.setObjectName(u"timestampLabel_target")
        self.timestampLabel_target.setStyleSheet(u"QLabel {\n"
"    font-size: 11px;\n"
"    color: #aaaaaa;\n"
"}")

        self.verticalLayout_4.addWidget(self.timestampLabel_target)


        self.verticalLayout_5.addWidget(self.groupBox_2)

        self.verticalSpacer = QSpacerItem(20, 325, QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Expanding)

        self.verticalLayout_5.addItem(self.verticalSpacer)


        self.horizontalLayout.addWidget(self.dataPanel)

        MainWindow.setCentralWidget(self.centralwidget)
        self.menubar = QMenuBar(MainWindow)
        self.menubar.setObjectName(u"menubar")
        self.menubar.setGeometry(QRect(0, 0, 1283, 33))
        self.menuFile = QMenu(self.menubar)
        self.menuFile.setObjectName(u"menuFile")
        self.menuView = QMenu(self.menubar)
        self.menuView.setObjectName(u"menuView")
        self.menuTools = QMenu(self.menubar)
        self.menuTools.setObjectName(u"menuTools")
        self.menuHelp = QMenu(self.menubar)
        self.menuHelp.setObjectName(u"menuHelp")
        MainWindow.setMenuBar(self.menubar)
        self.statusbar = QStatusBar(MainWindow)
        self.statusbar.setObjectName(u"statusbar")
        self.statusbar.setSizeGripEnabled(True)
        MainWindow.setStatusBar(self.statusbar)
        self.toolBar = QToolBar(MainWindow)
        self.toolBar.setObjectName(u"toolBar")
        self.toolBar.setMovable(False)
        self.toolBar.setIconSize(QSize(24, 24))
        MainWindow.addToolBar(Qt.ToolBarArea.TopToolBarArea, self.toolBar)

        self.menubar.addAction(self.menuFile.menuAction())
        self.menubar.addAction(self.menuView.menuAction())
        self.menubar.addAction(self.menuTools.menuAction())
        self.menubar.addAction(self.menuHelp.menuAction())
        self.menuFile.addAction(self.actionOpenDatabase)
        self.menuFile.addSeparator()
        self.menuFile.addAction(self.actionExportCSV)
        self.menuFile.addSeparator()
        self.menuFile.addAction(self.actionExit)
        self.menuView.addAction(self.actionToggleToolbar)
        self.menuView.addAction(self.actionToggleStatusBar)
        self.menuView.addSeparator()
        self.menuView.addAction(self.actionFullScreen)
        self.menuTools.addAction(self.actionSettings)
        self.menuTools.addSeparator()
        self.menuTools.addAction(self.actionAddPin)
        self.menuTools.addAction(self.actionManagePins)
        self.menuTools.addSeparator()
        self.menuTools.addAction(self.actionRefreshMap)
        self.menuHelp.addAction(self.actionAbout)
        self.menuHelp.addAction(self.actionDocumentation)
        self.toolBar.addAction(self.actionStart)
        self.toolBar.addAction(self.actionPause)
        self.toolBar.addAction(self.actionStop)
        self.toolBar.addSeparator()
        self.toolBar.addAction(self.actionRefresh)

        self.retranslateUi(MainWindow)
        self.actionToggleToolbar.toggled.connect(self.toolBar.setVisible)
        self.actionToggleStatusBar.toggled.connect(self.statusbar.setVisible)

        QMetaObject.connectSlotsByName(MainWindow)
    # setupUi

    def retranslateUi(self, MainWindow):
        MainWindow.setWindowTitle(QCoreApplication.translate("MainWindow", u"SINAPS Map Viewer", None))
        self.actionOpenDatabase.setText(QCoreApplication.translate("MainWindow", u"Open Database...", None))
#if QT_CONFIG(shortcut)
        self.actionOpenDatabase.setShortcut(QCoreApplication.translate("MainWindow", u"Ctrl+O", None))
#endif // QT_CONFIG(shortcut)
        self.actionExportCSV.setText(QCoreApplication.translate("MainWindow", u"Export CSV...", None))
#if QT_CONFIG(shortcut)
        self.actionExportCSV.setShortcut(QCoreApplication.translate("MainWindow", u"Ctrl+E", None))
#endif // QT_CONFIG(shortcut)
        self.actionExit.setText(QCoreApplication.translate("MainWindow", u"Exit", None))
#if QT_CONFIG(shortcut)
        self.actionExit.setShortcut(QCoreApplication.translate("MainWindow", u"Ctrl+Q", None))
#endif // QT_CONFIG(shortcut)
        self.actionToggleToolbar.setText(QCoreApplication.translate("MainWindow", u"Toolbar", None))
        self.actionToggleStatusBar.setText(QCoreApplication.translate("MainWindow", u"Status Bar", None))
        self.actionFullScreen.setText(QCoreApplication.translate("MainWindow", u"Full Screen", None))
#if QT_CONFIG(shortcut)
        self.actionFullScreen.setShortcut(QCoreApplication.translate("MainWindow", u"F11", None))
#endif // QT_CONFIG(shortcut)
        self.actionSettings.setText(QCoreApplication.translate("MainWindow", u"Settings...", None))
#if QT_CONFIG(shortcut)
        self.actionSettings.setShortcut(QCoreApplication.translate("MainWindow", u"Ctrl+,", None))
#endif // QT_CONFIG(shortcut)
        self.actionAddPin.setText(QCoreApplication.translate("MainWindow", u"Add Manual Pin", None))
#if QT_CONFIG(shortcut)
        self.actionAddPin.setShortcut(QCoreApplication.translate("MainWindow", u"Ctrl+P", None))
#endif // QT_CONFIG(shortcut)
        self.actionManagePins.setText(QCoreApplication.translate("MainWindow", u"Manage Pins...", None))
#if QT_CONFIG(shortcut)
        self.actionManagePins.setShortcut(QCoreApplication.translate("MainWindow", u"Ctrl+Shift+P", None))
#endif // QT_CONFIG(shortcut)
        self.actionRefreshMap.setText(QCoreApplication.translate("MainWindow", u"Refresh Map", None))
#if QT_CONFIG(shortcut)
        self.actionRefreshMap.setShortcut(QCoreApplication.translate("MainWindow", u"F5", None))
#endif // QT_CONFIG(shortcut)
        self.actionStart.setText(QCoreApplication.translate("MainWindow", u"Start", None))
#if QT_CONFIG(tooltip)
        self.actionStart.setToolTip(QCoreApplication.translate("MainWindow", u"Start monitoring database", None))
#endif // QT_CONFIG(tooltip)
        self.actionPause.setText(QCoreApplication.translate("MainWindow", u"Pause", None))
#if QT_CONFIG(tooltip)
        self.actionPause.setToolTip(QCoreApplication.translate("MainWindow", u"Pause monitoring", None))
#endif // QT_CONFIG(tooltip)
        self.actionStop.setText(QCoreApplication.translate("MainWindow", u"Stop", None))
#if QT_CONFIG(tooltip)
        self.actionStop.setToolTip(QCoreApplication.translate("MainWindow", u"Stop monitoring", None))
#endif // QT_CONFIG(tooltip)
        self.actionRefresh.setText(QCoreApplication.translate("MainWindow", u"Refresh", None))
#if QT_CONFIG(tooltip)
        self.actionRefresh.setToolTip(QCoreApplication.translate("MainWindow", u"Refresh map now", None))
#endif // QT_CONFIG(tooltip)
        self.actionAbout.setText(QCoreApplication.translate("MainWindow", u"About SINAPS", None))
        self.actionDocumentation.setText(QCoreApplication.translate("MainWindow", u"Documentation", None))
#if QT_CONFIG(shortcut)
        self.actionDocumentation.setShortcut(QCoreApplication.translate("MainWindow", u"F1", None))
#endif // QT_CONFIG(shortcut)
        self.groupBox.setTitle(QCoreApplication.translate("MainWindow", u"Vessel", None))
        self.vesselNameLabel.setText(QCoreApplication.translate("MainWindow", u"Vessel Name", None))
        self.attitudeHeader.setText(QCoreApplication.translate("MainWindow", u"AHRS", None))
        self.rollLabel.setText(QCoreApplication.translate("MainWindow", u"Roll: -", None))
        self.pitchLabel.setText(QCoreApplication.translate("MainWindow", u"Pitch: -", None))
        self.headingLabel.setText(QCoreApplication.translate("MainWindow", u"Heading: -", None))
        self.positionHeader.setText(QCoreApplication.translate("MainWindow", u"Position (GNSS)", None))
        self.latitudeLabel.setText(QCoreApplication.translate("MainWindow", u"Latitude: -", None))
        self.longitudeLabel.setText(QCoreApplication.translate("MainWindow", u"Longitude: -", None))
        self.altitudeLabel.setText(QCoreApplication.translate("MainWindow", u"Altitude: -", None))
        self.fixTypeLabel.setText(QCoreApplication.translate("MainWindow", u"Fix Type: -", None))
        self.timestampLabel.setText(QCoreApplication.translate("MainWindow", u"Last Update: -", None))
        self.groupBox_2.setTitle(QCoreApplication.translate("MainWindow", u"Targets", None))
        self.TargetNameLabel.setText(QCoreApplication.translate("MainWindow", u"Target Name", None))
        self.positionHeader_target.setText(QCoreApplication.translate("MainWindow", u"Geo Coord.", None))
        self.geoCoordLabel.setText(QCoreApplication.translate("MainWindow", u"Lat: -  Lon: -  Alt: -", None))
        self.latitudeLabel_2.setText(QCoreApplication.translate("MainWindow", u"Distance: -", None))
        self.altitudeLabel_2.setText(QCoreApplication.translate("MainWindow", u"Depth: -", None))
        self.xyzHeaderLabel.setText(QCoreApplication.translate("MainWindow", u"XYZ:", None))
        self.xyzLabel.setText(QCoreApplication.translate("MainWindow", u"X: -  Y: -  Z: -", None))
        self.nedHeaderLabel.setText(QCoreApplication.translate("MainWindow", u"NED:", None))
        self.nedLabel.setText(QCoreApplication.translate("MainWindow", u"N: -  E: -  D: -", None))
        self.signalHeaderLabel.setText(QCoreApplication.translate("MainWindow", u"Signal:", None))
        self.rssiLabel.setText(QCoreApplication.translate("MainWindow", u"RSSI: -", None))
        self.integrityLabel.setText(QCoreApplication.translate("MainWindow", u"Integrity: -", None))
        self.accuracyLabel.setText(QCoreApplication.translate("MainWindow", u"Accuracy: -", None))
        self.timestampLabel_target.setText(QCoreApplication.translate("MainWindow", u"Last Update: -", None))
        self.menuFile.setTitle(QCoreApplication.translate("MainWindow", u"File", None))
        self.menuView.setTitle(QCoreApplication.translate("MainWindow", u"View", None))
        self.menuTools.setTitle(QCoreApplication.translate("MainWindow", u"Tools", None))
        self.menuHelp.setTitle(QCoreApplication.translate("MainWindow", u"Help", None))
        self.toolBar.setWindowTitle(QCoreApplication.translate("MainWindow", u"Main Toolbar", None))
    # retranslateUi

