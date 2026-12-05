<p align="center">
  <img src="assets/icon.png" alt="Sofar ME3000SP / ZCS Azzurro 3000SP Control Logo" width="160" style="border-radius: 28px;" />
</p>

<h1 align="center">⚡ Sofar ME3000SP / ZCS Azzurro 3000SP — Control per Home Assistant</h1>

<p align="center">
  <strong>Controllo completo locale 100% senza cloud, lettura pinze CT e gestione intelligente della batteria direttamente da Home Assistant!</strong>
</p>

<p align="center">
  <a href="https://github.com/hacs/integration"><img src="https://img.shields.io/badge/HACS-Custom-41BDF5?style=for-the-badge&logo=homeassistantcommunitystore&logoColor=white" alt="HACS Custom"></a>
  <img src="https://img.shields.io/badge/Home%20Assistant-2024.6%2B-18BCF2?style=for-the-badge&logo=homeassistant&logoColor=white" alt="Home Assistant">
  <img src="https://img.shields.io/badge/Versione-1.3.0-10B981?style=for-the-badge" alt="Versione 1.3.0">
  <img src="https://img.shields.io/badge/Protocollo-Modbus%20RTU%20over%20TCP-F59E0B?style=for-the-badge" alt="Modbus RTU over TCP">
  <img src="https://img.shields.io/badge/Dipendenze-Zero%20(100%25%20Locale)-6366F1?style=for-the-badge" alt="Zero Dipendenze">
</p>

<p align="center">
  <a href="https://my.home-assistant.io/redirect/hacs_repository/?owner=Revolut1ons&repository=Sofar-me300sp-HA&category=integration">
    <img src="https://my.home-assistant.io/badges/hacs_repository.svg" alt="Apri il repository in HACS">
  </a>
</p>

---

## 🎯 Cos'è e cosa fa questa integrazione?

Molte integrazioni esistenti per **Sofar ME3000SP / ZCS Azzurro 3000SP** sono **solo lettura** oppure richiedono adattatori RS485 esterni (ESP32/Waveshare) perché le chiavette Wi-Fi (`IGEN-WIFI` / `LSW` su porta `8899`) filtrano il vecchio comando proprietario `0x42`.

Questa integrazione HACS risolve il problema alla radice: comunica **direttamente in locale via Modbus RTU over TCP** con la tua chiavetta Wi-Fi (o convertitore RS485-TCP) usando il protocollo standard **Modbus `0x03` / `0x04` / `0x10`**, offrendo **monitoraggio completo + controllo totale della batteria** in un unico dispositivo pulito!

> [!TIP]
> **🔒 Protezione EEPROM integrata:** l'integrazione scrive sull'inverter **solo quando cambi effettivamente modalità, potenza o orari** (mai a vuoto ad ogni ciclo di polling), preservando la memoria interna dell'inverter nel tempo!

---

## ✨ Funzionalità Principali

### 🎛️ Gestione Completa delle Modalità Batteria (da Plancia UI)
| Modalità | Icona | Comportamento sull'inverter |
| :--- | :---: | :--- |
| **`Auto`** | 🔄 | Autoconsumo nativo dell'inverter tramite le sue pinze CT (`0x1200 = 0`). Funziona anche se Home Assistant si riavvia! |
| **`Standby`** | ⏸️ | Blocca completamente carica e scarica della batteria (`0x1200 = 3`). Ideale durante la ricarica dell'auto elettrica o per conservare carica! |
| **`Carica Forzata`** | 🔋 | Carica subito la batteria dalla rete alla **Potenza Target** (`100–3000 W`) fino al **Limite Massimo SOC** impostato *(usa regola TOU `00:00–23:59` compatibile CEI 0-21)*. |
| **`Scarica Forzata`** | 📉 | Scarica la batteria sui carichi di casa fino al **Limite Minimo SOC** impostato, poi passa automaticamente in Standby. |
| **`Carica Solo Esubero`** | ☀️ | Carica la batteria **solo quando c'è esportazione in rete** (da CT1 Sofar o da un sensore rete esterno es. Deye/Shelly EM) e torna in Standby appena finisce l'esubero, senza mai scaricare! |
| **`Time of Use`** | ⏰ | Programma direttamente nell'inverter la fascia oraria di carica (`Inizio` / `Fine`), la potenza in Watt e il SOC target (`0x1207–0x120F`). |
| **`Solo Lettura`** | 👀 | Sospende l'invio di qualsiasi comando di scrittura (modalità sicurezza/manutenzione). |

