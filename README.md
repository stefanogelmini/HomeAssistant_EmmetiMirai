# Emmeti Mirai – Home Assistant Integration

Custom integration per interfacciare la pompa di calore **Emmeti Mirai SMI** (EH0615DC-F / EH1015DC-F / EH1315DC-F / EH1615DC-F, termoregolatore SMART-MT) con Home Assistant, tramite **Modbus RTU su TCP** (convertitore RS-485 ↔ TCP collegato al bus del FEBOS-HP).

Include una **dashboard** pronta e un **pacchetto di ottimizzazione fotovoltaico** in [`ha_config/`](ha_config/).

---

## Caratteristiche

| Funzione | Dettaglio |
|----------|-----------|
| Protocollo | Modbus RTU over TCP (RS-485 9600 8E1, slave 1) |
| Configurazione | UI (Config Flow) – nessun file YAML da modificare |
| Polling | Misure ogni 30 s, parametri ogni 10 min e subito dopo ogni scrittura (entrambi configurabili) |
| Registri inclusi | Definiti in `const.py`, dal manuale 99002534C cap. 7.2 |
| Piattaforme HA | `sensor`, `binary_sensor`, `number`, `select`, `switch`, `time` |
| Scritture sicure | Range del manuale, vincoli fra parametri, scrittura saltata se il valore non cambia, rilettura di conferma |
| Opzioni | Aggiornabili a runtime senza riavvio |

---

## Installazione

### Manuale

1. Copia la cartella `emmeti_mirai/` in `<config>/custom_components/`
2. Riavvia Home Assistant
3. Vai in **Impostazioni → Dispositivi e servizi → Aggiungi integrazione**
4. Cerca **"Emmeti Mirai"**

### Marketplace di Home Assistant o HACS (repository personalizzato)

Nelle versioni di Home Assistant che hanno il **Marketplace** (ha sostituito HACS) la procedura è la stessa: si aggiunge il repository personalizzato e gli aggiornamenti arrivano dalle release GitHub.

1. Nel Marketplace (o in HACS) → menu ⋮ → **Repository personalizzati**
2. Aggiungi `https://github.com/stefanogelmini/HomeAssistant_EmmetiMirai`, categoria **Integrazione**
3. Installa **Emmeti Mirai** e riavvia Home Assistant

Il codice dell'integrazione è nella radice del repository (`content_in_root: true` in `hacs.json`).

---

## Configurazione

Al primo avvio comparirà il form:

| Campo | Descrizione | Default |
|-------|-------------|---------|
| **Host / IP** | Indirizzo IP o hostname del gateway Modbus TCP | – |
| **Porta TCP** | Porta Modbus TCP | `502` |
| **Slave ID** | Indirizzo unità Modbus (1–247) | `1` |
| **Intervallo polling** | Frequenza di lettura delle misure in secondi (5–3600) | `30` |

L'integrazione testa la connessione prima di salvare. In caso di errore viene mostrato un messaggio specifico.

Nelle **opzioni** si può cambiare anche l'**intervallo di lettura dei parametri** (60–3600 s, default `600`): i parametri di configurazione cambiano di rado e leggerli meno spesso alleggerisce il bus RS-485 a 9600 baud.

### Contatore SDM120 sullo stesso bus (opzionale)

