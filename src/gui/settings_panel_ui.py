# -*- coding: utf-8 -*-

################################################################################
## Form generated from reading UI file 'settings_panel.ui'
##
## Created by: Qt User Interface Compiler version 6.10.0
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
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QDoubleSpinBox, QFormLayout,
    QGroupBox, QHBoxLayout, QLabel, QLineEdit,
    QPushButton, QSizePolicy, QSpacerItem, QSpinBox,
    QVBoxLayout, QWidget)

class Ui_SettingsPanel(object):
    def setupUi(self, SettingsPanel):
        if not SettingsPanel.objectName():
            SettingsPanel.setObjectName(u"SettingsPanel")
        SettingsPanel.resize(380, 800)
        SettingsPanel.setMinimumSize(QSize(350, 600))
        self.mainLayout = QVBoxLayout(SettingsPanel)
        self.mainLayout.setSpacing(10)
        self.mainLayout.setObjectName(u"mainLayout")
        self.mainLayout.setContentsMargins(10, 10, 10, 10)
        self.groupBox_database = QGroupBox(SettingsPanel)
        self.groupBox_database.setObjectName(u"groupBox_database")
        font = QFont()
        font.setBold(True)
        self.groupBox_database.setFont(font)
        self.verticalLayout_database = QVBoxLayout(self.groupBox_database)
        self.verticalLayout_database.setObjectName(u"verticalLayout_database")
        self.horizontalLayout_db = QHBoxLayout()
        self.horizontalLayout_db.setObjectName(u"horizontalLayout_db")
        self.lineEdit_db_path = QLineEdit(self.groupBox_database)
        self.lineEdit_db_path.setObjectName(u"lineEdit_db_path")
        self.lineEdit_db_path.setMinimumSize(QSize(250, 0))
        self.lineEdit_db_path.setReadOnly(True)

        self.horizontalLayout_db.addWidget(self.lineEdit_db_path)

        self.btn_browse_db = QPushButton(self.groupBox_database)
        self.btn_browse_db.setObjectName(u"btn_browse_db")
        self.btn_browse_db.setMaximumSize(QSize(100, 16777215))

        self.horizontalLayout_db.addWidget(self.btn_browse_db)


        self.verticalLayout_database.addLayout(self.horizontalLayout_db)

        self.comboBox_recent_dbs = QComboBox(self.groupBox_database)
        self.comboBox_recent_dbs.setObjectName(u"comboBox_recent_dbs")

        self.verticalLayout_database.addWidget(self.comboBox_recent_dbs)


        self.mainLayout.addWidget(self.groupBox_database)

        self.groupBox_websocket = QGroupBox(SettingsPanel)
        self.groupBox_websocket.setObjectName(u"groupBox_websocket")
        self.groupBox_websocket.setFont(font)
        self.formLayout_websocket = QFormLayout(self.groupBox_websocket)
        self.formLayout_websocket.setObjectName(u"formLayout_websocket")
        self.formLayout_websocket.setHorizontalSpacing(10)
        self.formLayout_websocket.setVerticalSpacing(8)
        self.label_ws_uri = QLabel(self.groupBox_websocket)
        self.label_ws_uri.setObjectName(u"label_ws_uri")

        self.formLayout_websocket.setWidget(0, QFormLayout.ItemRole.LabelRole, self.label_ws_uri)

        self.lineEdit_ws_uri = QLineEdit(self.groupBox_websocket)
        self.lineEdit_ws_uri.setObjectName(u"lineEdit_ws_uri")

        self.formLayout_websocket.setWidget(0, QFormLayout.ItemRole.FieldRole, self.lineEdit_ws_uri)


        self.mainLayout.addWidget(self.groupBox_websocket)

        self.groupBox_csv_export = QGroupBox(SettingsPanel)
        self.groupBox_csv_export.setObjectName(u"groupBox_csv_export")
        self.groupBox_csv_export.setFont(font)
        self.groupBox_csv_export.setEnabled(False)
        self.formLayout_csv = QFormLayout(self.groupBox_csv_export)
        self.formLayout_csv.setObjectName(u"formLayout_csv")
        self.label_csv_placeholder = QLabel(self.groupBox_csv_export)
        self.label_csv_placeholder.setObjectName(u"label_csv_placeholder")
        self.label_csv_placeholder.setStyleSheet(u"color: #FFA500; font-style: italic;")

        self.formLayout_csv.setWidget(0, QFormLayout.ItemRole.LabelRole, self.label_csv_placeholder)


        self.mainLayout.addWidget(self.groupBox_csv_export)

        self.groupBox_display = QGroupBox(SettingsPanel)
        self.groupBox_display.setObjectName(u"groupBox_display")
        self.groupBox_display.setFont(font)
        self.formLayout_display = QFormLayout(self.groupBox_display)
        self.formLayout_display.setObjectName(u"formLayout_display")
        self.formLayout_display.setHorizontalSpacing(10)
        self.formLayout_display.setVerticalSpacing(8)
        self.label_data_font_size = QLabel(self.groupBox_display)
        self.label_data_font_size.setObjectName(u"label_data_font_size")

        self.formLayout_display.setWidget(0, QFormLayout.ItemRole.LabelRole, self.label_data_font_size)

        self.spinBox_data_font_size = QSpinBox(self.groupBox_display)
        self.spinBox_data_font_size.setObjectName(u"spinBox_data_font_size")
        self.spinBox_data_font_size.setMinimum(8)
        self.spinBox_data_font_size.setMaximum(20)
        self.spinBox_data_font_size.setValue(12)

        self.formLayout_display.setWidget(0, QFormLayout.ItemRole.FieldRole, self.spinBox_data_font_size)

        self.label_max_vessel = QLabel(self.groupBox_display)
        self.label_max_vessel.setObjectName(u"label_max_vessel")

        self.formLayout_display.setWidget(1, QFormLayout.ItemRole.LabelRole, self.label_max_vessel)

        self.spinBox_max_vessel = QSpinBox(self.groupBox_display)
        self.spinBox_max_vessel.setObjectName(u"spinBox_max_vessel")
        self.spinBox_max_vessel.setMinimum(10)
        self.spinBox_max_vessel.setMaximum(10000)
        self.spinBox_max_vessel.setValue(50)

        self.formLayout_display.setWidget(1, QFormLayout.ItemRole.FieldRole, self.spinBox_max_vessel)

        self.label_max_drone = QLabel(self.groupBox_display)
        self.label_max_drone.setObjectName(u"label_max_drone")

        self.formLayout_display.setWidget(2, QFormLayout.ItemRole.LabelRole, self.label_max_drone)

        self.spinBox_max_drone = QSpinBox(self.groupBox_display)
        self.spinBox_max_drone.setObjectName(u"spinBox_max_drone")
        self.spinBox_max_drone.setMinimum(10)
        self.spinBox_max_drone.setMaximum(10000)
        self.spinBox_max_drone.setValue(50)

        self.formLayout_display.setWidget(2, QFormLayout.ItemRole.FieldRole, self.spinBox_max_drone)

        self.label_drone_trail_style = QLabel(self.groupBox_display)
        self.label_drone_trail_style.setObjectName(u"label_drone_trail_style")

        self.formLayout_display.setWidget(3, QFormLayout.ItemRole.LabelRole, self.label_drone_trail_style)

        self.comboBox_drone_trail_style = QComboBox(self.groupBox_display)
        self.comboBox_drone_trail_style.addItem("")
        self.comboBox_drone_trail_style.addItem("")
        self.comboBox_drone_trail_style.addItem("")
        self.comboBox_drone_trail_style.setObjectName(u"comboBox_drone_trail_style")

        self.formLayout_display.setWidget(3, QFormLayout.ItemRole.FieldRole, self.comboBox_drone_trail_style)


        self.mainLayout.addWidget(self.groupBox_display)

        self.groupBox_update = QGroupBox(SettingsPanel)
        self.groupBox_update.setObjectName(u"groupBox_update")
        self.groupBox_update.setFont(font)
        self.formLayout_update = QFormLayout(self.groupBox_update)
        self.formLayout_update.setObjectName(u"formLayout_update")
        self.label_refresh_interval = QLabel(self.groupBox_update)
        self.label_refresh_interval.setObjectName(u"label_refresh_interval")

        self.formLayout_update.setWidget(0, QFormLayout.ItemRole.LabelRole, self.label_refresh_interval)

        self.spinBox_refresh_interval = QSpinBox(self.groupBox_update)
        self.spinBox_refresh_interval.setObjectName(u"spinBox_refresh_interval")
        self.spinBox_refresh_interval.setMinimum(1)
        self.spinBox_refresh_interval.setMaximum(300)
        self.spinBox_refresh_interval.setValue(5)

        self.formLayout_update.setWidget(0, QFormLayout.ItemRole.FieldRole, self.spinBox_refresh_interval)


        self.mainLayout.addWidget(self.groupBox_update)

        self.groupBox_playback = QGroupBox(SettingsPanel)
        self.groupBox_playback.setObjectName(u"groupBox_playback")
        self.groupBox_playback.setFont(font)
        self.formLayout_playback = QFormLayout(self.groupBox_playback)
        self.formLayout_playback.setObjectName(u"formLayout_playback")
        self.label_playback_mode = QLabel(self.groupBox_playback)
        self.label_playback_mode.setObjectName(u"label_playback_mode")

        self.formLayout_playback.setWidget(0, QFormLayout.ItemRole.LabelRole, self.label_playback_mode)

        self.comboBox_playback_mode = QComboBox(self.groupBox_playback)
        self.comboBox_playback_mode.addItem("")
        self.comboBox_playback_mode.addItem("")
        self.comboBox_playback_mode.setObjectName(u"comboBox_playback_mode")

        self.formLayout_playback.setWidget(0, QFormLayout.ItemRole.FieldRole, self.comboBox_playback_mode)

        self.label_replay_speed = QLabel(self.groupBox_playback)
        self.label_replay_speed.setObjectName(u"label_replay_speed")

        self.formLayout_playback.setWidget(1, QFormLayout.ItemRole.LabelRole, self.label_replay_speed)

        self.doubleSpinBox_replay_speed = QDoubleSpinBox(self.groupBox_playback)
        self.doubleSpinBox_replay_speed.setObjectName(u"doubleSpinBox_replay_speed")
        self.doubleSpinBox_replay_speed.setMinimum(0.100000000000000)
        self.doubleSpinBox_replay_speed.setMaximum(100.000000000000000)
        self.doubleSpinBox_replay_speed.setValue(5.000000000000000)

        self.formLayout_playback.setWidget(1, QFormLayout.ItemRole.FieldRole, self.doubleSpinBox_replay_speed)


        self.mainLayout.addWidget(self.groupBox_playback)

        self.groupBox_mqtt = QGroupBox(SettingsPanel)
        self.groupBox_mqtt.setObjectName(u"groupBox_mqtt")
        self.groupBox_mqtt.setFont(font)
        self.formLayout_mqtt = QFormLayout(self.groupBox_mqtt)
        self.formLayout_mqtt.setObjectName(u"formLayout_mqtt")
        self.formLayout_mqtt.setHorizontalSpacing(10)
        self.formLayout_mqtt.setVerticalSpacing(8)

        self.checkBox_mqtt_enabled = QCheckBox(self.groupBox_mqtt)
        self.checkBox_mqtt_enabled.setObjectName(u"checkBox_mqtt_enabled")
        self.formLayout_mqtt.setWidget(0, QFormLayout.ItemRole.LabelRole, self.checkBox_mqtt_enabled)

        self.label_mqtt_host = QLabel(self.groupBox_mqtt)
        self.label_mqtt_host.setObjectName(u"label_mqtt_host")
        self.formLayout_mqtt.setWidget(1, QFormLayout.ItemRole.LabelRole, self.label_mqtt_host)

        self.lineEdit_mqtt_host = QLineEdit(self.groupBox_mqtt)
        self.lineEdit_mqtt_host.setObjectName(u"lineEdit_mqtt_host")
        self.formLayout_mqtt.setWidget(1, QFormLayout.ItemRole.FieldRole, self.lineEdit_mqtt_host)

        self.label_mqtt_port = QLabel(self.groupBox_mqtt)
        self.label_mqtt_port.setObjectName(u"label_mqtt_port")
        self.formLayout_mqtt.setWidget(2, QFormLayout.ItemRole.LabelRole, self.label_mqtt_port)

        self.spinBox_mqtt_port = QSpinBox(self.groupBox_mqtt)
        self.spinBox_mqtt_port.setObjectName(u"spinBox_mqtt_port")
        self.spinBox_mqtt_port.setMinimum(1)
        self.spinBox_mqtt_port.setMaximum(65535)
        self.spinBox_mqtt_port.setValue(1883)
        self.formLayout_mqtt.setWidget(2, QFormLayout.ItemRole.FieldRole, self.spinBox_mqtt_port)

        self.checkBox_mqtt_use_ins = QCheckBox(self.groupBox_mqtt)
        self.checkBox_mqtt_use_ins.setObjectName(u"checkBox_mqtt_use_ins")
        self.formLayout_mqtt.setWidget(3, QFormLayout.ItemRole.LabelRole, self.checkBox_mqtt_use_ins)

        self.mainLayout.addWidget(self.groupBox_mqtt)

        # ── STDBIN / surveydriver ─────────────────────────────────────────────
        self.groupBox_stdbin = QGroupBox(SettingsPanel)
        self.groupBox_stdbin.setObjectName(u"groupBox_stdbin")
        self.groupBox_stdbin.setFont(font)
        self.formLayout_stdbin = QFormLayout(self.groupBox_stdbin)
        self.formLayout_stdbin.setObjectName(u"formLayout_stdbin")
        self.formLayout_stdbin.setHorizontalSpacing(10)
        self.formLayout_stdbin.setVerticalSpacing(8)

        self.label_stdbin_ipc_port = QLabel(self.groupBox_stdbin)
        self.label_stdbin_ipc_port.setObjectName(u"label_stdbin_ipc_port")
        self.formLayout_stdbin.setWidget(0, QFormLayout.ItemRole.LabelRole, self.label_stdbin_ipc_port)

        self.spinBox_stdbin_ipc_port = QSpinBox(self.groupBox_stdbin)
        self.spinBox_stdbin_ipc_port.setObjectName(u"spinBox_stdbin_ipc_port")
        self.spinBox_stdbin_ipc_port.setMinimum(1024)
        self.spinBox_stdbin_ipc_port.setMaximum(65535)
        self.spinBox_stdbin_ipc_port.setValue(9876)
        self.formLayout_stdbin.setWidget(0, QFormLayout.ItemRole.FieldRole, self.spinBox_stdbin_ipc_port)

        self.label_stdbin_phins_ip = QLabel(self.groupBox_stdbin)
        self.label_stdbin_phins_ip.setObjectName(u"label_stdbin_phins_ip")
        self.formLayout_stdbin.setWidget(1, QFormLayout.ItemRole.LabelRole, self.label_stdbin_phins_ip)

        self.lineEdit_stdbin_phins_ip = QLineEdit(self.groupBox_stdbin)
        self.lineEdit_stdbin_phins_ip.setObjectName(u"lineEdit_stdbin_phins_ip")
        self.formLayout_stdbin.setWidget(1, QFormLayout.ItemRole.FieldRole, self.lineEdit_stdbin_phins_ip)

        self.label_stdbin_phins_port = QLabel(self.groupBox_stdbin)
        self.label_stdbin_phins_port.setObjectName(u"label_stdbin_phins_port")
        self.formLayout_stdbin.setWidget(2, QFormLayout.ItemRole.LabelRole, self.label_stdbin_phins_port)

        self.spinBox_stdbin_phins_port = QSpinBox(self.groupBox_stdbin)
        self.spinBox_stdbin_phins_port.setObjectName(u"spinBox_stdbin_phins_port")
        self.spinBox_stdbin_phins_port.setMinimum(1024)
        self.spinBox_stdbin_phins_port.setMaximum(65535)
        self.spinBox_stdbin_phins_port.setValue(1886)
        self.formLayout_stdbin.setWidget(2, QFormLayout.ItemRole.FieldRole, self.spinBox_stdbin_phins_port)

        self.label_surveydriver_console = QLabel(self.groupBox_stdbin)
        self.label_surveydriver_console.setObjectName(u"label_surveydriver_console")
        self.formLayout_stdbin.setWidget(3, QFormLayout.ItemRole.LabelRole, self.label_surveydriver_console)

        self.checkBox_surveydriver_console = QCheckBox(self.groupBox_stdbin)
        self.checkBox_surveydriver_console.setObjectName(u"checkBox_surveydriver_console")
        self.checkBox_surveydriver_console.setChecked(True)
        self.formLayout_stdbin.setWidget(3, QFormLayout.ItemRole.FieldRole, self.checkBox_surveydriver_console)

        self.mainLayout.addWidget(self.groupBox_stdbin)

        self.verticalSpacer = QSpacerItem(20, 40, QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Expanding)

        self.mainLayout.addItem(self.verticalSpacer)

        self.retranslateUi(SettingsPanel)


        QMetaObject.connectSlotsByName(SettingsPanel)
    # setupUi

    def retranslateUi(self, SettingsPanel):
        SettingsPanel.setWindowTitle(QCoreApplication.translate("SettingsPanel", u"Settings Panel", None))
        self.groupBox_database.setTitle(QCoreApplication.translate("SettingsPanel", u" Database Sorgente", None))
        self.lineEdit_db_path.setPlaceholderText(QCoreApplication.translate("SettingsPanel", u"Seleziona file database .db...", None))
        self.btn_browse_db.setText(QCoreApplication.translate("SettingsPanel", u" Browse...", None))
