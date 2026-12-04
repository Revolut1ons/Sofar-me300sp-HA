# Sofar ME3000SP / ZCS Azzurro 3000SP — Controllo Completo per Home Assistant

Integrazione locale per Home Assistant (compatibile **HACS** e installazione manuale) per leggere tutti i dati e controllare in **Passive Mode** un inverter retrofit **Sofar ME3000SP / ZCS Azzurro 3000SP** via **Modbus RTU over TCP** (es. porta `8899`).

## Funzionalità
* **Zero YAML in `configuration.yaml`**, **zero dipendenze esterne** (`requirements: []`), configurazione guidata da UI.
* **Controllo completo Passive Mode** (`0x49` heartbeat + `0x42` command, senza scrittura su EEPROM):
  * `Auto` — autoconsumo normale tramite le pinze CT dell'inverter
  * `Standby` — blocca carica e scarica
  * `Carica Forzata` — carica alla potenza target (100–3000 W) fino al SOC massimo impostato
  * `Scarica Forzata` — scarica alla potenza target (100–3000 W) fino al SOC minimo impostato
  * `Carica Solo Esubero` — carica solo quando c'è esportazione in rete (da CT1 Sofar o da sensore esterno es. Deye/Shelly)
  * `Time of Use` — carica nella fascia oraria impostata, `Auto` fuori fascia
  * `Solo Lettura` — sospende l'invio dei comandi
* **Feedback in tempo reale**: stato live (`In Carica / In Scarica / In Attesa`), logica attiva, **risposta ACK reale ricevuta dall'inverter con orario**, modalità hardware (`0x1200`), tutte le letture **CT1/CT2/Carichi**, **Batteria**, **Temperature** ed **Energie giornaliere** (`total_increasing` pronte per la Plancia Energia).

## Installazione Rapida su Home Assistant (Hass.io)

### Metodo A — Copia diretta (più veloce, 2 minuti)
1. Copia la cartella `custom_components/sofar_me3000sp` dentro `/config/custom_components/` del tuo Home Assistant (tramite Samba Share, Studio Code Server o File Editor).
2. Riavvia Home Assistant.
3. Vai in **Impostazioni → Dispositivi e servizi → + Aggiungi integrazione**, cerca **Sofar ME3000SP** e inserisci `192.168.1.219`, porta `8899`.

### Metodo B — Tramite HACS (Repository Personalizzato)
1. Carica questa cartella su un tuo repository GitHub (pubblico).
2. In Home Assistant apri **HACS → 3 puntini in alto a destra → Repository personalizzati**.
3. Incolla l'URL del tuo repository GitHub, scegli categoria **Integrazione** → **Aggiungi**.
4. Scarica **Sofar ME3000SP / ZCS Azzurro 3000SP Control**, riavvia Home Assistant e aggiungi l'integrazione da **Impostazioni → Dispositivi e servizi**.

## Plancia / Dashboard
Apri il file `dashboard_card.yaml` e incollane il contenuto in una nuova scheda **Manuale** della tua plancia.
