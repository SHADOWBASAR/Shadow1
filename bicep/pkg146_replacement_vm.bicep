targetScope = 'resourceGroup'

@description('Existing region of the detached VM2 network interface')
param location string = 'centralus'

@description('Additive replacement VM name')
param vmName string = 'shadow-vm2-replacement'

@description('Existing NIC with its existing public IP; no network resource is modified')
param nicId string

@description('SSH administrator')
param adminUsername string = 'azureuser'

@description('Public key corresponding to the owner-supplied VM2 PEM')
@secure()
param adminSshKey string

@description('Capacity-checked VM size')
param vmSize string = 'Standard_E8ds_v6'

resource replacementVm 'Microsoft.Compute/virtualMachines@2023-09-01' = {
  name: vmName
  location: location
  tags: {
    Project: 'SHADOW'
    Package: 'PKG-146'
    Role: 'azure-heavy-verifier-replacement'
  }
  properties: {
    hardwareProfile: {
      vmSize: vmSize
    }
    osProfile: {
      computerName: vmName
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
    }
    storageProfile: {
      imageReference: {
        publisher: 'Canonical'
        offer: 'ubuntu-24_04-lts'
        sku: 'server'
        version: 'latest'
      }
      osDisk: {
        name: '${vmName}-osdisk'
        createOption: 'FromImage'
        diskSizeGB: 128
        caching: 'ReadWrite'
        managedDisk: {
          storageAccountType: 'Premium_LRS'
        }
      }
      dataDisks: [
        {
          name: '${vmName}-data'
          lun: 0
          createOption: 'Empty'
          diskSizeGB: 256
          caching: 'ReadWrite'
          deleteOption: 'Detach'
          managedDisk: {
            storageAccountType: 'Premium_LRS'
          }
        }
      ]
    }
    networkProfile: {
      networkInterfaces: [
        {
          id: nicId
        }
      ]
    }
  }
}

output vmId string = replacementVm.id
output vmName string = replacementVm.name
output dataDiskName string = '${vmName}-data'
