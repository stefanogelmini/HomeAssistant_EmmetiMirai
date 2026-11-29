"""Constants and Modbus register map for the Emmeti Mirai integration.

Source of the register map: Emmeti manual 99002534C (MIRAI-SMI EH0615DC-F ...
EH1615DC-F with Febos HP), chapter 7.2 "Lista parametri", cross-checked
against a live read of an EH1015DC-F (2026-11-29). Where the manual's
"Address" column was wrong, the live value decides; those entries are marked
"# errata".

Every entry of ``MODBUS_REGISTERS`` is a plain dict (built by the small
helpers below) with these fields:

Required: key, name, register, register_type, data_type, scale, offset, unit,
device_class, state_class, entity_type, writable.

Optional:
    poll            "fast" (live values, every scan interval) or "slow"
                    (parameters, every slow interval and after each write)
    category        None | "config" | "diagnostic"  (HA entity category)
    enabled_default False hides the entity until the user enables it
    service         True for parameters protected by the SMART-MT service
                    password (informational)
    icon            mdi icon
    min_value / max_value / step       for number and time entities
    min_key / max_key                  dynamic bounds: another register key
                                       whose current value limits this one
    options         {raw_int: label}   for select entities
    word_order      "big" (default) or "little" for 32-bit values

Times (h:min parameters) are stored by the controller as minutes after
midnight; they use entity_type "time" with min/max in minutes.

register_type "derived" marks entities computed in ``derived.py`` from other
values; they have no Modbus address and are never read or written.
"""

DOMAIN = "emmeti_mirai"
DEFAULT_NAME = "Emmeti Mirai"
DEFAULT_PORT = 502
DEFAULT_SLAVE_ID = 1
DEFAULT_SCAN_INTERVAL = 30
DEFAULT_SLOW_INTERVAL = 600

CONF_HOST = "host"
CONF_PORT = "port"
CONF_SLAVE_ID = "slave_id"
CONF_SCAN_INTERVAL = "scan_interval"
CONF_SLOW_INTERVAL = "slow_interval"

POLL_FAST = "fast"
POLL_SLOW = "slow"

# Operating states produced by derived.py (sensor "stato_funzionamento")
STATE_STANDBY = "standby"
STATE_CIRCULATION = "circolazione"
STATE_HEATING = "riscaldamento"
STATE_COOLING = "raffrescamento"
STATE_DHW = "acs"
OPERATING_STATES = [STATE_STANDBY, STATE_CIRCULATION, STATE_HEATING, STATE_COOLING, STATE_DHW]

MINUTES_PER_DAY = 1440


# ---------------------------------------------------------------------------
# Helpers that build register dicts
# ---------------------------------------------------------------------------


def _reg(
    key: str,
    name: str,
    register: int | None,
    *,
    entity_type: str = "sensor",
    data_type: str = "int16",
    scale: float = 1,
    unit: str | None = None,
    device_class: str | None = None,
    state_class: str | None = None,
    writable: bool = False,
    poll: str = POLL_FAST,
    register_type: str = "holding",
    service: bool = False,
    category: str | None = None,
    enabled_default: bool | None = None,
    **extra,
) -> dict:
    """Return a complete register dict.

    Service parameters default to category "config" and disabled.
    """
    if service and category is None:
        category = "config"
    if enabled_default is None:
        enabled_default = not service
    reg = {
        "key": key,
        "name": name,
        "register": register,
        "register_type": register_type,
        "data_type": data_type,
        "scale": scale,
        "offset": 0,
        "unit": unit,
        "device_class": device_class,
        "state_class": state_class,
        "entity_type": entity_type,
        "writable": writable,
        "poll": poll,
        "service": service,
        "category": category,
        "enabled_default": enabled_default,
    }
    reg.update(extra)
    return reg


def _temp(key: str, name: str, register: int, **kw) -> dict:
    """Read-only temperature (0.1 °C)."""
    kw.setdefault("state_class", "measurement")
    return _reg(key, name, register, scale=0.1, unit="°C", device_class="temperature", **kw)


