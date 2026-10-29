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

@description('Model deployment name for the 500k TPM Model Router')
param routerDeploymentName string = 'model-router'

// 1. Virtual Network & WireGuard Bridge to GCP
module network 'modules/vnet-wireguard-gcp.bicep' = {
  name: 'networkDeploy'
  params: {
    location: location
  }
}

// 2. Azure AI Foundry Model Router (500k TPM Gateway)
module foundryRouter 'modules/foundry-model-router.bicep' = {
  name: 'foundryRouterDeploy'
  params: {
    location: location
    routerDeploymentName: routerDeploymentName
  }
}

// 3. Heavy Verification & Fork Simulation Cluster
module vmCluster 'modules/vm-verification-cluster.bicep' = {
  name: 'vmClusterDeploy'
  params: {
    location: location
    subnetId: network.outputs.subnetId
    adminUsername: adminUsername
    adminSshKey: adminSshKey
    enableSpotVm3: enableSpotVm3
  }
}

// Outputs
output vnetId string = network.outputs.vnetId
output subnetId string = network.outputs.subnetId
output foundryEndpoint string = foundryRouter.outputs.endpoint
output modelRouterName string = foundryRouter.outputs.modelRouterName
output vm1ProverPrivateIp string = vmCluster.outputs.vm1ProverPrivateIp
output vm1ProverPublicIp string = vmCluster.outputs.vm1ProverPublicIp
output vm2ParallaxPrivateIp string = vmCluster.outputs.vm2ParallaxPrivateIp
output vm2ParallaxPublicIp string = vmCluster.outputs.vm2ParallaxPublicIp
output vm3SpotPrivateIp string = vmCluster.outputs.vm3SpotPrivateIp