#if QT_CONFIG(tooltip)
        self.comboBox_recent_dbs.setToolTip(QCoreApplication.translate("SettingsPanel", u"Seleziona da database usati di recente", None))
#endif // QT_CONFIG(tooltip)
        self.comboBox_recent_dbs.setPlaceholderText(QCoreApplication.translate("SettingsPanel", u"Database recenti...", None))
        self.groupBox_websocket.setTitle(QCoreApplication.translate("SettingsPanel", u" Connessione WebSocket", None))
        self.label_ws_uri.setText(QCoreApplication.translate("SettingsPanel", u"URI WebSocket:", None))
        self.lineEdit_ws_uri.setText(QCoreApplication.translate("SettingsPanel", u"ws://localhost:10005/", None))
        self.lineEdit_ws_uri.setPlaceholderText(QCoreApplication.translate("SettingsPanel", u"ws://hostname:port/", None))
#if QT_CONFIG(tooltip)
        self.lineEdit_ws_uri.setToolTip(QCoreApplication.translate("SettingsPanel", u"URI del server WebSocket SINAPS per modalit\u00e0 Live", None))
#endif // QT_CONFIG(tooltip)
        self.groupBox_csv_export.setTitle(QCoreApplication.translate("SettingsPanel", u" Esportazione CSV", None))
        self.label_csv_placeholder.setText(QCoreApplication.translate("SettingsPanel", u"TODO: Implementare esportazione CSV", None))
        self.groupBox_display.setTitle(QCoreApplication.translate("SettingsPanel", u"\ufe0f Visualizzazione", None))
        self.label_data_font_size.setText(QCoreApplication.translate("SettingsPanel", u"Dimensione font dati:", None))
        self.spinBox_data_font_size.setSuffix(QCoreApplication.translate("SettingsPanel", u" px", None))