### 📊 Telemetria in Tempo Reale (30+ Sensori Nativi)
* **🟢 Stato & Feedback Reale:**
  * `Stato Attuale` (*In Carica (W) / In Scarica (W) / In Attesa / Guasto*)
  * `Azione Attiva` e **`Conferma Inverter ACK`** *(risposta reale Modbus `OK` con orario!)*
  * `Run Mode Hardware`, `Modalità Hardware (0x1200)`, `Allarmi` e le fasce **Timing / Time of Use** lette realmente dall'inverter.
* **🔋 Batteria Connessa:**
  * Stato di carica (**SOC %**), **Potenza (W)**, Potenza Carica/Scarica separate, **Voltaggio (V)**, **Corrente (A)**, **Temperatura (°C)**, **Cicli**, più i parametri configurati (`Tipo`, `Capacità Ah`, `DOD %`).
* **🧲 Letture Pinze Amperometriche (CT) & Rete:**
  * **CT1 Rete Netto** (`+` Esportazione / `-` Prelievo), **Prelievo da Rete (W)**, **Esportazione in Rete (W)**
  * **CT2 Fotovoltaico Esterno (W)**, **Carichi Casa (W)**, **Potenza AC Inverter (W)**
  * **Tensione Rete (V)** e **Frequenza Rete (Hz)**
* **⚡ Energie Giornaliere (Pronte per la Plancia Energia di HA):**
  * `Energia FV Oggi`, `Energia Immessa Oggi`, `Energia Prelevata Oggi`, `Energia Carichi Oggi`, `Energia Carica Batteria Oggi`, `Energia Scarica Batteria Oggi` *(tutte in `kWh` con `state_class: total_increasing`)*.
* **🌡️ Diagnostica Inverter:**
  * `Temperatura Interna Inverter (°C)` e `Temperatura Dissipatore (°C)`.

---

## 🔌 Inverter e Connessioni Compatibili

| Marca / Serie | Modelli Supportati | Prefisso Seriale | Stato |
| :--- | :--- | :---: | :---: |
| **ZCS Azzurro** | **3000SP** (Retrofit AC Storage, CEI 0-21) | `ZE1E...` | ✅ **Testato e verificato** |
| **Sofar Solar** | **ME3000SP** (Retrofit AC Storage) | `SE1E...` / `SM1E...` | ✅ **Compatibile** |
| **ZCS Azzurro / Sofar** | **HYD 3000 / 3600 / 4000 / 5000 / 6000 ES** *(vecchia serie 0x0200)* | `ZE1E...` / `ZM1E...` / `SE1E...` | ✅ **Compatibile** |
| **Sofar / ZCS G3** | Serie nuova 3PH (`HYD KTL-3PH` / `ME KTL-3PH`, mappa `0x0400+`) | `SH...` / `ZH...` | ❌ Non compatibile *(protocollo diverso)* |

### 📡 Connessioni Supportate
* ✅ **Chiavetta Wi-Fi IGEN-WIFI / LSW** in modalità **Modbus RTU over TCP** (porta `8899`)
* ✅ **Convertitori RS485 → Ethernet / Wi-Fi** (Waveshare, Elfin EW11/EE11, USR-TCP232) configurati in **Transparent / RTU over TCP** (`9600 8N1`)

> [!IMPORTANT]
> **Evita conflitti sul bus RS485:** se avevi già configurato `SolaX Inverter Modbus` o altri client sullo stesso IP/porta `8899`, **disabilitali** prima di usare questa integrazione. Nonostante sia presente un filtro anti-collisione automatico, avere un solo master sulla porta `8899` garantisce risposte istantanee e zero errori CRC.

---

## 🚀 Installazione Passo-Passo

### Metodo 1 — Tramite HACS *(Consigliato)*
1. Clicca sul pulsante blu **"Open HACS Repository"** in cima a questa pagina *(oppure in Home Assistant vai su **HACS → 3 puntini in alto a destra → Repository personalizzati**, incolla `https://github.com/Revolut1ons/Sofar-me300sp-HA` e scegli Categoria: **Integrazione**)*.
2. Cerca **Sofar ME3000SP / ZCS Azzurro 3000SP Control** in HACS e clicca **Scarica**.
3. **Riavvia Home Assistant**.

### Metodo 2 — Installazione Manuale
1. Copia la cartella `custom_components/sofar_me3000sp` dentro `/config/custom_components/` del tuo Home Assistant.
2. **Riavvia Home Assistant**.

---

