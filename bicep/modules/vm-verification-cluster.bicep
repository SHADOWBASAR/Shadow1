@description('Azure region for the VM cluster')
param location string = resourceGroup().location

@description('Subnet ID for VM deployment')
param subnetId string

@description('Admin username for the Linux VMs')
param adminUsername string = 'shadowadmin'

@description('SSH public key data for VM authentication')
@secure()
param adminSshKey string

@description('Flag to enable VM 3 Spot Burst Node')
param enableSpotVm3 bool = false

var cloudInitScript = '''
#cloud-config
package_upgrade: true
packages:
  - wireguard
  - wireguard-tools
  - build-essential
  - pkg-config
  - libssl-dev
  - clang
  - cmake
  - python3-pip
  - python3-venv
  - git
  - curl
runcmd:
  - echo "SHADOW Hybrid Heavy Framework Node Initialized" > /etc/shadow_node_ready
  - sysctl -w net.ipv4.ip_forward=1
'''

// --- VM 1: Heavy Formal Prover Node (Belobog + Move Prover + Z3/cvc5) ---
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
            id: subnetId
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
      customData: base64(cloudInitScript)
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
        diskSizeGB: 128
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

// --- VM 2: PARALLAX sui-fork Simulation & Rust Controller Node ---
resource pipVm2 'Microsoft.Network/publicIPAddresses@2023-09-01' = {
  name: 'pip-shadow-vm2-parallax'
  location: location
  sku: {
    name: 'Standard'
  }
  properties: {
    publicIPAllocationMethod: 'Static'
  }
}

resource nicVm2 'Microsoft.Network/networkInterfaces@2023-09-01' = {
  name: 'nic-shadow-vm2-parallax'
  location: location
  properties: {
    ipConfigurations: [
      {
        name: 'ipconfig1'
        properties: {
          privateIPAllocationMethod: 'Dynamic'
          subnet: {
            id: subnetId
          }
          publicIPAddress: {
            id: pipVm2.id
          }
        }
      }
    ]
  }
}

resource vm2Parallax 'Microsoft.Compute/virtualMachines@2023-09-01' = {
  name: 'vm-shadow-parallax-02'
  location: location
  properties: {
    hardwareProfile: {
      vmSize: 'Standard_D8s_v5' // 8 vCPU, 32 GB RAM
    }
    osProfile: {
      computerName: 'vm-shadow-parallax-02'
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
      customData: base64(cloudInitScript)
    }
    storageProfile: {
      imageReference: {
        publisher: 'Canonical'
        offer: 'ubuntu-24_04-lts'
        sku: 'server'
        version: 'latest'
      }
      osDisk: {
        name: 'osdisk-shadow-parallax-02'
        caching: 'ReadWrite'
        createOption: 'FromImage'
        diskSizeGB: 128
        managedDisk: {
          storageAccountType: 'Premium_LRS'
        }
      }
    }
    networkProfile: {
      networkInterfaces: [
        {
          id: nicVm2.id
        }
      ]
    }
  }
}

// --- VM 3: Optional Spot Burst Verification Node ---
resource pipVm3 'Microsoft.Network/publicIPAddresses@2023-09-01' = if (enableSpotVm3) {
  name: 'pip-shadow-vm3-spot'
  location: location
  sku: {
    name: 'Standard'
  }
  properties: {
    publicIPAllocationMethod: 'Static'
  }
}

resource nicVm3 'Microsoft.Network/networkInterfaces@2023-09-01' = if (enableSpotVm3) {
  name: 'nic-shadow-vm3-spot'
  location: location
  properties: {
    ipConfigurations: [
      {
        name: 'ipconfig1'
        properties: {
          privateIPAllocationMethod: 'Dynamic'
          subnet: {
            id: subnetId
          }
          publicIPAddress: {
            id: pipVm3!.id
          }
        }
      }
    ]
  }
}

resource vm3Spot 'Microsoft.Compute/virtualMachines@2023-09-01' = if (enableSpotVm3) {
  name: 'vm-shadow-spot-03'
  location: location
  properties: {
    priority: 'Spot'
    evictionPolicy: 'Deallocate'
    hardwareProfile: {
      vmSize: 'Standard_D16s_v5' // 16 vCPU, 64 GB RAM
    }
    osProfile: {
      computerName: 'vm-shadow-spot-03'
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
      customData: base64(cloudInitScript)
    }
    storageProfile: {
      imageReference: {
        publisher: 'Canonical'
        offer: 'ubuntu-24_04-lts'
        sku: 'server'
        version: 'latest'
      }
      osDisk: {
        name: 'osdisk-shadow-spot-03'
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
          id: nicVm3!.id
        }
      ]
    }
  }
}

output vm1ProverPrivateIp string = nicVm1.properties.ipConfigurations[0].properties.privateIPAddress
output vm1ProverPublicIp string = pipVm1.properties.ipAddress
output vm2ParallaxPrivateIp string = nicVm2.properties.ipConfigurations[0].properties.privateIPAddress
output vm2ParallaxPublicIp string = pipVm2.properties.ipAddress
output vm3SpotPrivateIp string = enableSpotVm3 ? nicVm3!.properties.ipConfigurations[0].properties.privateIPAddress : 'disabled'
output vm3SpotPublicIp string = enableSpotVm3 ? pipVm3!.properties.ipAddress : 'disabled'