#if QT_CONFIG(tooltip)
        self.spinBox_data_font_size.setToolTip(QCoreApplication.translate("SettingsPanel", u"Dimensione del font per i dati dei sensori (Latitude, Roll, ecc.)", None))
#endif // QT_CONFIG(tooltip)
        self.label_max_vessel.setText(QCoreApplication.translate("SettingsPanel", u"Max punti vessel:", None))
        self.spinBox_max_vessel.setSuffix(QCoreApplication.translate("SettingsPanel", u" punti", None))
#if QT_CONFIG(tooltip)
        self.spinBox_max_vessel.setToolTip(QCoreApplication.translate("SettingsPanel", u"Numero massimo di posizioni vessel da visualizzare", None))
#endif // QT_CONFIG(tooltip)
        self.label_max_drone.setText(QCoreApplication.translate("SettingsPanel", u"Max punti drone:", None))
        self.spinBox_max_drone.setSuffix(QCoreApplication.translate("SettingsPanel", u" punti", None))
        self.label_drone_trail_style.setText(QCoreApplication.translate("SettingsPanel", u"Stile traiettoria drone:", None))
        self.comboBox_drone_trail_style.setItemText(0, QCoreApplication.translate("SettingsPanel", u"Punti", None))
        self.comboBox_drone_trail_style.setItemText(1, QCoreApplication.translate("SettingsPanel", u"Linea", None))
        self.comboBox_drone_trail_style.setItemText(2, QCoreApplication.translate("SettingsPanel", u"Entrambi", None))
