// ==============================================================================
// PROJECT SHADOW — AZURE HEAVY COMPUTE VM CLUSTER WITH FULL AGENT INTEGRATION
// File: bicep/azure_heavy_compute_vm.bicep
// Target Region: germanywestcentral | Zero Database Cost on Azure
// Pre-loads: Rust, Sui CLI, Asymptotic Sui Prover, Z3, Belobog,
//            advanced_domain_catalog.json, and shadow-vm-verifier.service
// ==============================================================================
targetScope = 'resourceGroup'

@description('Azure primary deployment region for heavy compute')
param location string = 'germanywestcentral'

@description('Admin username for the Linux VMs')
param adminUsername string = 'shadowadmin'

@description('SSH public key string for VM authentication')
@secure()
param adminSshKey string

@description('Enable Spot burst node VM 3')
param enableSpotVm3 bool = false

@description('Cloud Run ADK Swarm & Apigee API Hub Gateway URL')
param cloudRunSwarmUrl string = 'https://shadow-adk-swarm-303598591671.europe-west3.run.app'

@description('GCP Project ID for BigQuery 12-Node Graph & 5 Knowledge Stores')
param gcpProjectId string = 'shadow-511912'

@description('Azure AI Foundry 500k TPM Model Router Endpoint')
param azureFoundryEndpoint string = 'https://ersin-basar-2009-resource.services.ai.azure.com'

var fullAgentCloudInit = '''
#cloud-config
package_upgrade: true
packages:
  - wireguard
  - wireguard-tools
  - build-essential
  - pkg-config
  - libssl-dev
  - libclang-dev
  - clang
  - cmake
  - z3
  - libz3-dev
  - python3-pip
  - python3-venv
  - git
  - curl
  - jq
write_files:
  - path: /etc/systemd/system/shadow-vm-verifier.service
    permissions: '0644'
    content: |
      [Unit]
      Description=SHADOW Heavy Compute VM Agent Worker Daemon (Belobog + Move Prover + Z3 + BigQuery Graph)
      After=network-online.target
      Wants=network-online.target

      [Service]
      Type=simple
      User=root
      WorkingDirectory=/opt/shadow
      Environment="GOOGLE_CLOUD_PROJECT=shadow-511912"
      Environment="SHADOW_BQ_DATASET=shadow_asi_arch"
      Environment="CLOUDSDK_METRICS_ENVIRONMENT=datacloud.antigravity"
      Environment="CLOUD_RUN_SWARM_URL=https://shadow-adk-swarm-303598591671.europe-west3.run.app"
      Environment="AZURE_FOUNDRY_ENDPOINT=https://ersin-basar-2009-resource.services.ai.azure.com"
      ExecStart=/opt/shadow/.venv/bin/python /opt/shadow/cloud_platform/vm_agent_worker.py --interval-sec 60
      Restart=always
      RestartSec=10

      [Install]
      WantedBy=multi-user.target
runcmd:
  - sysctl -w net.ipv4.ip_forward=1
  - mkdir -p /opt/shadow/external_frameworks /opt/shadow/data/knowledge /opt/shadow/cloud_platform /opt/shadow/src/sui_audit_workflow
  - curl --proto '=https' --tlsv1.2 -sSf https://sh.rustup.rs | sh -s -- -y
  - export PATH="$HOME/.cargo/bin:$PATH"
  - git clone --depth 1 https://github.com/abortfuzz/belobog.git /opt/shadow/external_frameworks/belobog
  - git clone --depth 1 https://github.com/asymptotic-code/sui-prover.git /opt/shadow/external_frameworks/sui-prover
  - python3 -m venv /opt/shadow/.venv
  - /opt/shadow/.venv/bin/pip install --upgrade pip z3-solver google-cloud-bigquery google-cloud-storage requests fastapi pydantic
  - gsutil cp gs://shadow-511912-asi-arch-artifacts/knowledge/advanced_domain_catalog.json /opt/shadow/data/knowledge/advanced_domain_catalog.json || true
  - gsutil cp gs://shadow-511912-asi-arch-artifacts/worker/vm_agent_worker.py /opt/shadow/cloud_platform/vm_agent_worker.py || true
  - systemctl daemon-reload
  - systemctl enable shadow-vm-verifier.service
  - systemctl start shadow-vm-verifier.service
  - echo "SHADOW Hybrid Heavy Framework & Agent Node Ready" > /etc/shadow_node_ready
'''

