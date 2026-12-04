"""Constants for Sofar ME3000SP / ZCS Azzurro 3000SP integration."""

DOMAIN = "sofar_me3000sp"

CONF_HOST = "host"
CONF_PORT = "port"
CONF_SLAVE_ID = "slave_id"
CONF_SCAN_INTERVAL = "scan_interval"
CONF_MESSAGE_SPACING_MS = "message_spacing_ms"
CONF_EXTERNAL_GRID_SENSOR = "external_grid_sensor"
CONF_EXTERNAL_GRID_INVERT = "external_grid_invert"

DEFAULT_PORT = 8899
DEFAULT_SLAVE_ID = 1
DEFAULT_SCAN_INTERVAL = 15
DEFAULT_MESSAGE_SPACING_MS = 150

# Operating modes selectable by user
MODE_AUTO = "Auto"
MODE_STANDBY = "Standby"
MODE_FORCE_CHARGE = "Carica Forzata"
MODE_FORCE_DISCHARGE = "Scarica Forzata"
MODE_SURPLUS_ONLY = "Carica Solo Esubero"
MODE_TIME_OF_USE = "Time of Use"
MODE_READ_ONLY = "Solo Lettura"

SELECTABLE_MODES = [
    MODE_AUTO,
    MODE_STANDBY,
    MODE_FORCE_CHARGE,
    MODE_FORCE_DISCHARGE,
    MODE_SURPLUS_ONLY,
    MODE_TIME_OF_USE,
    MODE_READ_ONLY,
]

# Sofar ME3000SP Passive Mode Function 0x42 subcommands
PASSIVE_CMD_STANDBY = 0x0100
PASSIVE_CMD_DISCHARGE = 0x0101
PASSIVE_CMD_CHARGE = 0x0102
PASSIVE_CMD_AUTO = 0x0103

PASSIVE_PARAM_STANDBY = 0x5555
PASSIVE_PARAM_AUTO = 0x0000

PASSIVE_ACK_CODES = {
    0x0000: "OK",
    0x0001: "ERR: Non in Passive Mode",
    0x0003: "ERR: Valore non valido",
    0x0004: "ERR: Limite batteria (piena/scarica)",
}

# Inverter Run Mode (0x0200)
RUN_MODES = {
    0: "Attesa (Standby)",
    1: "Verifica",
    2: "Carica / Normale",
    3: "Verifica Scarica",
    4: "Scarica",
    5: "EPS (Emergenza)",
    6: "Guasto",
    7: "Guasto Permanente",
}

# Inverter Hardware Work Mode (0x1200)
WORK_MODES = {
    0: "Auto",
    1: "Time of Use",
    2: "Timing",
    3: "Passive Mode",
}

# Battery Types (0x10B0)
BATTERY_TYPES = {
    0x0000: "Darfon",
    0x0001: "Pylontech",
    0x0002: "Soltaro",
    0x0003: "Link / BMS",
    0x0004: "General Lithium",
    0x0100: "Default (Tensione)",
}