#if QT_CONFIG(tooltip)
        self.comboBox_drone_trail_style.setToolTip(QCoreApplication.translate("SettingsPanel", u"Stile di visualizzazione della traiettoria del drone sulla mappa", None))
#endif // QT_CONFIG(tooltip)
        self.groupBox_update.setTitle(QCoreApplication.translate("SettingsPanel", u" Aggiornamento Dati", None))
        self.label_refresh_interval.setText(QCoreApplication.translate("SettingsPanel", u"Intervallo aggiornamento:", None))
        self.spinBox_refresh_interval.setSuffix(QCoreApplication.translate("SettingsPanel", u" secondi", None))
        self.groupBox_playback.setTitle(QCoreApplication.translate("SettingsPanel", u"Modalit\u00e0 Playback", None))
        self.label_playback_mode.setText(QCoreApplication.translate("SettingsPanel", u"Modalit\u00e0:", None))
        self.comboBox_playback_mode.setItemText(0, QCoreApplication.translate("SettingsPanel", u"Live (tempo reale)", None))
        self.comboBox_playback_mode.setItemText(1, QCoreApplication.translate("SettingsPanel", u"Replay (rivedi dati storici)", None))

        self.label_replay_speed.setText(QCoreApplication.translate("SettingsPanel", u"Velocit\u00e0 replay:", None))
        self.doubleSpinBox_replay_speed.setSuffix(QCoreApplication.translate("SettingsPanel", u"x", None))
