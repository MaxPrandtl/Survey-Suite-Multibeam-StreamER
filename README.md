# USBL GUI — Navigatore per Survey Marini

Sistema di navigazione e visualizzazione in tempo reale per operazioni di survey marino con ROV subacqueo (Blucy), sviluppato in Python con PySide6 e mappa interattiva Leaflet.

![Version](https://img.shields.io/badge/version-2.2.0-blue)
![Python](https://img.shields.io/badge/python-3.10+-green)
![License](https://img.shields.io/badge/license-MIT-orange)

---

## Funzionalità implementate

**Navigazione real-time**
- Posizione vessel e drone su mappa Leaflet interattiva
- Heading drone con visualizzazione direzionale
- Traccia storica del percorso (trail vessel e drone)
- Due modalità operative: USBL (via SiNAPS) e INS/ibrida (via MQTT)

**Overlay batimetrico**
- Caricamento di **più ortomosaici GeoTIFF** contemporaneamente (un server tile Flask per layer)
- Pannello dock laterale con opacità e visibilità indipendenti per ciascun layer
- Range colori ancorato a 0 (superficie) con rilevamento automatico convenzione profondità
- Barra delle profondità permanente (top-right) con gradiente jet

**Layer GIS**
- Importazione shapefile (polilinee) con conversione automatica in GeoJSON
- Renderer Canvas per performance su dataset densi (es. isoipse)
- Label visibili solo da zoom ≥ 15
- Filtro interattivo per escludere isoipse terrestri (ELEV > 0)

**Pin e waypoint**
- Pin manuali con drag & drop sulla mappa
- Icone e colori personalizzabili
- Salvataggio persistente su file JSON
- Context menu tasto destro (aggiungi, modifica, elimina)

---

## Stack tecnologico

| Componente | Tecnologia |
|---|---|
| GUI | PySide6 (Qt6) |
| Mappa | Leaflet.js in QWebEngineView |
| Bridge Python↔JS | QWebChannel |
| Tile server ortomosaico | Flask + rasterio |
| Lettura shapefile | pyshp |
| Dati USBL | SiNAPS (SQLite / WebSocket) |
| Dati INS (nav primario) | surveydriver C++ → STDBIN V3 → IPC UDP |
| Dati INS (sensori ausiliari) | MQTT paho-mqtt (pa200, miniSVS, miniCT) |
| Multibeam | surveydriver C++ → BTH0/TPX0/STH0/AID0/SNI0/WCD0 |
| Registrazione missione | surveydriver C++ → HDF5 + raw file → ControlChannel UDP :9880 |
| Sensori MQTT in HDF5 | surveydriver C++ client MQTT (pa200, miniSVS, miniCT) → /sensors HDF5 |
| DTM live | surveydriver DtmAccumulator → GeoTIFF ogni 5s → Flask tile server → Leaflet overlay |
| Display real-time sonar | PyQtGraph: PingFanWindow (BTH0), SidescanWindow (TPX0), AcousticImageWindow (AID0) |

---

## Modalità operative

### Modalità USBL
Posizione drone e vessel fornite da **SiNAPS** tramite database SQLite.
Il drone heading proviene dalla telemetria MQTT.

### Modalità DEAD RECKONING (INS)
- Vessel: da SiNAPS
- Drone (posizione + heading + roll/pitch/DVL): da **surveydriver** via STDBIN V3 (Phins C3 Output B, UDP :1886)
- Distanza vessel↔drone: Haversine calcolata in Python
- Sensori ausiliari (altimetro, sound speed, temperatura): via MQTT (`pa200/range`, `miniSVS/*`, `miniCT/*`)

La modalità si configura in Impostazioni → Connessione MQTT → *Modalità DEAD RECKONING (usa STDBIN)*.

---

## Installazione

### Windows (con Virtual Environment)

```batch
# Setup automatico
setup_venv.bat
```

### Manuale

```bash
python -m venv venv
venv\Scripts\activate      # Windows
pip install -r requirements.txt
```

### Avvio

```batch
run.bat
```

oppure con venv attivo:

```bash
python main.py
```

---

## Struttura del progetto

```
USBL GUI/
├── src/
│   ├── gui/
│   │   ├── main_window.py          # Finestra principale + barra missione
│   │   ├── map_viewer.py           # Wrapper QWebEngineView
│   │   ├── ping_fan_window.py      # Finestra PyQtGraph profilo beam BTH0 (20 Hz)
│   │   ├── sidescan_window.py      # Finestra PyQtGraph waterfall TruePix (10 Hz)
│   │   ├── acoustic_window.py      # Finestra PyQtGraph B-scan AID0 (10 Hz)
│   │   ├── pins_manager_dialog.py  # Gestione pin + import shapefile
│   │   ├── ortho_panel.py          # Pannello dock ortomosaici multipli (opacità/visibilità)
│   │   └── settings_dialog.py      # Configurazione app
│   ├── map/
│   │   ├── map_bridge.py           # Bridge QWebChannel Python↔JS
│   │   ├── leaflet_map_template.py # Template HTML/JS mappa Leaflet
│   │   └── geotiff_tile_server.py  # Server tile Flask per GeoTIFF
│   └── data/
│       ├── stdbin_ipc_worker.py    # Riceve NavSummary da surveydriver :9876
│       ├── bathy_ipc_worker.py     # Riceve BathySummary da surveydriver :9877
│       ├── truepix_ipc_worker.py   # Riceve TruePixRow da surveydriver :9878
│       ├── acoustic_ipc_worker.py  # Riceve AcousticImg da surveydriver :9879
│       ├── recording_controller.py # Invia START/PAUSE/STOP/PAUSE_DTM/RESUME_DTM a surveydriver :9880
│       ├── dtm_ipc_worker.py       # Riceve notifiche DTM da surveydriver :9881 → aggiorna overlay
│       ├── mqtt_worker.py          # Client MQTT (pa200, miniSVS, miniCT) per pannello UI
│       └── pins_manager.py         # Gestione persistenza pin
│   └── processing/                 # Processing Suite 3D (processo separato, Qimera-like)
│       ├── app.py                  # Entry point suite (DETACHED_PROCESS)
│       ├── suite_window.py         # Finestra 5 tab + ProcessingState condiviso
│       ├── processed_store.py      # Progetto soundings su disco (.proc.h5) — Writer/Reader
│       └── views/                  # tab_mission / tab_config / tab_pointcloud / tab_grid / tab_export
├── surveydriver/                   # Processo C++ separato (multibeam + registrazione)
│   ├── src/
│   │   ├── main.cpp                # Entry point + gestione sessione recording
│   │   ├── stdbin_parser.*         # Parser STDBIN V3 completo (Phins C3)
│   │   ├── r2sonic_receiver.*      # Thread UDP per tipo (BTH0/TPX0/STH0/AID0/SNI0/WCD0)
│   │   ├── bth0_parser.*           # Decoder BTH0 (1024 beam depths + angles, UHD mode)
│   │   ├── sth0_parser.*           # Decoder STH0 Head Status (~1 Hz)
│   │   ├── truepix_assembler.*     # Riassembla frammenti TPX0 → TpxPing
│   │   ├── acoustic_assembler.*    # Riassembla frammenti AID0 → AidPing
│   │   ├── bathy_ipc_server.*      # BathySummary IPC → Python :9877 (20 Hz)
│   │   ├── truepix_ipc_server.*    # TruePixRow IPC → Python :9878 (10 Hz)
│   │   ├── acoustic_ipc_server.*   # AcousticImg IPC → Python :9879 (10 Hz)
│   │   ├── hdf5_writer.*           # Append chunked HDF5 (nav + bathy + truepix + acoustic + sensors)
│   │   ├── raw_writer.*            # Dump UDP grezzo [ts][port][len][payload]
│   │   ├── control_channel.*       # Listener UDP :9880 START/PAUSE/RESUME/STOP/PAUSE_DTM/RESUME_DTM
│   │   ├── dtm_accumulator.*       # Accumulo BathySummary → griglia numpy → GeoTIFF ogni 5s
│   │   └── mqtt_sensor_receiver.*  # Client MQTT v3.1.1 WinSock2 → pa200/miniSVS/miniCT
│   └── CMakeLists.txt
├── config/                         # Configurazione JSON (config_example.json)
├── main.py                         # Entry point Python
└── requirements.txt
```

---

## Branch

| Branch | Scopo |
|---|---|
| `main` | Versione stabile, testata sul campo |
| `develop` | Sviluppo nuove feature |

---

## Roadmap

### Completato (v1.0 – v1.8)
- [x] Mappa Leaflet real-time con vessel + drone
- [x] Heading drone con visualizzazione direzionale
- [x] Modalità USBL (SiNAPS) e DEAD RECKONING (STDBIN)
- [x] Overlay ortomosaico GeoTIFF con server tile Flask locale
- [x] Barra delle profondità con gradiente colori
- [x] Import shapefile GIS con renderer Canvas + filtro isoipse terrestri
- [x] Pin manuali con drag & drop, persistenza JSON, context menu mappa
- [x] **surveydriver C++** (v1.1): parser STDBIN V3 completo, NavSummary IPC UDP ~50 Hz
- [x] **Pannello adattivo** (v1.1): badge ● USBL / ● DEAD RECKONING, sezione Vessel + Blucy switching
- [x] **MQTTWorker slim** (v1.1): sensori ausiliari pa200/miniSVS/miniCT, sample-and-hold
- [x] **surveydriver multibeam BTH0** (v1.2): BTH0 parser, BathySummary IPC :9877 a 20 Hz
- [x] **Recording backend** (v1.2): raw_writer + hdf5_writer + ControlChannel; REC/PAUSA/STOP dalla barra missione
- [x] **HDF5 missione** (v1.2): /navigation + /bathymetry chunked (vcpkg HDF5), gestione multi-part
- [x] **PingFanWindow** (v1.2): finestra PyQtGraph floating, profilo beam depths a 20 Hz
- [x] **Fix BTH0 UHD mode** (v1.3): BTH0_MAX_BEAMS 256→1024 (R2Sonic BS_UltraHighDensity, serial 300227)
- [x] **surveydriver architettura completa** (v1.3): assembler TPX0/AID0, parser STH0, IPC server :9878/:9879; HDF5 gruppi /truepix /acoustic_image /head_status
- [x] **SidescanWindow** (v1.4): waterfall TruePix 400 righe, log-compression, grayscale BlackWhite, 10 Hz
- [x] **AcousticImageWindow** (v1.4): B-scan AID0, colormap Blue-Yellow, 10 Hz
- [x] **TruePixIPCWorker / AcousticIPCWorker** (v1.4): QThread UDP workers per TPX0/AID0; pulsanti toolbar Sidescan e Acoustic
- [x] **Fix TPX_IPC_MAX_SAMPLES 512→4096** (v1.5): root cause SidescanWindow nero; R2Sonic usa 4032 samples/side, segnale stava tutto nei bin 512–4032
- [x] **SidescanWindow display** (v1.5): contrasto 1–20, scroll direzione corretta (ping più recente in alto, come TruePix Monitor)
- [x] **Layout main window** (v1.5): pannello dati a tutta altezza; toolbar solo sull'area mappa; finestre floating si chiudono con la main window; sizing adattivo a schermo
- [x] **Trail navigazione unbounded** (v1.6): storia illimitata vessel+drone; delta sends via QWebChannel (O(1)/tick); JSON mode delta/full/clear; pulsanti Leaflet "✕ Vessel" + "✕ Blucy"; stile default "line" (configurabile in Settings)
- [x] **Trail appearance e marker color** (v1.7): spessore linea, raggio punto, opacità, colore marker drone/vessel; persistenza in Settings
- [x] **DTM live su mappa** (v1.8): DtmAccumulator C++ accumula BathySummary + nav → griglia numpy → GeoTIFF ogni 5s → Flask tile server → overlay Leaflet aggiornato in tempo reale; leva braccio configurabile per georeferenziazione corretta
- [x] **DTM session management** (v1.8): nuova sessione / aggiungi a esistente / elimina; selettore sessioni nella barra missione; sessione attiva visualizzata su mappa
- [x] **DTM pausa/riprendi** (v1.8): bottone toggle ⏸/▶ nella barra DTM; comandi PAUSE_DTM/RESUME_DTM via ControlChannel; griglia preservata durante la pausa
- [x] **MQTT sensor logging in HDF5** (v1.8): surveydriver acquisisce pa200/range, miniSVS/soundSpeed, miniSVS/pressure, miniCT/temperature, miniCT/conductivity; client MQTT v3.1.1 minimale (WinSock2, zero dipendenze esterne); dual timestamp (laptop + drone clock) per sync con BTH0; dataset /sensors HDF5 + raw file porta 9882
- [x] **Auto-launch surveydriver** (v1.8): navigator lancia surveydriver.exe automaticamente all'avvio; passa `--mqtt-host` dalle impostazioni se MQTT abilitato; opzione "Mostra console (debug)" in Settings; processo terminato alla chiusura del navigator

### Processing Suite 3D (v2.0 – v2.2)
- [x] Processo separato a 5 tab (Missione / Config / Point Cloud / Griglia / Export), PyQtGraph OpenGL
- [x] Georeferenziazione: lever arm completo (heading+pitch+roll), riferimento verticale MSL via altitude
- [x] Caricamento **multi-file** (parti da auto-split, anche giornate diverse) concatenate come unica missione
- [x] Gridding: risoluzione, metodo (media/mediana/min/max), riempimento buchi, filtro outlier MAD; **fix precisione float64**
- [x] Visualizzazione: legenda profondità, **scale bar di zoom**, griglia metrica 10 m, shading superficie opzionale
- [x] surveydriver: **auto-split** per dimensione, water column su file/thread dedicato isolato, 3 dataset nav aggiuntivi (counter, validity_time, altitude_ref)
- [x] **Progetto analizzato su disco** (v2.2): i soundings georeferenziati vengono salvati in un **progetto statico `.proc.h5`** (stile Qimera) invece di stare in RAM → nessun MemoryError su dataset da centinaia di milioni di punti (es. due giornate ~507 M soundings). Georef in streaming su disco; grid / point cloud / export rileggono il file a blocchi. Coordinate float64, datum MSL, sidecar `.json` con config + file sorgente. Gridding: mean/min/max in singola passata streaming, median a bande di latitudine (RAM limitata)
- [x] **Riapertura progetto** (v2.2): un `.proc.h5` già analizzato è **autosufficiente** (soundings + traiettoria + config/sorgenti incorporati) e si riapre direttamente, senza ricaricare gli HDF5 né rifare la georeferenziazione
- [x] **Pesatura per angolo di beam** (v2.2): media pesata nel gridding con `w = cos(θ)^p` — i beam esterni (grazing angle, rumorosi) pesano meno e il nadir domina, per una superficie più liscia (approccio ispirato a CUBE); canale `beam_angle` per-sounding salvato nel progetto
- [x] **Ortomosaici multipli** (v2.2, Navigator): più GeoTIFF caricati insieme, ciascuno con opacità e visibilità indipendenti via pannello dock laterale (un tile server per layer)

### In sviluppo / pianificato
- [ ] Correzione SVP (profilo velocità del suono: cast miniSVS + ray-tracing) — qualità batimetrica sui beam esterni
- [ ] Offset residui di calibrazione (patch test: roll/pitch/yaw + latency) per eliminare il mismatch tra passate adiacenti
- [ ] Point cloud 3D shading (Eye-Dome Lighting)
- [ ] Export BAG / GSF (standard batimetrici) e import BAG/XYZ da Qimera
- [ ] Strumenti di misura interattivi (distanza, area su mappa)
- [ ] Copertura survey real-time (buffer sulla traccia percorsa)

---

## Licenza

MIT License

---

## Autori

Max Menghini — Alma Mater Studiorum - Università di Bologna
