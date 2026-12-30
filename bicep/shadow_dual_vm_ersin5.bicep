targetScope = 'resourceGroup'

@description('VM1 region; separate regional core quota is required for two 8-vCPU VMs.')
param locationVm1 string = 'eastus2'

@description('VM2 region; private global VNet peering connects both nodes.')
param locationVm2 string = 'eastus'

param adminUsername string = 'azureuser'

@secure()
param adminSshKeyVm1 string

@secure()
param adminSshKeyVm2 string

@description('CIDR /32 of the administrator/LAN egress address; no public framework ports.')
param adminSourceIpPrefix string

param vm1Name string = 'shadow-vm1'
param vm2Name string = 'shadow-vm2'
param vm1Size string = 'Standard_E8bds_v6'
param vm2Size string = 'Standard_E8nds_v6'

@minValue(512)
param osDiskSizeGB int = 512

var cloudInitTemplate = '''#cloud-config
package_update: true
package_upgrade: false
packages:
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
  - rsync
  - sqlite3
  - unzip
growpart:
  mode: auto
  devices: ['/']
  ignore_growroot_disabled: false
resize_rootfs: true
write_files:
  - path: /etc/systemd/logind.conf.d/99-shadow-keep-ipc.conf
    permissions: '0644'
    content: |
      [Login]
      RemoveIPC=no
runcmd:
  - mkdir -p /srv/shadow/prod/data/memory /srv/shadow/prod/ipc /srv/shadow/staging /srv/shadow/venvs
  - chown -R __ADMIN_USER__:__ADMIN_USER__ /srv/shadow
  - loginctl enable-linger __ADMIN_USER__
  - echo "SHADOW base VM ready; application deployment is a separate gated step" > /etc/shadow_base_ready
'''

var cloudInit = replace(cloudInitTemplate, '__ADMIN_USER__', adminUsername)

resource nsgVm1 'Microsoft.Network/networkSecurityGroups@2023-09-01' = {
  name: 'nsg-shadow-vm1-ersin5'
  location: locationVm1
  properties: {
    securityRules: [
      {
        name: 'Allow-SSH-Admin-Only'
        properties: {
          priority: 1000
          direction: 'Inbound'
          access: 'Allow'
          protocol: 'Tcp'
          sourcePortRange: '*'
          destinationPortRange: '22'
          sourceAddressPrefix: adminSourceIpPrefix
          destinationAddressPrefix: '*'
        }
      }
    ]
  }
}

resource nsgVm2 'Microsoft.Network/networkSecurityGroups@2023-09-01' = {
  name: 'nsg-shadow-vm2-ersin5'
  location: locationVm2
  properties: {
    securityRules: [
      {
        name: 'Allow-SSH-Admin-Only'
        properties: {
          priority: 1000
          direction: 'Inbound'
          access: 'Allow'
          protocol: 'Tcp'
          sourcePortRange: '*'
          destinationPortRange: '22'
          sourceAddressPrefix: adminSourceIpPrefix
          destinationAddressPrefix: '*'
        }
      }
    ]
  }
}

resource vnetVm1 'Microsoft.Network/virtualNetworks@2023-09-01' = {
  name: 'vnet-shadow-eastus2-ersin5'
  location: locationVm1
  properties: {
    addressSpace: { addressPrefixes: [ '10.41.0.0/16' ] }
    subnets: [
      {
        name: 'snet-shadow'
        properties: {
          addressPrefix: '10.41.1.0/24'
          networkSecurityGroup: { id: nsgVm1.id }
        }
      }
    ]
  }
}

resource vnetVm2 'Microsoft.Network/virtualNetworks@2023-09-01' = {
  name: 'vnet-shadow-eastus-ersin5'
  location: locationVm2
  properties: {
    addressSpace: { addressPrefixes: [ '10.40.0.0/16' ] }
    subnets: [
      {
        name: 'snet-shadow'
        properties: {
          addressPrefix: '10.40.1.0/24'
          networkSecurityGroup: { id: nsgVm2.id }
        }
      }
    ]
  }
}

resource pipVm1 'Microsoft.Network/publicIPAddresses@2023-09-01' = {
  name: 'pip-shadow-vm1-ersin5'
  location: locationVm1
  sku: { name: 'Standard', tier: 'Regional' }
  properties: {
    publicIPAllocationMethod: 'Static'
    publicIPAddressVersion: 'IPv4'
  }
}

resource pipVm2 'Microsoft.Network/publicIPAddresses@2023-09-01' = {
  name: 'pip-shadow-vm2-ersin5'
  location: locationVm2
  sku: { name: 'Standard', tier: 'Regional' }
  properties: {
    publicIPAllocationMethod: 'Static'
    publicIPAddressVersion: 'IPv4'
  }
}