#if QT_CONFIG(tooltip)
        self.doubleSpinBox_replay_speed.setToolTip(QCoreApplication.translate("SettingsPanel", u"Velocit\u00e0 di riproduzione (1.0 = tempo reale, 5.0 = 5x pi\u00f9 veloce)", None))
#endif // QT_CONFIG(tooltip)
        self.groupBox_mqtt.setTitle(QCoreApplication.translate("SettingsPanel", u" Connessione MQTT (sensori ausiliari)", None))
        self.checkBox_mqtt_enabled.setText(QCoreApplication.translate("SettingsPanel", u"Abilita MQTT", None))
        self.label_mqtt_host.setText(QCoreApplication.translate("SettingsPanel", u"Host:", None))
        self.lineEdit_mqtt_host.setPlaceholderText(QCoreApplication.translate("SettingsPanel", u"192.168.29.111", None))
        self.label_mqtt_port.setText(QCoreApplication.translate("SettingsPanel", u"Porta:", None))
        self.checkBox_mqtt_use_ins.setText(QCoreApplication.translate("SettingsPanel", u"Modalità DEAD RECKONING (usa STDBIN)", None))
        self.groupBox_stdbin.setTitle(QCoreApplication.translate("SettingsPanel", u" Phins Compact C3 — Output B (STDBIN)", None))
        self.label_stdbin_ipc_port.setText(QCoreApplication.translate("SettingsPanel", u"Porta IPC (navigator):", None))
        self.label_stdbin_phins_ip.setText(QCoreApplication.translate("SettingsPanel", u"IP Phins Output B:", None))
        self.lineEdit_stdbin_phins_ip.setPlaceholderText(QCoreApplication.translate("SettingsPanel", u"192.168.36.235", None))
        self.label_stdbin_phins_port.setText(QCoreApplication.translate("SettingsPanel", u"Porta STDBIN Output B:", None))
        self.label_surveydriver_console.setText(QCoreApplication.translate("SettingsPanel", u"Console surveydriver:", None))
        self.checkBox_surveydriver_console.setText(QCoreApplication.translate("SettingsPanel", u"Mostra finestra console (debug)", None))
    # retranslateUi