Il serial server Modbus serve **un solo client TCP alla volta**: un secondo client verso lo stesso gateway (per esempio l'integrazione `modbus:` di HA per un contatore sullo stesso bus RS-485) toglie il socket all'integrazione e la pompa di calore va "non disponibile" a intermittenza. Per questo un contatore **Eastron SDM120** sullo stesso bus si legge da qui, con la stessa connessione:

| Opzione | Descrizione | Default |
|---|---|---|
| **Leggi anche un contatore SDM120** | Attiva il dispositivo "SDM120" | spento |
| **Slave ID dell'SDM120** | Indirizzo sul bus, diverso da quello della PdC | `2` |
| **Intervallo di polling SDM120** | Secondi (2–3600) | `10` |

Crea il dispositivo **SDM120** con `sensor.sdm120_voltage`, `_current`, `_power`, `_cosphi`, `_frequency`, `_import_kwh`, `_export_kwh`, `_energy` (input register float32: 0, 6, 12, 30, 70, 72, 74, 342). Ha un coordinator suo: se il contatore non risponde, le entità della PdC restano disponibili. Se prima lo leggevi con `modbus:`, togli quella configurazione e riavvia **prima** di attivare l'opzione, così gli entity_id e lo storico restano gli stessi.

---

## Dashboard e ottimizzazione fotovoltaico

La cartella [`ha_config/`](ha_config/) contiene due file da copiare nella configurazione di Home Assistant:

| File | Dove copiarlo | Contenuto |
|------|---------------|-----------|
| `ha_config/dashboards/emmeti_mirai.yaml` | `<config>/dashboards/` | Dashboard "Pompa di calore" (solo card core): panoramica, acqua calda, riscaldamento, compressore e FV, diagnostica |
| `ha_config/dashboards/emmeti_mirai_tablet.yaml` | `<config>/dashboards/` | Dashboard "PDC Tablet" per tablet a parete (1340×800): stato animato, flusso energia → calore con COP, gauge, grafici 24 h / 7 giorni, comandi grandi e curva del massetto. Richiede le card HACS `button-card`, `apexcharts-card`, `gauge-card-pro` |
| `ha_config/packages/emmeti_mirai.yaml` | `<config>/packages/` | Ottimizzazione FV, contatori di energia (kWh giorno/mese) e COP giornaliero/mensile |

In `configuration.yaml`:

```yaml
homeassistant:
  packages: !include_dir_named packages

lovelace:
  dashboards:
    pompa-di-calore:
      mode: yaml
      title: Pompa di calore
      icon: mdi:heat-pump
      show_in_sidebar: true
      filename: dashboards/emmeti_mirai.yaml
    pdc-tablet:
      mode: yaml
      title: PDC Tablet
      icon: mdi:tablet-dashboard
      show_in_sidebar: true
      filename: dashboards/emmeti_mirai_tablet.yaml
```

**Ottimizzazione FV** (`input_boolean.pdc_ottimizzazione_fv`): con surplus immesso in rete (`sensor.generation_to_grid`) oltre la soglia per 15 minuti, tra le 10:00 e le 16:00:

- il set di **mantenimento ACS** (C704) sale al valore di boost, così l'Eco Hot Water scalda l'accumulo con energia gratuita;
- con temperatura esterna < 15 °C anche il punto **P3 della curva massetto** (C509) sale del delta impostato, così il massetto accumula calore nelle ore di sole.

Quando il surplus scende sotto metà soglia per 20 minuti, alle 17:00 o spegnendo l'ottimizzazione, i valori tornano a quelli salvati prima del boost. Ogni parametro viene scritto al massimo circa due volte al giorno.

---

## Entità create

La mappa in `const.py` contiene **134 entità**: 25 `binary_sensor`, 34 `sensor`, 14 `time`, 55 `number`, 2 `switch`, 4 `select`. Gli indirizzi vengono dal manuale Emmeti 99002534C (cap. 7.2), verificati con una lettura reale di una EH1015DC-F.

- **S** = parametro protetto dalla password *Service* della SMART-MT: entità in categoria *Configurazione*, disabilitata di default (salvo curva climatica e riferimento della limitazione di potenza).
- Gli orari sono salvati dalla centralina in minuti dalla mezzanotte; in HA sono entità `time`.
- `≥ chiave` / `≤ chiave`: limite dinamico dato dal valore attuale di un altro parametro (es. P4 non può superare P3).

### Sensori (`sensor`) — 32

| Entità | Registro | Scala | Unità | Descrizione | Note |
| --- | --- | --- | --- | --- | --- |
| `t_esterna` | 8985 | 0.1 | °C | Temperatura esterna |  |
| `t_acqua_uscita` | 8986 | 0.1 | °C | Temperatura acqua uscita |  |
| `t_acqua_entrata` | 8987 | 0.1 | °C | Temperatura acqua entrata |  |
| `t_acs_raw` | 8988 | 0.1 | °C | Temperatura ACS |  |
| `t_ambiente_raw` | 8992 | 0.1 | °C | Temperatura ambiente interno |  |
| `umidita_ambiente` | 8993 | 0.1 | % | Umidità ambiente |  |
| `dewpoint_ambiente` | 8994 | 0.1 | °C | Dewpoint ambiente interno |  |
| `step_frequenza` | 9007 | 1 | – | Step frequenza richiesto |  |
| `portata_acqua` | 9016 | 1 | L/h | Portata acqua |  |
| `consumo_pdc` | 9017 | 1 | W | Consumo elettrico PDC |  |
| `potenza_termica_riscaldamento` | 9019 | 1 | W | Potenza termica riscaldamento |  |
| `potenza_termica_raffrescamento` | 9021 | 1 | W | Potenza termica raffrescamento |  |
| `cop` | 9023 | 0.1 | – | COP |  |
| `ore_compressore` | 9033 | 1 | h | Ore lavoro compressore | diagnostica |
| `consumo_hotwater` | 9035 | 1 | W | Consumo Hot Water ACS |  |
| `l551_temp_acqua_modulazione` | 9079 | 0.1 | °C | Temperatura acqua attuale modulazione |  |
| `l559_correzione_acqua` | 9082 | 0.1 | °C | Correzione temperatura acqua massetto |  |
| `l562_temp_min_acqua_fredda` | 9083 | 0.1 | °C | Temperatura minima acqua fredda impianto |  |
| `l500_set_temp_ambiente` | 9084 | 0.1 | °C | Set lavoro temperatura ambiente (CRONO-TH) |  |
| `l501_set_temp_ritorno` | 9085 | 0.1 | °C | Set lavoro temperatura ritorno massetto |  |
| `l550_target_acqua_modulazione` | 9086 | 0.1 | °C | Target temperatura acqua modulazione |  |
| `l502_freq_max_compressore` | 9089 | 1 | – | Set lavoro frequenza massima compressore |  |
| `storico_allarme_codice` | 9107 | 1 | – | Codice allarme storico | diagnostica |
| `storico_allarme_data` | 9108 | 1 | – | Data allarme storico (gg.mm) | diagnostica |
| `storico_allarme_ora` | 9109 | 1 | – | Ora allarme storico (hh:mm) | diagnostica |
| `storico_allarme_t_esterna` | 9110 | 0.1 | °C | Allarme storico - Temperatura esterna | diagnostica |
| `storico_allarme_t_uscita` | 9111 | 0.1 | °C | Allarme storico - Temperatura acqua uscita | diagnostica |
| `storico_allarme_t_entrata` | 9112 | 0.1 | °C | Allarme storico - Temperatura acqua entrata | diagnostica |
| `storico_allarme_frequenza` | 9113 | 1 | % | Allarme storico - Frequenza richiesta | diagnostica |
| `pot_max_limitazione` | 16479 | 1 | – | C601 Potenza max limitazione (grezzo) | diagnostica |
| `c602_potenza_eco_raw` | 16480 | 1 | – | C602 Potenza ingresso ECO (grezzo) | disabilitata, diagnostica |
| `c604_potenza_resistenza_raw` | 16482 | 1 | – | C604 Potenza consenso resistenza ACS (grezzo) | disabilitata, diagnostica |

### Stati e allarmi (`binary_sensor`) — 23

| Entità | Registro | Descrizione | Note |
| --- | --- | --- | --- |
| `ingresso_101` | 8971 | Ingresso 101 - Termostato ambiente 2 | diagnostica |
| `ingresso_102` | 8972 | Ingresso 102 - Impulsi energia PdC | disabilitata, diagnostica |
| `ingresso_103` | 8973 | Ingresso 103 - Impulsi portata acqua | disabilitata, diagnostica |
| `ingresso_104` | 8974 | Ingresso 104 - Impulsi energia Eco Hot Water | disabilitata, diagnostica |
| `ingresso_105` | 8975 | Ingresso 105 - Consenso Setpoint 2 | diagnostica |
| `crono_th_abilitazione` | 8983 | CRONO-TH abilitato | diagnostica |
| `uscita_200` | 8999 | Uscita 200 - Riscaldatore elettrico ACS |  |
| `uscita_201` | 9000 | Uscita 201 - Consenso CRONO-TH |  |
| `uscita_202` | 9001 | Uscita 202 - Consenso Eco Hot Water |  |
| `uscita_203` | 9002 | Uscita 203 - Generatore secondario |  |
| `uscita_204` | 9003 | Uscita 204 - Valvola 3 vie ACS |  |
| `uscita_205` | 9004 | Uscita 205 - Deumidificatore |  |
| `circolatore` | 9006 | Circolatore PDC |  |
| `al00_sonda_esterna` | 9094 | Allarme - Sonda temperatura esterna | diagnostica |
| `al01_sonda_acqua_entrata` | 9095 | Allarme - Sonda acqua entrata | diagnostica |
| `al02_sonda_acqua_uscita` | 9096 | Allarme - Sonda acqua uscita | diagnostica |
| `al03_termostato` | 9097 | Allarme - Termostato | diagnostica |
| `al04_generico` | 9098 | Allarme - Errore generico | diagnostica |
| `al05_sonda_ambiente` | 9099 | Allarme - Sonda temperatura ambiente | diagnostica |
| `al06_sonda_umidita` | 9100 | Allarme - Sonda umidità ambiente | diagnostica |
| `al07_condensa` | 9101 | Allarme - Condensa impianto radiante | diagnostica |
| `al08_surriscaldamento` | 9102 | Allarme - Surriscaldamento impianto radiante | diagnostica |
| `al09_bassa_portata` | 9103 | Allarme - Bassa portata | diagnostica |

### Parametri (`number`) — 55

| Entità | Registro | Range | Step | Unità | Descrizione | Note |
| --- | --- | --- | --- | --- | --- | --- |
| `setpoint_comfort` | 16439 | 15 – 30 | 0.5 | °C | Setpoint temperatura comfort |  |
| `c503_attenuazione` | 16441 | 1 – 10 | 0.5 | °C | Attenuazione - Riduzione temperatura |  |
| `c504_differenziale_ambiente` | 16442 | 0.1 – 2 | 0.1 | °C | Differenziale temperatura ambiente | S, disabilitata |
| `setpoint_heat_p1` | 16443 | 14 – 40 | 0.5 | °C | Heat P1 - Temperatura |  |
| `setpoint_heat_p2` | 16445 | 14 – 40 | 0.5 | °C | Heat P2 - Temperatura |  |
| `setpoint_heat_p3` | 16447 | 14 – 40 | 0.5 | °C | Heat P3 - Temperatura |  |
| `setpoint_heat_p4` | 16449 | 14 – 40 (≤ `setpoint_heat_p3`) | 0.5 | °C | Heat P4 - Temperatura |  |
| `setpoint_cool_p1` | 16450 | 10 – 30 | 0.5 | °C | Cool P1 - Temperatura |  |
| `setpoint_cool_p2` | 16452 | 10 – 30 | 0.5 | °C | Cool P2 - Temperatura |  |
| `setpoint_cool_p3` | 16454 | 10 – 30 | 0.5 | °C | Cool P3 - Temperatura |  |
| `setpoint_cool_p4` | 16456 | 10 (≥ `setpoint_cool_p3`) – 30 | 0.5 | °C | Cool P4 - Temperatura |  |
| `c519_f1_potenza` | 16458 | 0 – 11 | 1 | – | Fascia F1 - Potenza massima compressore |  |
| `c521_f2_potenza` | 16460 | 0 – 11 | 1 | – | Fascia F2 - Potenza massima compressore |  |
| `c523_f3_potenza` | 16462 | 0 – 11 | 1 | – | Fascia F3 - Potenza massima compressore |  |
| `c525_f4_potenza` | 16464 | 0 – 11 | 1 | – | Fascia F4 - Potenza massima compressore |  |
| `c553_cc_heat_max` | 16466 | -10 (≥ `c554_cc_heat_no`) – 20 | 0.5 | °C | Curva climatica risc. - T esterna riduzione massima | S |
| `c554_cc_heat_no` | 16467 | -10 – 10 | 0.5 | °C | Curva climatica risc. - T esterna nessuna riduzione | S |
| `c555_cc_heat_riduzione` | 16468 | -15 – -2 | 0.5 | °C | Curva climatica risc. - Riduzione massima | S |
| `c556_cc_cool_no` | 16469 | 15 – 35 | 0.5 | °C | Curva climatica raffr. - T esterna nessuna riduzione | S |
| `c557_cc_cool_max` | 16470 | 15 – 35 (≤ `c556_cc_cool_no`) | 0.5 | °C | Curva climatica raffr. - T esterna riduzione massima | S |
| `c558_cc_cool_riduzione` | 16471 | 0 – 15 | 0.5 | °C | Curva climatica raffr. - Riduzione massima | S |
| `c560_offset_dewpoint` | 16472 | -10 – 10 | 0.5 | °C | Offset dewpoint ambiente | S, disabilitata |
| `c562_acqua_fredda_min` | 16474 | 12 – 25 | 0.5 | °C | Temperatura minima acqua fredda (fissa) | S, disabilitata |
| `c563_acqua_calda_max` | 16475 | 30 – 50 | 0.5 | °C | Temperatura massima acqua calda radiante | S, disabilitata |
| `c564_setpoint2_heat` | 16476 | 10 – 60 | 0.5 | °C | Setpoint 2 riscaldamento (fancoil) | S, disabilitata |
| `c565_setpoint2_cool` | 16477 | 5 – 25 | 0.5 | °C | Setpoint 2 raffrescamento (fancoil) | S, disabilitata |
| `c603_differenziale_eco` | 16481 | 2 – 8 | 0.5 | °C | ECO - Differenziale uscita | S, disabilitata |
| `c606_saggio_circolatore` | 16484 | 2 – 30 | 1 | min | Tempo saggio circolatore | S, disabilitata |
| `acs_temp1` | 16493 | 10 – 55 | 0.5 | °C | ACS - Temperatura fascia 1 |  |
| `acs_temp2` | 16495 | 10 – 55 | 0.5 | °C | ACS - Temperatura fascia 2 |  |
| `acs_mantenimento` | 16496 | 10 – 55 | 0.5 | °C | ACS - Temperatura mantenimento |  |
| `c705_acs_differenziale` | 16497 | 0.5 – 15 | 0.5 | °C | ACS - Differenziale mantenimento | S, disabilitata |
| `c706_acs_target_modulazione` | 16498 | 45 – 60 | 0.5 | °C | ACS - Target acqua modulazione |  |
| `c707_acs_velocita` | 16499 | 1 – 60 | 0.5 | °C/h | ACS - Velocità riscaldamento accumulo | S, disabilitata |
| `c708_resistenza_ritardo` | 16500 | 0 – 120 | 1 | min | Resistenza ACS - Ritardo attivazione | S, disabilitata |
| `c709_resistenza_set` | 16501 | 10 – 70 | 0.5 | °C | Resistenza ACS - Temperatura set | S, disabilitata |
| `c714_antilegionella_giorni` | 16506 | 0 – 30 | 1 | d | Antilegionella - Intervallo giorni | S, disabilitata |
| `c715_antilegionella_temp` | 16507 | 50 – 70 | 0.5 | °C | Antilegionella - Temperatura | S, disabilitata |
| `c716_antilegionella_durata` | 16508 | 1 – 30 | 1 | min | Antilegionella - Durata | S, disabilitata |
| `c801_set_dewpoint` | 16514 | 5 – 90 | 0.5 | – | Set dewpoint ambiente |  |
| `c802_diff_dewpoint` | 16515 | 0.5 – 20 | 0.5 | – | Differenziale set dewpoint | S, disabilitata |
| `c803_diff_setpoint_powerboost` | 16516 | 0.5 (≥ `c802_diff_dewpoint`) – 10 | 0.5 | °C | Differenziale SetPoint PowerBoost |  |
| `c901_gen_t_esterna` | 16520 | -15 – 20 | 0.5 | °C | Generatore secondario - T esterna attivazione | S, disabilitata |
| `c902_gen_differenziale` | 16521 | 1 – 30 | 0.5 | °C | Generatore secondario - Differenziale | S, disabilitata |
| `c903_gen_periodo` | 16522 | 15 – 120 | 1 | min | Generatore secondario - Periodo valutazione | S, disabilitata |
| `c904_prezzo_energia` | 16523 | 0 – 1 | 0.01 | EUR/kWh | Prezzo energia elettrica | S, disabilitata |
| `c905_prezzo_generatore` | 16524 | 0 – 1 | 0.01 | EUR/kWh | Prezzo energia generatore secondario | S, disabilitata |
| `c906_efficienza_generatore` | 9048 | 0 – 100 | 1 | % | Efficienza generatore secondario | S, disabilitata |
| `c001_antigelo_t_aria` | 16526 | -10 – 10 | 0.5 | °C | Antigelo - T aria attivazione circolatore | S, disabilitata |
| `c002_antigelo_t_acqua_1` | 16527 | -10 – 6 | 0.5 | °C | Antigelo - T acqua primo livello | S, disabilitata |
| `c003_antigelo_t_acqua_2` | 16528 | -15 – 1 | 0.5 | °C | Antigelo - T acqua secondo livello | S, disabilitata |
| `c004_antigelo_differenziale` | 16529 | 1 – 10 | 0.5 | °C | Antigelo - Differenziale | S, disabilitata |
| `c005_antigelo_target` | 16530 | 5 – 30 | 0.5 | °C | Antigelo - Target acqua | S, disabilitata |
| `c126_fattore_potenza_termica` | 16436 | 0.5 – 1.5 | 0.01 | – | Fattore correzione potenza termica | S, disabilitata |
| `c301_potenza_minima_calcolo` | 16534 | 200 – 1000 | 10 | W | Potenza minima per calcolo resa | S, disabilitata |

### Orari (`time`) — 14

| Entità | Registro | Range | Descrizione | Note |
| --- | --- | --- | --- | --- |
| `c500_comfort_inizio` | 16438 | 00:00 – 23:59 (≤ `c502_attenuazione_inizio`) | Comfort - Ora inizio |  |
| `c502_attenuazione_inizio` | 16440 | 00:00 (≥ `c500_comfort_inizio`) – 23:59 | Attenuazione - Ora inizio |  |
| `c506_heat_p2_ora` | 16444 | 00:00 – 10:00 | Heat P2 - Ora |  |
| `c508_heat_p3_ora` | 16446 | 10:00 – 15:00 | Heat P3 - Ora |  |
| `c510_heat_p4_ora` | 16448 | 00:00 (≥ `c508_heat_p3_ora`) – 22:00 | Heat P4 - Ora |  |
| `c513_cool_p2_ora` | 16451 | 00:00 – 10:00 | Cool P2 - Ora |  |
| `c515_cool_p3_ora` | 16453 | 10:00 – 15:00 | Cool P3 - Ora |  |
| `c517_cool_p4_ora` | 16455 | 00:00 (≥ `c515_cool_p3_ora`) – 22:00 | Cool P4 - Ora |  |
| `c520_f2_ora` | 16459 | 00:00 – 23:59 (≤ `c522_f3_ora`) | Fascia F2 - Ora inizio |  |
| `c522_f3_ora` | 16461 | 00:00 (≥ `c520_f2_ora`) – 23:59 (≤ `c524_f4_ora`) | Fascia F3 - Ora inizio |  |
| `c524_f4_ora` | 16463 | 00:00 (≥ `c522_f3_ora`) – 23:59 | Fascia F4 - Ora inizio |  |
| `c700_acs1_ora` | 16492 | 00:00 – 23:59 (≤ `c702_acs2_ora`) | ACS - Ora fascia 1 |  |
| `c702_acs2_ora` | 16494 | 00:00 (≥ `c700_acs1_ora`) – 23:59 | ACS - Ora fascia 2 |  |
| `c717_antilegionella_ora` | 16509 | 00:00 – 23:59 | Antilegionella - Ora | S, disabilitata |

### Scelte (`select`) — 4

| Entità | Registro | Opzioni | Descrizione | Note |
| --- | --- | --- | --- | --- |
| `c600_riferimento_limitazione` | 16478 | 0=Prelievo dalla rete / 1=Consumo PdC | Limitazione potenza - Riferimento | S |
| `c800_deumidificatore` | 16513 | 0=Connesso alla PdC / 1=Non connesso alla PdC / 2=Deumidificatore + fancoil di rilancio / 3=Fancoil di rilancio | Deumidificatore - Configurazione | S, disabilitata |
| `c900_generatore_secondario` | 16519 | 0=Disabilitato / 1=Alternativa - T esterna / 2=Alternativa - convenienza / 3=Integrazione - T esterna / 4=Integrazione - convenienza | Generatore secondario - Configurazione | S, disabilitata |
| `c426_tipo_off` | 16430 | 0=Off totale / 1=Off con ACS attiva | Tipologia di Off | S, disabilitata |

### Interruttori (`switch`) — 2

| Entità | Registro | Descrizione | Note |
| --- | --- | --- | --- |
| `c561_acqua_fredda_fissa` | 16473 | Temperatura minima acqua fredda fissa | S, disabilitata |
| `c000_antigelo` | 16525 | Antigelo - Abilitazione | S, disabilitata |

### Valori derivati — 4

Calcolati in `derived.py` dai registri letti (nessun indirizzo Modbus).

| Entità | Tipo | Descrizione |
| --- | --- | --- |
| `stato_funzionamento` | `sensor` | Stato funzionamento |
| `compressore_attivo` | `binary_sensor` | Compressore in funzione |
| `allarme_attivo` | `binary_sensor` | Allarme attivo |
| `delta_t_acqua` | `sensor` | Delta T acqua (uscita - entrata) |

---

## Personalizzare i registri

Tutti i registri sono definiti nella lista `MODBUS_REGISTERS` in `const.py`, costruita con piccole funzioni helper (`_temp`, `_set_temp`, `_set_num`, `_time`, `_binary`, `_select`, `_switch`) che producono dizionari con questi campi:

```python
{
    "key": "nome_univoco",          # ID interno
    "name": "Nome HA",              # Nome visualizzato
    "register": 42,                 # Indirizzo Modbus
    "register_type": "input",       # holding | input | coil | discrete_input
    "data_type": "int16",           # int16 | uint16 | int32 | uint32 | float32 | bool
    "scale": 0.1,                   # Fattore di scala
    "offset": 0,                    # Offset post-scala
    "unit": "°C",                   # Unità HA (None se assente)
    "device_class": "temperature",  # Device class HA (None se assente)
    "state_class": "measurement",   # State class HA (None se assente)
    "entity_type": "sensor",        # sensor | binary_sensor | number | select | switch | time
    "writable": False,              # True per holding register scrivibili
    "poll": "fast",                 # fast (misure) | slow (parametri)
    "category": None,               # None | config | diagnostic
    "enabled_default": True,        # False = entità disabilitata finché non la attivi
    "service": False,               # True = parametro protetto da password Service
    # Campi extra per number / time (time: minuti dalla mezzanotte):
    "min_value": 14.0,
    "max_value": 40.0,
    "step": 0.5,
    "min_key": None,                # limite minimo = valore attuale di un altro registro
    "max_key": "setpoint_heat_p3",  # limite massimo = valore attuale di un altro registro
    # Campi extra per select:
    "options": {0: "Off", 1: "On"},
    # Per valori a 32 bit:
    "word_order": "big",            # big | little
}
```

Gli indirizzi non usati della SMART-MT rispondono con valori di riempimento (contatori progressivi) anziché con errori: aggiungi solo registri documentati e verificati.

Dopo ogni modifica riavvia Home Assistant.

---

## Struttura file

```
custom_components/emmeti_mirai/
├── __init__.py          # Setup / teardown entry
├── config_flow.py       # UI Config Flow + Options Flow
├── const.py             # Costanti + MODBUS_REGISTERS (mappa completa)
├── coordinator.py       # DataUpdateCoordinator (polling fast/slow, scritture)
├── derived.py           # Valori calcolati (stato, compressore, allarme, ΔT)
├── entity_base.py       # Classe base condivisa
├── modbus_client.py     # Client Modbus RTU-over-TCP (pymodbus), blocchi, validazione scritture
├── sdm120.py            # Contatore SDM120 opzionale sullo stesso bus (registri e decodifica)
├── sensor.py            # Piattaforma sensor
├── binary_sensor.py     # Piattaforma binary_sensor
├── number.py            # Piattaforma number
├── select.py            # Piattaforma select
├── switch.py            # Piattaforma switch
├── time.py              # Piattaforma time (orari h:min)
├── test_integration.py  # Smoke test offline (+ lettura live opzionale)
├── ha_config/           # Dashboard e package da copiare in <config>/
├── template_manager.py  # Profili setpoint orari (non ancora collegato all'integrazione)
├── hourly_setpoints.py  # HourlySetpoints (non ancora collegato all'integrazione)
├── brand/               # Logo e icona Emmeti (mostrati da Home Assistant ≥ 2026.3)
├── manifest.json        # Metadati integrazione
├── strings.json         # Stringhe UI (en)
└── translations/
    ├── en.json
    └── it.json
```

---

## Dipendenze

- `pymodbus >= 3.0` — non è dichiarata in `manifest.json` (`requirements: []`): viene usata la versione già inclusa in Home Assistant per l'integrazione Modbus core.

---

## Licenza

MIT

Il logo Emmeti in `brand/` è un marchio di Emmeti, non è coperto dalla licenza MIT e serve solo a identificare il prodotto. Questa integrazione non è un prodotto ufficiale Emmeti.