## ⚙️ Configurazione da Interfaccia Grafica (Zero YAML!)

1. Vai in **Impostazioni → Dispositivi e servizi → + Aggiungi integrazione**.
2. Cerca **`Sofar ME3000SP`** e cliccalo.
3. Inserisci i parametri:
   * **Indirizzo IP inverter / chiavetta**: es. `192.168.1.219` *(consigliato fissare l'IP sul router via DHCP)*
   * **Porta TCP**: `8899`
   * **Slave ID**: `1`
   * **Intervallo polling (s)**: `15`
   * **Pausa tra richieste Modbus (ms)**: `150`
   * **Sensore Rete esterno** *(opzionale)*: lascia vuoto per usare il CT1 integrato del Sofar, oppure scegli un sensore esterno (es. Deye o Shelly EM) per la modalità *Carica Solo Esubero*.
4. Clicca **Invia**: il dispositivo **Sofar ME3000SP** verrà creato automaticamente con tutti i sensori e i controlli!

> [!NOTE]
> **Normativa Italia CEI 0-21:** sui modelli ZCS Azzurro 3000SP Italia, il codice modalità `0x1200 = 2` (Timing con scarica forzata in rete) è bloccato dal firmware (`Eccezione 0x03`). Per questo l'integrazione usa automaticamente **`0x1200 = 1` (TOU `00:00–23:59`)** per la *Carica Forzata*, **`0x1200 = 0` (Auto)** per scaricare sui carichi domestici fino al SOC minimo e **`0x1200 = 3`** per lo *Standby*.

---

## 📱 Scheda Plancia Integrata (Zero YAML!)

Questa integrazione include già una **Card Lovelace nativa** che si registra automaticamente al riavvio di Home Assistant — **non serve installare card extra da HACS né incollare YAML!**

### Come aggiungerla in 2 clic:
1. Apri la tua Plancia → **Modifica plancia** → **+ Aggiungi scheda**.
2. Cerca **`Sofar ME3000SP / ZCS 3000SP Control Card`** e cliccala *(ha anche l'editor visuale per cambiare titolo o espandere subito la diagnostica!)*.
3. Clicca **Salva**!

Oppure, se preferisci aggiungerla via YAML manuale, bastano 3 righe:
```yaml
type: custom:sofar-me3000sp-card
title: Sofar ME3000SP
prefix: sofar_me3000sp
```

### Cosa include la Card Integrata:
* 🔋 **Barra batteria animata** con SOC %, Potenza in tempo reale (verde in carica, arancione in scarica), Voltaggio, Corrente, Temperatura e Cicli.
* 🧲 **Riquadri CT1 Rete, CT2 Fotovoltaico, Carichi Casa** + Tensione/Frequenza AC.
* 🎛️ **7 pulsanti rapidi colorati** per selezionare la modalità (`Auto`, `Standby`, `Solo Esubero`, `Carica`, `Scarica`, `Time of Use`, `Solo Lettura`).
* 🎚️ **Slider interattivi** per Potenza Target (`100–3000 W`), Limite Max Carica (`%`), Limite Min Scarica (`%`) e selettori **orari Time of Use**.
* 📥💾 **Tasti dedicati `Leggi da Inverter` e `Scrivi su Inverter`**: modifichi con calma modalità, potenza e orari senza invii accidentali — il tasto **`Scrivi Modifiche!`** lampeggia in ambra finché non confermi la scrittura; **`Leggi da Inverter`** aggiorna in diretta tutte le impostazioni e tutti i **12 parametri batteria hardware** (`0x10B0–0x10BC`).
* 🔋 **Pannello Parametri Batteria Hardware (`0x10B0–0x10BC`)**: Tipo Batteria, Capacità Ah, Tensioni Max/Min, Sovra/Sottotensione, Correnti Max, DOD On-Grid/EPS, V Empty e V Full *(sola lettura su firmware V290)*.
* ✅ **Barra di conferma ACK in tempo reale** + badge `Sincronizzato / Da scrivere` + pannello espandibile con tutte le **Energie di oggi** e le temperature inverter.

*(In alternativa, resta comunque disponibile anche il file classico [`dashboard_card.yaml`](dashboard_card.yaml) con sole card standard di Home Assistant).*

---

## 📄 Licenza & Crediti
Progetto open-source sviluppato per la gestione locale di inverter **Sofar ME3000SP / ZCS Azzurro 3000SP** su Home Assistant senza dipendenze cloud.
*Se l'integrazione ti è utile, lascia una ⭐ al repository!*