def _set_temp(
    key: str, name: str, register: int, min_value: float, max_value: float, step: float = 0.5, **kw
) -> dict:
    """Writable temperature parameter (0.1 °C)."""
    return _reg(
        key,
        name,
        register,
        entity_type="number",
        scale=0.1,
        unit="°C",
        device_class="temperature",
        writable=True,
        poll=POLL_SLOW,
        min_value=min_value,
        max_value=max_value,
        step=step,
        **kw,
    )


def _set_num(
    key: str,
    name: str,
    register: int,
    min_value: float,
    max_value: float,
    step: float = 1,
    scale: float = 1,
    unit: str | None = None,
    **kw,
) -> dict:
    """Writable generic numeric parameter."""
    return _reg(
        key,
        name,
        register,
        entity_type="number",
        scale=scale,
        unit=unit,
        writable=True,
        poll=POLL_SLOW,
        min_value=min_value,
        max_value=max_value,
        step=step,
        **kw,
    )


def _time(
    key: str,
    name: str,
    register: int,
    min_value: int = 0,
    max_value: int = MINUTES_PER_DAY - 1,
    **kw,
) -> dict:
    """Writable time of day (minutes after midnight)."""
    kw.setdefault("icon", "mdi:clock-outline")
    return _reg(
        key,
        name,
        register,
        entity_type="time",
        writable=True,
        poll=POLL_SLOW,
        min_value=min_value,
        max_value=max_value,
        step=1,
        **kw,
    )


def _binary(key: str, name: str, register: int, device_class: str | None = "running", **kw) -> dict:
    """Read-only on/off state."""
    return _reg(key, name, register, entity_type="binary_sensor", device_class=device_class, **kw)


def _alarm(key: str, name: str, register: int) -> dict:
    return _binary(key, name, register, device_class="problem", category="diagnostic")


def _select(key: str, name: str, register: int, options: dict[int, str], **kw) -> dict:
    return _reg(
        key,
        name,
        register,
        entity_type="select",
        writable=True,
        poll=POLL_SLOW,
        options=options,
        **kw,
    )


def _switch(key: str, name: str, register: int, **kw) -> dict:
    return _reg(key, name, register, entity_type="switch", writable=True, poll=POLL_SLOW, **kw)


def _derived(key: str, name: str, entity_type: str, **kw) -> dict:
    return _reg(key, name, None, entity_type=entity_type, register_type="derived", **kw)


_BAND = {"icon": "mdi:speedometer"}  # compressor capacity bands 0=OFF 2=MIN .. 11=MAX

# ---------------------------------------------------------------------------
# Register map
# ---------------------------------------------------------------------------