// 1. Virtual Network & WireGuard Bridge to GCP
module network 'modules/vnet-wireguard-gcp.bicep' = {
  name: 'shadowVnetWireguardDeploy'
  params: {
    location: location
  }
}

// 2. Primary Heavy Verification VM 1 (Belobog + Sui Prover + Z3 + systemd Agent Worker)
resource pipVm1 'Microsoft.Network/publicIPAddresses@2023-09-01' = {
  name: 'pip-shadow-vm1-prover'
  location: location
  sku: {
    name: 'Standard'
  }
  properties: {
    publicIPAllocationMethod: 'Static'
  }
}

resource nicVm1 'Microsoft.Network/networkInterfaces@2023-09-01' = {
  name: 'nic-shadow-vm1-prover'
  location: location
  properties: {
    ipConfigurations: [
      {
        name: 'ipconfig1'
        properties: {
          privateIPAllocationMethod: 'Dynamic'
          subnet: {
            id: network.outputs.subnetId
          }
          publicIPAddress: {
            id: pipVm1.id
          }
        }
      }
    ]
  }
}

resource vm1Prover 'Microsoft.Compute/virtualMachines@2023-09-01' = {
  name: 'vm-shadow-prover-01'
  location: location
  tags: {
    Project: 'SHADOW'
    Role: 'Belobog-SuiProver-Z3-AgentWorker'
    GcpProject: gcpProjectId
    SwarmUrl: cloudRunSwarmUrl
    FoundryEndpoint: azureFoundryEndpoint
  }
  properties: {
    hardwareProfile: {
      vmSize: 'Standard_D8s_v5' // 8 vCPU, 32 GB RAM
    }
    osProfile: {
      computerName: 'vm-shadow-prover-01'
      adminUsername: adminUsername
      linuxConfiguration: {
        disablePasswordAuthentication: true
        ssh: {
          publicKeys: [
            {
              path: '/home/${adminUsername}/.ssh/authorized_keys'
              keyData: adminSshKey
            }
          ]
        }
      }
      customData: base64(fullAgentCloudInit)
    }
    storageProfile: {
      imageReference: {
        publisher: 'Canonical'
        offer: 'ubuntu-24_04-lts'
        sku: 'server'
        version: 'latest'
      }
      osDisk: {
        name: 'osdisk-shadow-prover-01'
        caching: 'ReadWrite'
        createOption: 'FromImage'
        diskSizeGB: 256
        managedDisk: {
          storageAccountType: 'Premium_LRS'
        }
      }
    }
    networkProfile: {
      networkInterfaces: [
        {
          id: nicVm1.id
        }
      ]
    }
  }
}

// 3. Full Cluster Module (VM 2 PARALLAX Fork & Optional VM 3 Spot Burst)
module vmCluster 'modules/vm-verification-cluster.bicep' = {
  name: 'shadowHeavyComputeVmClusterDeploy'
  params: {
    location: location
    subnetId: network.outputs.subnetId
    adminUsername: adminUsername
    adminSshKey: adminSshKey
    enableSpotVm3: enableSpotVm3
  }
}

output vnetId string = network.outputs.vnetId
output subnetId string = network.outputs.subnetId
output vm1ProverPrivateIp string = nicVm1.properties.ipConfigurations[0].properties.privateIPAddress
output vm1ProverPublicIp string = pipVm1.properties.ipAddress
output vm2ParallaxPrivateIp string = vmCluster.outputs.vm2ParallaxPrivateIp
output vm2ParallaxPublicIp string = vmCluster.outputs.vm2ParallaxPublicIp
output vm3SpotPrivateIp string = vmCluster.outputs.vm3SpotPrivateIp
output systemdServiceUnit string = 'shadow-vm-verifier.service'
