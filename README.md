# Network Checker 3D



<img width="1600" height="655" alt="network-checker-graph" src="https://github.com/user-attachments/assets/2572963f-adac-4961-b8a7-c203119fb720" />
<img width="1600" height="655" alt="network-checker-graph (2)" src="https://github.com/user-attachments/assets/244e2753-0b66-4448-ac98-6c0b49e7ee14" />
<img width="1600" height="655" alt="network-checker-graph (1)" src="https://github.com/user-attachments/assets/b8eb8e56-e64b-44d4-88ef-5e36bcf52a57" />
<img width="1600" height="655" alt="network-checker-graph" src="https://github.com/user-attachments/assets/c5e2d246-328c-4a25-aec0-dea0c81543e4" />



A local-first Windows network topology explorer. It opens immediately with the controller node, then safely enriches the graph in background using the local ARP cache and short, limited TCP checks. It is not an Internet scanner, packet sniffer, or credential tool.

## Run

Double-click `run.bat`. It creates `.venv`, installs the small dependency set, starts Flask, and opens `http://127.0.0.1:5000`.

Only one controller instance is allowed. If port 5000 is already listening, `run.bat` opens the existing dashboard instead of starting a second scanner. To stop it, press `Ctrl+C` in its visible Network Checker console; Flask's reloader is disabled, so it will not spawn a replacement process.

If the controller console is no longer visible, double-click `stop_network_checker.bat`. It finds the process listening on port 5000, stops it, and keeps the confirmation window open.

Alternatively: `python -m pip install -r requirements.txt` then `python app.py`.

## Features

- Interactive Three.js topology: orbit, pan, zoom, labels, selection, focus, trace, search, filters, legends, screenshot, and export.
- Live API polling with incremental node updates; scanning never blocks the browser.
- ARP cache discovery, reachability estimate, lightweight configurable TCP service detection, and service-specific observed edges.
- Local controller CPU/RAM/disk/network metrics through `psutil`; remote resource values are explicitly unavailable unless a future agent supplies them.
- Evidence-based relationships: ARP is device inventory only and does not draw a topology link. The app creates a gateway edge from the Windows routing table, `TCP_CONNECTION` edges only from the local TCP connection table, `SERVICE` edges for successful local TCP probes, and `DOCKER` edges from the local Docker inventory. Every relationship records type, evidence, confidence, state, and last-observed time.
- Optional local Docker container discovery, SQLite snapshots/event history, and JSON/CSV topology export.
- Professional dark dashboard, inspector, events, settings persistence, and keyboard controls (`R`, `F`, `L`, `G`, Space).

## Architecture

- `app.py` — Windows-friendly entrypoint.
- `server/state.py` — thread-safe state, scan orchestration, change events.
- `discovery/providers.py` — optional ARP, ping, services, Docker, local machine metrics.
- `storage/database.py` — SQLite events and topology snapshots in `data/network.db`.
- `web/` — Flask-served Three.js dashboard.

## Configuration

`config.json` contains the scan interval, connection timeout, and a configurable local service port list. The dashboard interval selector persists changes. Scans are deliberately limited to private addresses already present in the local ARP cache; it does not sweep arbitrary ranges.

## History and limitations

Every completed scan is saved locally in SQLite and recent events are shown in the timeline. ARP availability, Docker, reverse DNS, ICMP, and `psutil` are optional. Failures leave the application running and show only observed facts. Remote CPU/GPU information needs a future configured remote agent; this app does not claim it can obtain those values automatically.

Physical topology is not generally available from a normal Windows workstation. LLDP, SNMP, switch MAC tables, and Hyper-V are deliberately represented as unavailable until a suitable future provider obtains that infrastructure evidence. A reachable service or an ARP entry does not imply a physical link. The latency layout uses the most recent ICMP round-trip time only; it is an RTT visualization, not a physical-distance map.

## Troubleshooting

- If port 5000 is in use, stop the process using it or change `app.py`.
- Windows Firewall and device firewalls may hide ping responses or ports; a device can remain `UNKNOWN` even when present in ARP.
- `arp -a` shows recently contacted neighbors, not necessarily every device on the LAN. Use **Scan now** after normal network activity.
- Docker containers appear only when the Docker command line is installed and its daemon is accessible.

## Security notes

Use only on networks you own or administer. No passwords are requested or stored, no packet interception is used, and no brute force, stealth, or exploitation behavior is included.
