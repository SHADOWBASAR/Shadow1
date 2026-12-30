import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BICEP = ROOT / "bicep" / "shadow_dual_vm_ersin5.bicep"
PARAMS = ROOT / "bicep" / "shadow_dual_vm_ersin5.parameters.json"


def test_dual_vm_sizes_regions_and_single_512gb_boot_disks():
    text = BICEP.read_text(encoding="utf-8")
    params = json.loads(PARAMS.read_text(encoding="utf-8"))["parameters"]
    assert params["vm1Size"]["value"] == "Standard_E8bds_v6"
    assert params["vm2Size"]["value"] == "Standard_E8nds_v6"
    assert params["locationVm1"]["value"] == "eastus2"
    assert params["locationVm2"]["value"] == "eastus"
    assert params["osDiskSizeGB"]["value"] == 512
    assert text.count("diskSizeGB: osDiskSizeGB") == 2
    assert text.count("storageAccountType: 'Premium_LRS'") == 2
    assert "dataDisks" not in text
    assert "applicationDeployment string = 'NOT_DEPLOYED_SEPARATE_GATED_STEP'" in text


def test_roles_private_peering_and_no_legacy_endpoints():
    text = BICEP.read_text(encoding="utf-8")
    assert "Role: 'azure_primary_multirole'" in text
    assert "Role: 'azure_heavy_verifier'" in text
    assert "privateIPAddress: '10.41.1.4'" in text
    assert "privateIPAddress: '10.40.1.4'" in text
    assert text.count("Microsoft.Network/virtualNetworks/virtualNetworkPeerings@2023-09-01") == 2
    for legacy in ("57.162.26.130", "135.222.208.253", "ersin-basar-2009", "shadow-511912"):
        assert legacy not in text


def test_cloud_init_has_no_application_autostart_and_substitutes_admin():
    text = BICEP.read_text(encoding="utf-8")
    template = text.split("var cloudInitTemplate = '''", 1)[1].split("'''", 1)[0]
    assert "${adminUsername}" not in template
    assert template.count("__ADMIN_USER__") >= 2
    assert "var cloudInit = replace(cloudInitTemplate, '__ADMIN_USER__', adminUsername)" in text
    assert "systemctl enable shadow" not in template
    assert "systemctl start shadow" not in template
    assert "RemoveIPC=no" in template
    assert "resize_rootfs: true" in template


def test_ssh_is_admin_scoped_and_no_public_framework_ports():
    text = BICEP.read_text(encoding="utf-8")
    assert "sourceAddressPrefix: adminSourceIpPrefix" in text
    assert "0.0.0.0/0" not in text
    assert "destinationPortRange: '22'" in text
    for port in ("9002", "9005", "9006", "9101"):
        assert f"destinationPortRange: '{port}'" not in text
