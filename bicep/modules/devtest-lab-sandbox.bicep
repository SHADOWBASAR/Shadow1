// Disposable E2E test sandbox for SHADOW (Rule 40: enforced Auto-Shutdown + VM cap).
targetScope = 'resourceGroup'

param location string = 'swedencentral'
param labName string = 'shadow-devtest-lab'
param autoShutdownTimeUtc string = '2100'
param maxVmsAllowed int = 2

resource lab 'Microsoft.DevTestLab/labs@2018-09-15' = {
  name: labName
  location: location
  properties: {
    labStorageType: 'Premium'
    mandatoryArtifactsResourceIdsLinux: []
  }
}

resource labShutdown 'Microsoft.DevTestLab/labs/schedules@2018-09-15' = {
  parent: lab
  name: 'labVmsShutdown'
  location: location
  properties: {
    status: 'Enabled'
    taskType: 'ComputeVmShutdownTask'
    dailyRecurrence: {
      time: autoShutdownTimeUtc
    }
    timeZoneId: 'UTC'
    notificationSettings: {
      status: 'Disabled'
      timeInMinutes: 30
    }
  }
}

resource maxVmsPolicy 'Microsoft.DevTestLab/labs/policySets/policies@2018-09-15' = {
  name: '${lab.name}/default/MaxVmsAllowedPerLab'
  properties: {
    description: 'Hard cost cap for disposable SHADOW E2E sandbox VMs.'
    status: 'Enabled'
    factName: 'LabVmCount'
    threshold: string(maxVmsAllowed)
    evaluatorType: 'MaxValuePolicy'
  }
}

output devTestLabId string = lab.id
output devTestLabShutdownScheduleId string = labShutdown.id
output maxVmsPolicyId string = maxVmsPolicy.id
