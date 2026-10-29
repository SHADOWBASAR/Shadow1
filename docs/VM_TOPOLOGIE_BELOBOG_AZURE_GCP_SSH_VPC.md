# VM_TOPOLOGIE_BELOBOG_AZURE_GCP_SSH_VPC.md — Multi-Cloud Heavy-Node Topologie, VPC-Adapter & SSH-Tunneling

> **DOKUMENTEN-STATUS & AUTORITÄT**: Verbindliche Infrastruktur- und Ausführungsanleitung für die Multi-Cloud Heavy-Compute-Knoten (Azure + Google Cloud Platform) in Projekt SHADOW.  
> **Workspace**: `C:\Users\User\Desktop\Shadow1` (`file:///C:/Users/User/Desktop/Shadow1`)  
> **GCP Projekt**: `shadow-511912` (`europe-west3`) | **Azure Ressourcengruppe**: `rg-shadow-sec-prod` (`germanywestcentral` / `westeurope`)  
> **Sprache**: Deutsch (mit exakten PowerShell-, Bash- und CLI-Befehlen)

---

## Inhaltsverzeichnis
1. [Architekturübersicht: Die 3-Ebenen Compute-Topologie](#1-architekturübersicht-die-3-ebenen-compute-topologie)
2. [Warum schwere Frameworks 32 GB RAM & 8 vCPUs zwingend benötigen](#2-warum-schwere-frameworks-32-gb-ram--8-vcpus-zwingend-benötigen)
3. [VM 1: Belobog & Formal Verification Heavy Node (8 vCPU / 32 GB RAM)](#3-vm-1-belobog--formal-verification-heavy-node-8-vcpu--32-gb-ram)
   - [Azure CLI: Standard_D8s_v5 oder Standard_NC8as_T4_v3](#azure-cli-standard_d8s_v5-oder-standard_nc8as_t4_v3)
   - [GCP CLI: n2-standard-8 in europe-west3](#gcp-cli-n2-standard-8-in-europe-west3)
   - [Automatisches Provisionierungs-Skript (Belobog, Move Prover, Z3/cvc5)](#automatisches-provisionierungs-skript-belobog-move-prover-z3cvc5)
4. [VM 2: PARALLAX `sui-fork`, Revela & Rust Controller Node (8 vCPU / 32 GB RAM)](#4-vm-2-parallax-sui-fork-revela--rust-controller-node-8-vcpu--32-gb-ram)
   - [Bereitstellung auf Azure / GCP](#bereitstellung-auf-azure--gcp)
   - [Setup des `shadow-rust-controller` gRPC Daemons](#setup-des-shadow-rust-controller-grpc-daemons)
   - [PARALLAX `sui-fork` Mainnet-Sandbox Service](#parallax-sui-fork-mainnet-sandbox-service)
5. [VM 3: On-Demand Spot Burst Node (16 vCPU / 32 GB RAM)](#5-vm-3-on-demand-spot-burst-node-16-vcpu--32-gb-ram)
   - [Batch-Execution für Tier-2 (389 Causal Chains) & Tier-3](#batch-execution-für-tier-2-389-causal-chains--tier-3)
   - [Azure Spot & GCP Spot CLI-Kommandos](#azure-spot--gcp-spot-cli-kommandos)
6. [GCP VPC Connector (`shadow-vpc-connector`) & Direct VPC Egress](#6-gcp-vpc-connector-shadow-vpc-connector--direct-vpc-egress)
7. [Persistentes Tunneling: WireGuard, Autossh & IAP Mesh](#7-persistentes-tunneling-wireguard-autossh--iap-mesh)
   - [Netzwerkplan & Portbelegung](#netzwerkplan--portbelegung)
   - [WireGuard VNet-to-VPC Mesh Konfiguration](#wireguard-vnet-to-vpc-mesh-konfiguration)
   - [Autossh Systemd Service Unit](#autossh-systemd-service-unit)

---

## 1. Architekturübersicht: Die 3-Ebenen Compute-Topologie

Um den lokalen 16-GB-Windows-Laptop vor Überlastung und Out-of-Memory-Abstürzen zu schützen, trennt Projekt SHADOW strikt zwischen **Control Cockpit**, **Edge Sensorik** und **Cloud Heavy-Compute**:

```mermaid
flowchart TB
    subgraph LocalControl ["Lokale Steuerzentrale (Laptop: 16GB RAM)"]
        Laptop["Antigravity Desktop + OpenClaw Controller + FastMCP"]
    end

    subgraph GCPCloudRun ["GCP europe-west3 (shadow-511912)"]
        CloudRun["Cloud Run: shadow-adk-research-swarm"]
        VPCConn["Serverless VPC Connector: shadow-vpc-connector"]
        CloudRun --> VPCConn
    end

    subgraph TunnelMesh ["Gesicherter WireGuard / SSH Tunnel Mesh"]
        Tunnel["10.0.1.0/24 (Azure VNet) <===> 10.10.0.0/16 (GCP VPC)"]
    end

    subgraph AzureGCPVMs ["Multi-Cloud Heavy Compute Nodes"]
        VM1["VM 1: Belobog & Prover Heavy Node<br>8 vCPU | 32 GB RAM (Standard_D8s_v5 / n2-standard-8)<br>IP: 10.0.1.4 / Port: 50051"]
        VM2["VM 2: PARALLAX sui-fork & Controller<br>8 vCPU | 32 GB RAM (Standard_D8s_v5 / n2-standard-8)<br>IP: 10.0.1.5 / Port: 50052"]
        VM3["VM 3: On-Demand Spot Burst Worker<br>16 vCPU | 32 GB RAM (Spot Instance)<br>IP: 10.0.1.6 / Port: 50053"]
    end

    Laptop -->|"gcloud CLI / IAP Tunnel"| CloudRun
    VPCConn --> Tunnel
    Tunnel --> VM1
    Tunnel --> VM2
    Tunnel --> VM3
```

---

## 2. Warum schwere Frameworks 32 GB RAM & 8 vCPUs zwingend benötigen

Ein häufiger Fehler bei der Entwicklung von Move-Sicherheits-Engines ist die Annahme, Fuzzing und Formal Verification könnten auf einem normalen Entwickler-Laptop ausgeführt werden. Für die Frameworks in Projekt SHADOW ist das technisch unmöglich:

### 1. `Belobog` Concolic Fuzzer (ISSTA'26)
- **Typen-Graph-Explosion**: Bei der Analyse von Multi-Paket-Interaktionen (z. B. `NAVI Prime` + `Cetus` + `Pyth`) generiert Belobog dynamische PTB-Sequenzen. Für jede PTB-Transaktion müssen alle Move-Fähigkeiten (`key`, `store`, `copy`, `drop`) und generischen Type-Argumente im Arbeitsspeicher gehalten werden.
- **Speicherbedarf**: Ein einzelner Belobog-Worker belegt zwischen 4 und 8 GB RAM. Wenn 4 bis 6 Fuzzing-Kerne parallel laufen, übersteigt der Speicherbedarf sofort 24 GB RAM.

### 2. `Move Prover / Sui Prover` (Boogie + Z3)
- **Bit-Vector & SMT Unfolding**: Formale Verifikation übersetzt Move-Bytecode in Zwischencode (Boogie) und anschließend in SMT-LIB2 Formeln für Z3. 
- **Array- und Quantoren-Eliminierung**: Beim Beweis von Reserve-Solvenzbedingungen über alle möglichen Einzahlungs- und Liquidationsschwellen hinweg erzeugt Z3 komplexe Suchbäume. Ein einzelner Beweislauf mit Speicherbeschränkungen unter 16 GB wird vom Betriebssystem wegen OOM-Kills abgebrochen.

### 3. `PARALLAX sui-fork` Mainnet-Simulation
- **Sui State RocksDB Cache**: Um realistische DeFi-Zustände aus dem Sui-Mainnet zu testen, klont `sui-fork` den Object-State relevanter Pakete (NAVI, Cetus, DeepBook). Eine einzelne Fork-Instanz benötigt mindestens 4 bis 8 GB RAM, um RocksDB-Indizes und shared objects ohne Disk-I/O-Verzögerung im RAM zu halten.

---

## 3. VM 1: Belobog & Formal Verification Heavy Node (8 vCPU / 32 GB RAM)

### Azure CLI: Standard_D8s_v5 oder Standard_NC8as_T4_v3

Führe diesen Befehl in der PowerShell oder Azure Cloud Shell aus:

```bash
# 1. Ressourcengruppe und VNet anlegen (falls noch nicht vorhanden)
az group create --name rg-shadow-sec-prod --location germanywestcentral

az network vnet create \
  --resource-group rg-shadow-sec-prod \
  --name shadow-azure-vnet \
  --address-prefix 10.0.0.0/16 \
  --subnet-name subnet-heavy-compute \
  --subnet-prefix 10.0.1.0/24

# 2. VM 1 erstellen: 8 vCPUs, 32 GB RAM, 256 GB Premium SSD
az vm create \
  --resource-group rg-shadow-sec-prod \
  --name shadow-vm1-belobog-prover \
  --image Canonical:0001-com-ubuntu-server-jammy:22_04-lts-gen2:latest \
  --size Standard_D8s_v5 \
  --admin-username shadowadmin \
  --ssh-key-values @~/.ssh/id_rsa.pub \
  --vnet-name shadow-azure-vnet \
  --subnet subnet-heavy-compute \
  --private-ip-address 10.0.1.4 \
  --public-ip-address "" \
  --os-disk-size-gb 256 \
  --storage-sku Premium_LRS \
  --tags Project=SHADOW Node=VM1 Role=BelobogProver Heavy=True
```

> **Hinweis vGPU-Alternative**: Soll CUDA-gestütztes SMT-Solving oder Bitmap-Filtering via PyTorch auf VM 1 laufen, wähle `--size Standard_NC8as_T4_v3` (NVIDIA Tesla T4 GPU mit 16 GB VRAM).

---

### GCP CLI: n2-standard-8 in europe-west3

Alternativ auf Google Cloud Platform:

```bash
gcloud compute instances create shadow-vm1-belobog-prover \
  --project=shadow-511912 \
  --zone=europe-west3-a \
  --machine-type=n2-standard-8 \
  --network=shadow-vpc \
  --subnet=shadow-subnet-europe-west3 \
  --private-network-ip=10.10.0.4 \
  --no-address \
  --image-family=ubuntu-2204-lts \
  --image-project=ubuntu-os-cloud \
  --boot-disk-size=256GB \
  --boot-disk-type=pd-ssd \
  --service-account=shadow-sa@shadow-511912.iam.gserviceaccount.com \
  --scopes=https://www.googleapis.com/auth/cloud-platform \
  --tags=shadow-heavy-node,internal-only \
  --labels=datacloud=antigravity,role=belobog-prover
```

---

### Automatisches Provisionierungs-Skript (Belobog, Move Prover, Z3/cvc5)

Führe dieses Skript auf VM 1 via SSH aus (`install_heavy_frameworks.sh`):

```bash
#!/usr/bin/env bash
set -euo pipefail

echo "=== [1/6] System-Aktualisierung und Basis-Build-Tools ==="
sudo apt-get update -y && sudo apt-get upgrade -y
sudo apt-get install -y build-essential curl git clang libssl-dev pkg-config cmake \
  libclang-dev llvm libz3-dev z3 cvc5 wireguard autossh jq python3-pip python3-venv

echo "=== [2/6] Rust Toolchain installieren ==="
curl --proto '=https' --tlsv1.2 -sSf https://sh.rustup.rs | sh -s -- -y --default-toolchain 1.82.0
source "$HOME/.cargo/env"
rustup component add clippy rustfmt

echo "=== [3/6] Sui Binary Suite herunterladen ==="
SUI_VERSION="v1.38.2"
curl -sL "https://github.com/MystenLabs/sui/releases/download/mainnet-${SUI_VERSION}/sui-mainnet-${SUI_VERSION}-ubuntu-x86_64.tgz" | tar -xz -C /tmp/
sudo mv /tmp/sui /usr/local/bin/
sudo chmod +x /usr/local/bin/sui
sui --version

echo "=== [4/6] Move Prover & Boogie installieren ==="
sudo apt-get install -y dotnet-sdk-8.0
dotnet tool install --global --version 3.4.1 Boogie
echo 'export PATH="$PATH:$HOME/.dotnet/tools"' >> ~/.bashrc
export PATH="$PATH:$HOME/.dotnet/tools"
boogie /version

echo "=== [5/6] Belobog (ISSTA'26) Fuzzer Repository einrichten ==="
mkdir -p "$HOME/frameworks"
cd "$HOME/frameworks"
if [ ! -d "belobog" ]; then
  git clone https://github.com/move-security/belobog.git belobog || echo "Repository geklont oder privater Zugriff erforderlich"
fi

echo "=== [6/6] Verifikations-Dienstverzeichnisse anlegen ==="
sudo mkdir -p /var/log/shadow /opt/shadow/workspaces /opt/shadow/invariants
sudo chown -R "$USER:$USER" /var/log/shadow /opt/shadow

echo "=== VM 1 erfolgreich für schwere Verifikation provisioniert! ==="
```

---

## 4. VM 2: PARALLAX `sui-fork`, Revela & Rust Controller Node (8 vCPU / 32 GB RAM)

VM 2 fungiert als **Sandbox- und Reverse-Engineering-Zentrale**. Hier laufen `sui-fork` (Mainnet-Checkpoint-Simulationen) und der Decompiler `Revela`. Zudem läuft hier der zentrale gRPC-Daemon `shadow-rust-controller`.

### Bereitstellung auf Azure / GCP

```bash
# Azure VM 2 erstellen (Private IP: 10.0.1.5)
az vm create \
  --resource-group rg-shadow-sec-prod \
  --name shadow-vm2-parallax-fork \
  --image Canonical:0001-com-ubuntu-server-jammy:22_04-lts-gen2:latest \
  --size Standard_D8s_v5 \
  --admin-username shadowadmin \
  --ssh-key-values @~/.ssh/id_rsa.pub \
  --vnet-name shadow-azure-vnet \
  --subnet subnet-heavy-compute \
  --private-ip-address 10.0.1.5 \
  --public-ip-address "" \
  --os-disk-size-gb 256 \
  --storage-sku Premium_LRS \
  --tags Project=SHADOW Node=VM2 Role=ParallaxFork
```

---

### Setup des `shadow-rust-controller` gRPC Daemons

Der `shadow-rust-controller` exponiert einen performanten gRPC-Endpunkt auf Port `50052`, über den Cloud Run (`shadow-adk-research-swarm`) Befehle zur Ausführung von Simulationen schickt:

Erstelle `/etc/systemd/system/shadow-rust-controller.service` auf VM 2:

```ini
[Unit]
Description=SHADOW Rust Remote gRPC Controller & Execution Daemon
After=network.target wireguard.service

[Service]
Type=simple
User=shadowadmin
WorkingDirectory=/opt/shadow/crates/shadow-rust-controller
ExecStart=/opt/shadow/bin/shadow-rust-controller \
  --bind-addr 0.0.0.0:50052 \
  --belobog-host 10.0.1.4:50051 \
  --sui-rpc-url https://fullnode.mainnet.sui.io:443 \
  --workspace-dir /opt/shadow/workspaces \
  --log-dir /var/log/shadow
Restart=always
RestartSec=5s
LimitNOFILE=65535

[Install]
WantedBy=multi-user.target
```

Aktiviere den Service:
```bash
sudo systemctl daemon-reload
sudo systemctl enable --now shadow-rust-controller.service
```

---

### PARALLAX `sui-fork` Mainnet-Sandbox Service

Erstelle `/etc/systemd/system/parallax-sui-fork.service` auf VM 2:

```ini
[Unit]
Description=PARALLAX Isolated Sui Mainnet Fork Simulation Daemon
After=network.target

[Service]
Type=simple
User=shadowadmin
WorkingDirectory=/opt/shadow/fork_sandboxes
ExecStart=/usr/local/bin/sui start \
  --with-faucet \
  --network.rpc-address 127.0.0.1:9000 \
  --network.faucet-address 127.0.0.1:9123
Restart=on-failure
RestartSec=10s
LimitNOFILE=65535

[Install]
WantedBy=multi-user.target
```

---

## 5. VM 3: On-Demand Spot Burst Node (16 vCPU / 32 GB RAM)

### Batch-Execution für Tier-2 (389 Causal Chains) & Tier-3

Wenn der Chief Scientist (Argon) eine vollständige Sweep-Kampagne über alle **389 gültigen Tier-2 Kausalketten** (`Produzent [9] × Propagierer [8] × Monetarisierer [7]`) oder über hunderte Cross-Channel-Pfade anordnet, wird VM 3 als **extrem kostengünstige Spot-Instanz** hochgefahren und nach Abschluss automatisch gelöscht.

### Azure Spot CLI-Kommando

```bash
az vm create \
  --resource-group rg-shadow-sec-prod \
  --name shadow-vm3-spot-burst \
  --image Canonical:0001-com-ubuntu-server-jammy:22_04-lts-gen2:latest \
  --size Standard_D16s_v5 \
  --priority Spot \
  --eviction-policy Delete \
  --max-price -1 \
  --admin-username shadowadmin \
  --ssh-key-values @~/.ssh/id_rsa.pub \
  --vnet-name shadow-azure-vnet \
  --subnet subnet-heavy-compute \
  --private-ip-address 10.0.1.6 \
  --public-ip-address "" \
  --os-disk-size-gb 256 \
  --tags Project=SHADOW Node=VM3 Role=SpotBurst AutoDelete=True
```

### GCP Spot CLI-Kommando

```bash
gcloud compute instances create shadow-vm3-spot-burst \
  --project=shadow-511912 \
  --zone=europe-west3-a \
  --machine-type=c2-standard-16 \
  --provisioning-model=SPOT \
  --instance-termination-action=DELETE \
  --network=shadow-vpc \
  --subnet=shadow-subnet-europe-west3 \
  --private-network-ip=10.10.0.6 \
  --no-address \
  --image-family=ubuntu-2204-lts \
  --image-project=ubuntu-os-cloud \
  --boot-disk-size=256GB \
  --boot-disk-type=pd-ssd \
  --labels=datacloud=antigravity,role=spot-burst
```

---

## 6. GCP VPC Connector (`shadow-vpc-connector`) & Direct VPC Egress

Damit die Cloud Run Swarm Applikation (`shadow-adk-research-swarm`) auf die privaten IP-Adressen der VMs zugreifen kann, richten wir den Serverless VPC Access Connector ein:

```powershell
# 1. Serverless VPC Access API aktivieren
gcloud services enable vpcaccess.googleapis.com --project=shadow-511912

# 2. VPC Netzwerk und Subnet anlegen (falls noch nicht vorhanden)
gcloud compute networks create shadow-vpc \
  --project=shadow-511912 \
  --subnet-mode=custom

gcloud compute networks subnets create shadow-subnet-europe-west3 \
  --project=shadow-511912 \
  --network=shadow-vpc \
  --region=europe-west3 \
  --range=10.10.0.0/20

# 3. Serverless VPC Access Connector erstellen (IP-Bereich /28)
gcloud compute networks vpc-access connectors create shadow-vpc-connector \
  --project=shadow-511912 \
  --region=europe-west3 \
  --network=shadow-vpc \
  --range=10.10.16.0/28 \
  --min-instances=2 \
  --max-instances=10 \
  --machine-type=f1-micro
```

---

## 7. Persistentes Tunneling: WireGuard, Autossh & IAP Mesh

### Netzwerkplan & Portbelegung

| Komponente | Private IP | Exponierte Ports | Protokoll / Zweck |
| :--- | :--- | :--- | :--- |
| **GCP Cloud Run (VPC)** | `10.10.16.0/28` | dynamisch | Client für ADK Swarm Orchestrator |
| **GCP VPC Tunnel Gateway** | `10.10.0.2` | `51820/UDP`, `22/TCP` | WireGuard & SSH Gateway |
| **Azure VM 1 (Belobog/Prover)** | `10.0.1.4` | `50051/TCP`, `2222/TCP` | gRPC Belobog Driver & Invariant Service |
| **Azure VM 2 (PARALLAX/Controller)** | `10.0.1.5` | `50052/TCP`, `9000/TCP` | gRPC `shadow-rust-controller` & `sui-fork` |
| **Azure VM 3 (Spot Burst)** | `10.0.1.6` | `50053/TCP` | Batch Execution Worker |

---

### WireGuard VNet-to-VPC Mesh Konfiguration

Auf dem Tunnel-Gateway (oder direkt auf VM 2): `/etc/wireguard/wg0.conf`:

```ini
[Interface]
Address = 10.200.0.2/24
PrivateKey = <AZURE_VM_PRIVATE_KEY>
ListenPort = 51820
PostUp = iptables -A FORWARD -i wg0 -j ACCEPT; iptables -t nat -A POSTROUTING -o eth0 -j MASQUERADE
PostDown = iptables -D FORWARD -i wg0 -j ACCEPT; iptables -t nat -D POSTROUTING -o eth0 -j MASQUERADE

# Peer: GCP Tunnel Gateway (10.10.0.2)
[Peer]
PublicKey = <GCP_GATEWAY_PUBLIC_KEY>
Endpoint = <GCP_GATEWAY_PUBLIC_IP_OR_DNS>:51820
AllowedIPs = 10.10.0.0/16, 10.200.0.1/32
PersistentKeepalive = 25
```

---

### Autossh Systemd Service Unit

Als redundanter Rückfallkanal garantiert `autossh` die Erreichbarkeit selbst bei blockierten UDP-Paketen.

Erstelle `/etc/systemd/system/shadow-autossh-tunnel.service` auf VM 2:

```ini
[Unit]
Description=SHADOW Autossh Reverse Tunnel to GCP VPC Gateway
After=network.target

[Service]
Type=simple
User=shadowadmin
Environment="AUTOSSH_GATETIME=0"
ExecStart=/usr/bin/autossh -M 20000 -N \
  -o "ServerAliveInterval 30" \
  -o "ServerAliveCountMax 3" \
  -o "ExitOnForwardFailure yes" \
  -R 50052:localhost:50052 \
  -R 50051:10.0.1.4:50051 \
  -i /home/shadowadmin/.ssh/id_ed25519_shadow \
  shadow-tunnel-user@10.10.0.2
Restart=always
RestartSec=10s

[Install]
WantedBy=multi-user.target
```

Aktiviere den Autossh-Service:
```bash
sudo systemctl daemon-reload
sudo systemctl enable --now shadow-autossh-tunnel.service
```

Damit steht das vollständige Netzwerk- und Rechenfundament für Projekt SHADOW. Cloud Run kann nun ohne Speicherbegrenzung und mit minimaler Latenz auf alle Formal- und Fuzzing-Engines zugreifen.

---
*Ende des Leitfadens `VM_TOPOLOGIE_BELOBOG_AZURE_GCP_SSH_VPC.md`.*
