# Emmeti Mirai Development Guide

Questo documento descrive come contribuire e sviluppare l'integrazione Emmeti Mirai.

## Versioning

Questo progetto segue [Semantic Versioning](https://semver.org/):

- **MAJOR**: Breaking changes
- **MINOR**: New features backwards compatible
- **PATCH**: Bug fixes

Formato: `vMAJOR.MINOR.PATCH`

Esempi: `v1.0.0`, `v1.1.0`, `v1.0.1`

## Git Tags

### Creazione di un nuovo tag

```bash
git tag -a v1.0.0 -m "Release version 1.0.0"
git push origin v1.0.0
```

### Listing tags

```bash
git tag -l
git log --oneline --all --decorate
```

### Bump versione

1. Aggiorna `manifest.json` → `version`
2. Aggiorna `setup.py` → `version`
3. Aggiorna `pyproject.toml` → `version`
4. Aggiorna `CHANGELOG.md`
5. Commit: `git commit -m "Bump version to v1.x.x"`
6. Tag: `git tag -a vX.X.X -m "Release version X.X.X"`
7. Push: `git push origin main && git push origin vX.X.X`

## Struttura del progetto

```
H:\Emmeti_Mirai/
├── __init__.py                      # Integrazione HA
├── manifest.json                    # Versione HA
├── const.py                         # Registri Modbus
├── config_flow.py                   # UI configurazione
├── coordinator.py                   # Coordinator HA (polling fast/slow, scritture)
├── derived.py                       # Valori calcolati (stato, compressore, allarme, ΔT)
├── modbus_client.py                 # Client Modbus RTU-over-TCP
├── sensor.py
├── binary_sensor.py
├── number.py
├── select.py
├── switch.py
├── time.py                          # Piattaforma time (orari h:min)
├── entity_base.py
├── test_integration.py
├── ha_config/
│   ├── dashboards/emmeti_mirai.yaml # Dashboard "Pompa di calore"
│   └── packages/emmeti_mirai.yaml   # Ottimizzazione FV, kWh, COP
├── icons/
│   └── emmeti_mirai/
│       └── heat_pump.svg            # Icona personalizzata
├── translations/
│   ├── en.json
│   └── it.json
├── strings.json
├── README.md
├── hacs.json
├── .github/
│   └── workflows/
│       └── python-lint.yml          # CI/CD
├── LICENSE                          # MIT
├── CHANGELOG.md                     # Cambiamenti versione
├── README_DEVELOPMENT.md            # Questo file
├── setup.py                         # Setup package
├── pyproject.toml                   # Configurazione progetto
└── .gitignore                       # Git ignore
```

## Releases

### Processo di release

1. **Feature branch**: `git checkout -b feature/my-feature`
2. **Commit**: Fai i tuoi cambiamenti
3. **Update docs**: Aggiorna README, CHANGELOG
4. **Bump versione**: vedi sezione "Bump versione"
5. **Pull Request**: (se necessario)
6. **Tag**: Crea il tag per la release
7. **GitHub Release**: Crea una release su GitHub con le note dal CHANGELOG

### Elenco Release/Tag

```bash
git tag -l -n1          # Lista tag con annotazioni
git log --oneline -n 10 # Lista ultimi 10 commit
```

## Testing

`test_integration.py` è uno script di smoke test (non una suite pytest). Importa i moduli come
`emmeti_mirai.*`, quindi va lanciato dalla cartella **padre** di una cartella chiamata `emmeti_mirai`
(es. `custom_components/`), in un ambiente con `homeassistant` e `pymodbus` installati.
**Non lanciare mai Python dalla radice del repo**: `time.py` e `select.py` (piattaforme HA)
nasconderebbero i moduli standard omonimi.

Oltre ai controlli sulla mappa registri, il test riesegue la decodifica su uno snapshot di
registri letto da una EH1015DC-F reale e verifica valori, stati derivati e regole di scrittura.

```bash
python -m emmeti_mirai.test_integration                                  # controlli offline
python -m emmeti_mirai.test_integration --host 192.168.1.100 --port 502 --slave 1   # + lettura reale
```

## Code Style

- **Black**: Formattazione codice
- **isort**: Ordinamento import
- **flake8**: Linting

```bash
black .
isort .
flake8 .
```

## CI/CD

GitHub Actions esegue automaticamente:
- `python-lint.yml`: Flake8, Black, isort checks

## Supporto Versioni

- Python: 3.11+
- Home Assistant: 2024.1+
- pymodbus: 3.0+

## Build Package

```bash
python -m pip install build
python -m build
```

Output in `dist/`

## Publish a PyPI (opzionale in futuro)

```bash
python -m twine upload dist/*
```