MODBUS_REGISTERS: list[dict] = [
    # ── Menu 1-- : ingressi e sonde (live) ──────────────────────────────────
    _binary("ingresso_101", "Ingresso 101 - Termostato ambiente 2", 8971, category="diagnostic"),
    _binary(
        "ingresso_102",
        "Ingresso 102 - Impulsi energia PdC",
        8972,
        category="diagnostic",
        enabled_default=False,
    ),
    _binary(
        "ingresso_103",
        "Ingresso 103 - Impulsi portata acqua",
        8973,
        category="diagnostic",
        enabled_default=False,
    ),
    _binary(
        "ingresso_104",
        "Ingresso 104 - Impulsi energia Eco Hot Water",
        8974,
        category="diagnostic",
        enabled_default=False,
    ),
    _binary("ingresso_105", "Ingresso 105 - Consenso Setpoint 2", 8975, category="diagnostic"),
    _binary(
        "crono_th_abilitazione",
        "CRONO-TH abilitato",
        8983,
        device_class=None,
        category="diagnostic",
    ),
    _temp("t_esterna", "Temperatura esterna", 8985),  # L115
    _temp("t_acqua_uscita", "Temperatura acqua uscita", 8986),  # L116
    _temp("t_acqua_entrata", "Temperatura acqua entrata", 8987),  # L117
    _temp("t_acs_raw", "Temperatura ACS", 8988),  # L119
    _temp("t_ambiente_raw", "Temperatura ambiente interno", 8992),  # L123
    _reg(
        "umidita_ambiente",
        "Umidità ambiente",
        8993,
        scale=0.1,
        unit="%",  # L124
        device_class="humidity",
        state_class="measurement",
    ),
    _temp("dewpoint_ambiente", "Dewpoint ambiente interno", 8994),  # L125
    # ── Menu 2-- : uscite ───────────────────────────────────────────────────
    _binary("uscita_200", "Uscita 200 - Riscaldatore elettrico ACS", 8999),
    _binary("uscita_201", "Uscita 201 - Consenso CRONO-TH", 9000),
    _binary("uscita_202", "Uscita 202 - Consenso Eco Hot Water", 9001),
    _binary("uscita_203", "Uscita 203 - Generatore secondario", 9002),
    _binary("uscita_204", "Uscita 204 - Valvola 3 vie ACS", 9003),
    _binary("uscita_205", "Uscita 205 - Deumidificatore", 9004),
    _binary("circolatore", "Circolatore PDC", 9006),  # L207
    _reg(
        "step_frequenza",
        "Step frequenza richiesto",
        9007,  # L208
        state_class="measurement",
        icon="mdi:sine-wave",
    ),
    # ── Menu 3-- : potenze ──────────────────────────────────────────────────
    _reg(
        "portata_acqua",
        "Portata acqua",
        9016,
        unit="L/h",  # L300
        state_class="measurement",
        icon="mdi:water-pump",
    ),
    _reg(
        "consumo_pdc",
        "Consumo elettrico PDC",
        9017,
        unit="W",  # L301
        device_class="power",
        state_class="measurement",
    ),
    _reg(
        "potenza_termica_riscaldamento",
        "Potenza termica riscaldamento",
        9019,  # L302
        unit="W",
        device_class="power",
        state_class="measurement",
    ),
    _reg(
        "potenza_termica_raffrescamento",
        "Potenza termica raffrescamento",
        9021,  # L303
        unit="W",
        device_class="power",
        state_class="measurement",
    ),
    _reg("cop", "COP", 9023, scale=0.1, state_class="measurement", icon="mdi:gauge"),  # L304
    _reg(
        "ore_compressore",
        "Ore lavoro compressore",
        9033,
        unit="h",  # L305
        device_class="duration",
        state_class="total_increasing",
        category="diagnostic",
    ),
    _reg(
        "consumo_hotwater",
        "Consumo Hot Water ACS",
        9035,
        unit="W",  # L306
        device_class="power",
        state_class="measurement",
    ),
    # ── Menu 5-- : set di lavoro e modulazione (live) ──────────────────────
    _temp("l551_temp_acqua_modulazione", "Temperatura acqua attuale modulazione", 9079),
    _temp("l559_correzione_acqua", "Correzione temperatura acqua massetto", 9082),
    _temp("l562_temp_min_acqua_fredda", "Temperatura minima acqua fredda impianto", 9083),
    _temp("l500_set_temp_ambiente", "Set lavoro temperatura ambiente (CRONO-TH)", 9084),
    _temp("l501_set_temp_ritorno", "Set lavoro temperatura ritorno massetto", 9085),
    _temp("l550_target_acqua_modulazione", "Target temperatura acqua modulazione", 9086),
    _reg(
        "l502_freq_max_compressore",
        "Set lavoro frequenza massima compressore",
        9089,
        state_class="measurement",
        **_BAND,
    ),
    # ── Allarmi AL00-AL09 ──────────────────────────────────────────────────
    _alarm("al00_sonda_esterna", "Allarme - Sonda temperatura esterna", 9094),
    _alarm("al01_sonda_acqua_entrata", "Allarme - Sonda acqua entrata", 9095),
    _alarm("al02_sonda_acqua_uscita", "Allarme - Sonda acqua uscita", 9096),
    _alarm("al03_termostato", "Allarme - Termostato", 9097),
    _alarm("al04_generico", "Allarme - Errore generico", 9098),
    _alarm("al05_sonda_ambiente", "Allarme - Sonda temperatura ambiente", 9099),
    _alarm("al06_sonda_umidita", "Allarme - Sonda umidità ambiente", 9100),
    _alarm("al07_condensa", "Allarme - Condensa impianto radiante", 9101),
    _alarm("al08_surriscaldamento", "Allarme - Surriscaldamento impianto radiante", 9102),
    _alarm("al09_bassa_portata", "Allarme - Bassa portata", 9103),
    # ── Storico allarmi (LAL0-LAL6) ────────────────────────────────────────
    _reg("storico_allarme_codice", "Codice allarme storico", 9107, category="diagnostic"),
    _reg("storico_allarme_data", "Data allarme storico (gg.mm)", 9108, category="diagnostic"),
    _reg("storico_allarme_ora", "Ora allarme storico (hh:mm)", 9109, category="diagnostic"),
    _temp(
        "storico_allarme_t_esterna",
        "Allarme storico - Temperatura esterna",
        9110,
        category="diagnostic",
        state_class=None,
    ),
    _temp(
        "storico_allarme_t_uscita",
        "Allarme storico - Temperatura acqua uscita",
        9111,
        category="diagnostic",
        state_class=None,
    ),
    _temp(
        "storico_allarme_t_entrata",
        "Allarme storico - Temperatura acqua entrata",
        9112,
        category="diagnostic",
        state_class=None,
    ),
    _reg(
        "storico_allarme_frequenza",
        "Allarme storico - Frequenza richiesta",
        9113,
        unit="%",
        category="diagnostic",
    ),
    # ── Menu 50- : comfort ambiente e programmazione massetto ──────────────
    _time("c500_comfort_inizio", "Comfort - Ora inizio", 16438, max_key="c502_attenuazione_inizio"),
    _set_temp("setpoint_comfort", "Setpoint temperatura comfort", 16439, 15.0, 30.0),
    _time(
        "c502_attenuazione_inizio",
        "Attenuazione - Ora inizio",
        16440,
        min_key="c500_comfort_inizio",
    ),
    _set_temp("c503_attenuazione", "Attenuazione - Riduzione temperatura", 16441, 1.0, 10.0),
    _set_temp(
        "c504_differenziale_ambiente",
        "Differenziale temperatura ambiente",
        16442,
        0.1,
        2.0,
        step=0.1,
        service=True,
    ),
    # Riscaldamento: P1 (mezzanotte) .. P4
    _set_temp("setpoint_heat_p1", "Heat P1 - Temperatura", 16443, 14.0, 40.0),
    _time("c506_heat_p2_ora", "Heat P2 - Ora", 16444, 0, 600),
    _set_temp("setpoint_heat_p2", "Heat P2 - Temperatura", 16445, 14.0, 40.0),
    _time("c508_heat_p3_ora", "Heat P3 - Ora", 16446, 600, 900),
    _set_temp("setpoint_heat_p3", "Heat P3 - Temperatura", 16447, 14.0, 40.0),
    _time("c510_heat_p4_ora", "Heat P4 - Ora", 16448, max_value=1320, min_key="c508_heat_p3_ora"),
    _set_temp(
        "setpoint_heat_p4", "Heat P4 - Temperatura", 16449, 14.0, 40.0, max_key="setpoint_heat_p3"
    ),
    # Raffrescamento: P1 .. P4
    _set_temp("setpoint_cool_p1", "Cool P1 - Temperatura", 16450, 10.0, 30.0),
    _time("c513_cool_p2_ora", "Cool P2 - Ora", 16451, 0, 600),
    _set_temp("setpoint_cool_p2", "Cool P2 - Temperatura", 16452, 10.0, 30.0),
    _time("c515_cool_p3_ora", "Cool P3 - Ora", 16453, 600, 900),
    _set_temp("setpoint_cool_p3", "Cool P3 - Temperatura", 16454, 10.0, 30.0),
    _time("c517_cool_p4_ora", "Cool P4 - Ora", 16455, max_value=1320, min_key="c515_cool_p3_ora"),
    _set_temp(
        "setpoint_cool_p4", "Cool P4 - Temperatura", 16456, 10.0, 30.0, min_key="setpoint_cool_p3"
    ),
    # Fasce di capacità massima del compressore F1 (mezzanotte) .. F4
    _set_num("c519_f1_potenza", "Fascia F1 - Potenza massima compressore", 16458, 0, 11, **_BAND),
    _time("c520_f2_ora", "Fascia F2 - Ora inizio", 16459, max_key="c522_f3_ora"),
    _set_num("c521_f2_potenza", "Fascia F2 - Potenza massima compressore", 16460, 0, 11, **_BAND),
    _time(
        "c522_f3_ora", "Fascia F3 - Ora inizio", 16461, min_key="c520_f2_ora", max_key="c524_f4_ora"
    ),
    _set_num("c523_f3_potenza", "Fascia F3 - Potenza massima compressore", 16462, 0, 11, **_BAND),
    _time("c524_f4_ora", "Fascia F4 - Ora inizio", 16463, min_key="c522_f3_ora"),
    _set_num("c525_f4_potenza", "Fascia F4 - Potenza massima compressore", 16464, 0, 11, **_BAND),
    # ── Menu 55- : curva climatica e limiti impianto radiante ──────────────
    # (C552 at 16465 reads 10 although its range is 0/1: not exposed)
    _set_temp(
        "c553_cc_heat_max",
        "Curva climatica risc. - T esterna riduzione massima",
        16466,
        -10.0,
        20.0,
        min_key="c554_cc_heat_no",
        service=True,
        enabled_default=True,
    ),
    _set_temp(
        "c554_cc_heat_no",
        "Curva climatica risc. - T esterna nessuna riduzione",
        16467,
        -10.0,
        10.0,
        service=True,
        enabled_default=True,
    ),
    _set_temp(
        "c555_cc_heat_riduzione",
        "Curva climatica risc. - Riduzione massima",
        16468,
        -15.0,
        -2.0,
        service=True,
        enabled_default=True,
    ),
    _set_temp(
        "c556_cc_cool_no",
        "Curva climatica raffr. - T esterna nessuna riduzione",
        16469,
        15.0,
        35.0,
        service=True,
        enabled_default=True,
    ),
    _set_temp(
        "c557_cc_cool_max",
        "Curva climatica raffr. - T esterna riduzione massima",
        16470,
        15.0,
        35.0,
        max_key="c556_cc_cool_no",
        service=True,
        enabled_default=True,
    ),
    _set_temp(
        "c558_cc_cool_riduzione",
        "Curva climatica raffr. - Riduzione massima",
        16471,
        0.0,
        15.0,
        service=True,
        enabled_default=True,
    ),
    _set_temp("c560_offset_dewpoint", "Offset dewpoint ambiente", 16472, -10.0, 10.0, service=True),
    _switch(
        "c561_acqua_fredda_fissa", "Temperatura minima acqua fredda fissa", 16473, service=True
    ),
    _set_temp(
        "c562_acqua_fredda_min",
        "Temperatura minima acqua fredda (fissa)",
        16474,
        12.0,
        25.0,
        service=True,
    ),
    _set_temp(
        "c563_acqua_calda_max",
        "Temperatura massima acqua calda radiante",
        16475,
        30.0,
        50.0,
        service=True,
    ),
    _set_temp(
        "c564_setpoint2_heat", "Setpoint 2 riscaldamento (fancoil)", 16476, 10.0, 60.0, service=True
    ),
    _set_temp(
        "c565_setpoint2_cool", "Setpoint 2 raffrescamento (fancoil)", 16477, 5.0, 25.0, service=True
    ),
    # ── Menu 6-- : funzioni avanzate (limitazione potenza, ECO) ────────────
    _select(
        "c600_riferimento_limitazione",
        "Limitazione potenza - Riferimento",
        16478,
        {0: "Prelievo dalla rete", 1: "Consumo PdC"},
        service=True,
        enabled_default=True,
    ),
    # C601/C602/C604: scale not verified yet -> raw, read-only
    _reg(
        "pot_max_limitazione",
        "C601 Potenza max limitazione (grezzo)",
        16479,
        poll=POLL_SLOW,
        category="diagnostic",
    ),
    _reg(
        "c602_potenza_eco_raw",
        "C602 Potenza ingresso ECO (grezzo)",
        16480,
        poll=POLL_SLOW,
        category="diagnostic",
        enabled_default=False,
    ),
    _set_temp(
        "c603_differenziale_eco", "ECO - Differenziale uscita", 16481, 2.0, 8.0, service=True
    ),
    _reg(
        "c604_potenza_resistenza_raw",
        "C604 Potenza consenso resistenza ACS (grezzo)",
        16482,
        poll=POLL_SLOW,
        category="diagnostic",
        enabled_default=False,
    ),
    _set_num(
        "c606_saggio_circolatore",
        "Tempo saggio circolatore",
        16484,
        2,
        30,
        unit="min",
        service=True,
    ),
    # ── Menu 7-- : acqua calda sanitaria ───────────────────────────────────
    _time("c700_acs1_ora", "ACS - Ora fascia 1", 16492, max_key="c702_acs2_ora"),
    _set_temp("acs_temp1", "ACS - Temperatura fascia 1", 16493, 10.0, 55.0),
    _time("c702_acs2_ora", "ACS - Ora fascia 2", 16494, min_key="c700_acs1_ora"),
    _set_temp("acs_temp2", "ACS - Temperatura fascia 2", 16495, 10.0, 55.0),
    _set_temp("acs_mantenimento", "ACS - Temperatura mantenimento", 16496, 10.0, 55.0),
    _set_temp(
        "c705_acs_differenziale", "ACS - Differenziale mantenimento", 16497, 0.5, 15.0, service=True
    ),
    _set_temp("c706_acs_target_modulazione", "ACS - Target acqua modulazione", 16498, 45.0, 60.0),
    _set_num(
        "c707_acs_velocita",
        "ACS - Velocità riscaldamento accumulo",
        16499,  # errata
        1.0,
        60.0,
        step=0.5,
        scale=0.1,
        unit="°C/h",
        service=True,
    ),
    _set_num(
        "c708_resistenza_ritardo",
        "Resistenza ACS - Ritardo attivazione",
        16500,
        0,
        120,
        unit="min",
        service=True,
    ),
    _set_temp(
        "c709_resistenza_set", "Resistenza ACS - Temperatura set", 16501, 10.0, 70.0, service=True
    ),
    _set_num(
        "c714_antilegionella_giorni",
        "Antilegionella - Intervallo giorni",
        16506,
        0,
        30,
        unit="d",
        service=True,
    ),
    _set_temp(
        "c715_antilegionella_temp",
        "Antilegionella - Temperatura",
        16507,  # errata
        50.0,
        70.0,
        service=True,
    ),
    _set_num(
        "c716_antilegionella_durata",
        "Antilegionella - Durata",
        16508,  # errata
        1,
        30,
        unit="min",
        service=True,
    ),
    _time("c717_antilegionella_ora", "Antilegionella - Ora", 16509, service=True),  # errata
    # ── Menu 8-- : deumidificatore / fancoil booster ───────────────────────
    _select(
        "c800_deumidificatore",
        "Deumidificatore - Configurazione",
        16513,
        {
            0: "Connesso alla PdC",
            1: "Non connesso alla PdC",
            2: "Deumidificatore + fancoil di rilancio",
            3: "Fancoil di rilancio",
        },
        service=True,
    ),
    _set_num(
        "c801_set_dewpoint",
        "Set dewpoint ambiente",
        16514,
        5.0,
        90.0,
        step=0.5,
        scale=0.1,
        icon="mdi:water-percent",
    ),
    _set_num(
        "c802_diff_dewpoint",
        "Differenziale set dewpoint",
        16515,
        0.5,
        20.0,
        step=0.5,
        scale=0.1,
        service=True,
    ),
    _set_temp(
        "c803_diff_setpoint_powerboost",
        "Differenziale SetPoint PowerBoost",
        16516,
        0.5,
        10.0,
        min_key="c802_diff_dewpoint",
    ),
    # ── Menu 9-- : generatore secondario ───────────────────────────────────
    _select(
        "c900_generatore_secondario",
        "Generatore secondario - Configurazione",
        16519,
        {
            0: "Disabilitato",
            1: "Alternativa - T esterna",
            2: "Alternativa - convenienza",
            3: "Integrazione - T esterna",
            4: "Integrazione - convenienza",
        },
        service=True,
    ),
    _set_temp(
        "c901_gen_t_esterna",
        "Generatore secondario - T esterna attivazione",
        16520,
        -15.0,
        20.0,
        service=True,
    ),
    _set_temp(
        "c902_gen_differenziale",
        "Generatore secondario - Differenziale",
        16521,
        1.0,
        30.0,
        service=True,
    ),
    _set_num(
        "c903_gen_periodo",
        "Generatore secondario - Periodo valutazione",
        16522,
        15,
        120,
        unit="min",
        service=True,
    ),
    _set_num(
        "c904_prezzo_energia",
        "Prezzo energia elettrica",
        16523,
        0,
        1.0,
        step=0.01,
        scale=0.01,
        unit="EUR/kWh",
        service=True,
    ),
    _set_num(
        "c905_prezzo_generatore",
        "Prezzo energia generatore secondario",
        16524,  # errata
        0,
        1.0,
        step=0.01,
        scale=0.01,
        unit="EUR/kWh",
        service=True,
    ),
    _set_num(
        "c906_efficienza_generatore",
        "Efficienza generatore secondario",
        9048,  # errata
        0,
        100,
        unit="%",
        service=True,
    ),
    # ── Menu 0-- : antigelo ────────────────────────────────────────────────
    _switch("c000_antigelo", "Antigelo - Abilitazione", 16525, service=True),
    _set_temp(
        "c001_antigelo_t_aria",
        "Antigelo - T aria attivazione circolatore",
        16526,
        -10.0,
        10.0,
        service=True,
    ),
    _set_temp(
        "c002_antigelo_t_acqua_1", "Antigelo - T acqua primo livello", 16527, -10.0, 6.0, service=True
    ),
    _set_temp(
        "c003_antigelo_t_acqua_2", "Antigelo - T acqua secondo livello", 16528, -15.0, 1.0, service=True
    ),
    _set_temp(
        "c004_antigelo_differenziale", "Antigelo - Differenziale", 16529, 1.0, 10.0, service=True
    ),
    _set_temp("c005_antigelo_target", "Antigelo - Target acqua", 16530, 5.0, 30.0, service=True),
    # ── Menu 3-/4-- : configurazione impianto ──────────────────────────────
    _select(
        "c426_tipo_off",
        "Tipologia di Off",
        16430,
        {0: "Off totale", 1: "Off con ACS attiva"},
        service=True,
    ),
    _set_num(
        "c126_fattore_potenza_termica",
        "Fattore correzione potenza termica",
        16436,
        0.5,
        1.5,
        step=0.01,
        scale=0.01,
        service=True,
    ),
    _set_num(
        "c301_potenza_minima_calcolo",
        "Potenza minima per calcolo resa",
        16534,
        200,
        1000,
        step=10,
        unit="W",
        service=True,
    ),
    # ── Valori derivati (calcolati in derived.py) ──────────────────────────
    _derived(
        "stato_funzionamento",
        "Stato funzionamento",
        "sensor",
        device_class="enum",
        options=OPERATING_STATES,
        icon="mdi:heat-pump",
    ),
    _derived(
        "compressore_attivo", "Compressore in funzione", "binary_sensor", device_class="running"
    ),
    _derived("allarme_attivo", "Allarme attivo", "binary_sensor", device_class="problem"),
    _derived(
        "delta_t_acqua",
        "Delta T acqua (uscita - entrata)",
        "sensor",
        unit="°C",
        device_class="temperature",
        state_class="measurement",
        icon="mdi:thermometer-lines",
    ),
]

REGISTERS_BY_KEY: dict[str, dict] = {r["key"]: r for r in MODBUS_REGISTERS}

# Indice per entity_type
REGISTERS_BY_ENTITY_TYPE: dict[str, list[dict]] = {}
for _r in MODBUS_REGISTERS:
    REGISTERS_BY_ENTITY_TYPE.setdefault(_r["entity_type"], []).append(_r)

ALARM_KEYS: list[str] = [r["key"] for r in MODBUS_REGISTERS if r["key"].startswith("al0")]
