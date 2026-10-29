@description('Azure region for the network infrastructure')
param location string = resourceGroup().location

@description('VNet CIDR address space')
param vnetPrefix string = '10.0.0.0/16'

@description('Compute subnet CIDR prefix')
param subnetPrefix string = '10.0.1.0/24'

@description('GCP VPC Connector egress CIDR for hybrid tunneling')
param gcpVpcConnectorCidr string = '10.8.0.0/28'

resource networkSecurityGroup 'Microsoft.Network/networkSecurityGroups@2023-09-01' = {
  name: 'nsg-shadow-hybrid-bridge'
  location: location
  properties: {
    securityRules: [
      {
        name: 'Allow-WireGuard-Tunnel-UDP'
        properties: {
          priority: 100
          direction: 'Inbound'
          access: 'Allow'
          protocol: 'Udp'
          sourcePortRange: '*'
          destinationPortRange: '51820'
          sourceAddressPrefix: gcpVpcConnectorCidr
          destinationAddressPrefix: '*'
        }
      }
      {
        name: 'Allow-Heavy-Framework-gRPC'
        properties: {
          priority: 110
          direction: 'Inbound'
          access: 'Allow'
          protocol: 'Tcp'
          sourcePortRange: '*'
          destinationPortRanges: [
            '50051'
            '50052'
          ]
          sourceAddressPrefix: gcpVpcConnectorCidr
          destinationAddressPrefix: '*'
        }
      }
      {
        name: 'Allow-SSH-Management'
        properties: {
          priority: 120
          direction: 'Inbound'
          access: 'Allow'
          protocol: 'Tcp'
          sourcePortRange: '*'
          destinationPortRange: '22'
          sourceAddressPrefix: '*'
          destinationAddressPrefix: '*'
        }
      }
    ]
  }
}

resource virtualNetwork 'Microsoft.Network/virtualNetworks@2023-09-01' = {
  name: 'vnet-shadow-workers'
  location: location
  properties: {
    addressSpace: {
      addressPrefixes: [
        vnetPrefix
      ]
    }
    subnets: [
      {
        name: 'snet-heavy-compute'
        properties: {
          addressPrefix: subnetPrefix
          networkSecurityGroup: {
            id: networkSecurityGroup.id
          }
        }
      }
    ]
  }
}

output vnetId string = virtualNetwork.id
output subnetId string = virtualNetwork.properties.subnets[0].id
output nsgId string = networkSecurityGroup.id