resource nicVm1 'Microsoft.Network/networkInterfaces@2023-09-01' = {
  name: 'nic-shadow-vm1-ersin5'
  location: locationVm1
  properties: {
    ipConfigurations: [
      {
        name: 'ipconfig1'
        properties: {
          privateIPAllocationMethod: 'Static'
          privateIPAddress: '10.41.1.4'
          subnet: { id: vnetVm1.properties.subnets[0].id }
          publicIPAddress: { id: pipVm1.id }
        }
      }
    ]
  }
}

resource nicVm2 'Microsoft.Network/networkInterfaces@2023-09-01' = {
  name: 'nic-shadow-vm2-ersin5'
  location: locationVm2
  properties: {
    ipConfigurations: [
      {
        name: 'ipconfig1'
        properties: {
          privateIPAllocationMethod: 'Static'
          privateIPAddress: '10.40.1.4'
          subnet: { id: vnetVm2.properties.subnets[0].id }
          publicIPAddress: { id: pipVm2.id }
        }
      }
    ]
  }
}

resource vm1 'Microsoft.Compute/virtualMachines@2023-09-01' = {
  name: vm1Name
  location: locationVm1
  tags: { Project: 'SHADOW', Role: 'azure_primary_multirole', Migration: 'ersin5' }
  identity: { type: 'SystemAssigned' }
  properties: {
    hardwareProfile: { vmSize: vm1Size }
    osProfile: {
      computerName: vm1Name
      adminUsername: adminUsername
      customData: base64(cloudInit)
      linuxConfiguration: {
        disablePasswordAuthentication: true
        ssh: {
          publicKeys: [
            { path: '/home/${adminUsername}/.ssh/authorized_keys', keyData: adminSshKeyVm1 }
          ]
        }
      }
    }
    storageProfile: {
      imageReference: { publisher: 'Canonical', offer: 'ubuntu-24_04-lts', sku: 'server', version: 'latest' }
      osDisk: {
        name: '${vm1Name}-os-512'
        createOption: 'FromImage'
        diskSizeGB: osDiskSizeGB
        caching: 'ReadWrite'
        managedDisk: { storageAccountType: 'Premium_LRS' }
      }
    }
    networkProfile: { networkInterfaces: [ { id: nicVm1.id } ] }
  }
}

resource vm2 'Microsoft.Compute/virtualMachines@2023-09-01' = {
  name: vm2Name
  location: locationVm2
  tags: { Project: 'SHADOW', Role: 'azure_heavy_verifier', Migration: 'ersin5' }
  identity: { type: 'SystemAssigned' }
  properties: {
    hardwareProfile: { vmSize: vm2Size }
    osProfile: {
      computerName: vm2Name
      adminUsername: adminUsername
      customData: base64(cloudInit)
      linuxConfiguration: {
        disablePasswordAuthentication: true
        ssh: {
          publicKeys: [
            { path: '/home/${adminUsername}/.ssh/authorized_keys', keyData: adminSshKeyVm2 }
          ]
        }
      }
    }
    storageProfile: {
      imageReference: { publisher: 'Canonical', offer: 'ubuntu-24_04-lts', sku: 'server', version: 'latest' }
      osDisk: {
        name: '${vm2Name}-os-512'
        createOption: 'FromImage'
        diskSizeGB: osDiskSizeGB
        caching: 'ReadWrite'
        managedDisk: { storageAccountType: 'Premium_LRS' }
      }
    }
    networkProfile: { networkInterfaces: [ { id: nicVm2.id } ] }
  }
}

resource peeringVm1ToVm2 'Microsoft.Network/virtualNetworks/virtualNetworkPeerings@2023-09-01' = {
  parent: vnetVm1
  name: 'peer-to-shadow-eastus'
  properties: {
    remoteVirtualNetwork: { id: vnetVm2.id }
    allowVirtualNetworkAccess: true
    allowForwardedTraffic: true
    allowGatewayTransit: false
    useRemoteGateways: false
  }
}

resource peeringVm2ToVm1 'Microsoft.Network/virtualNetworks/virtualNetworkPeerings@2023-09-01' = {
  parent: vnetVm2
  name: 'peer-to-shadow-eastus2'
  properties: {
    remoteVirtualNetwork: { id: vnetVm1.id }
    allowVirtualNetworkAccess: true
    allowForwardedTraffic: true
    allowGatewayTransit: false
    useRemoteGateways: false
  }
}

output vm1Id string = vm1.id
output vm2Id string = vm2.id
output vm1PrincipalId string = vm1.identity.principalId
output vm2PrincipalId string = vm2.identity.principalId
output vm1PublicIp string = pipVm1.properties.ipAddress
output vm2PublicIp string = pipVm2.properties.ipAddress
output vm1PrivateIp string = nicVm1.properties.ipConfigurations[0].properties.privateIPAddress
output vm2PrivateIp string = nicVm2.properties.ipConfigurations[0].properties.privateIPAddress
output osDiskSizeGB int = osDiskSizeGB
output applicationDeployment string = 'NOT_DEPLOYED_SEPARATE_GATED_STEP'
