#!/usr/bin/env bash
set -e

VM2_IP="10.156.0.3"
echo "=== Step 1: Base package update and essentials on VM 2 ($VM2_IP) ==="
ssh -o StrictHostKeyChecking=no $VM2_IP 'sudo apt-get update -qq && sudo DEBIAN_FRONTEND=noninteractive apt-get install -y -qq build-essential curl git python3 python3-pip libssl-dev pkg-config z3 rsync'

echo "=== Step 2: Transferring Framework Binaries (STRICTLY EXCLUDING Belobog) ==="
# Notice: belobog and belobog-cli are deliberately omitted per architecture rules
FRAMEWORKS=(cvc5 movy sui sui-fork sui-prover sui-prover-bin sui-tool z3 move-analyzer rust_controller sui_rpc_shim.py boogie)

for bin in "${FRAMEWORKS[@]}"; do
    if [ -f "/usr/local/bin/$bin" ] || [ -L "/usr/local/bin/$bin" ]; then
        echo "Transferring /usr/local/bin/$bin..."
        scp -C -o StrictHostKeyChecking=no "/usr/local/bin/$bin" "$VM2_IP:/tmp/$bin"
        ssh -o StrictHostKeyChecking=no $VM2_IP "sudo mv /tmp/$bin /usr/local/bin/$bin && sudo chmod +x /usr/local/bin/$bin"
    fi
done

echo "=== Step 3: Install Rust toolchain on VM 2 ==="
ssh -o StrictHostKeyChecking=no $VM2_IP 'which cargo || curl --proto "=https" --tlsv1.2 -sSf https://sh.rustup.rs | sh -s -- -y'

echo "=== Step 4: Transfer Shadow Project Files (packages, specs, rust_controller) ==="
ssh -o StrictHostKeyChecking=no $VM2_IP 'mkdir -p /home/User/Shadow1'
rsync -avz -e "ssh -o StrictHostKeyChecking=no" \
    --exclude 'target' \
    --exclude '.git' \
    --exclude 'external_frameworks/belobog' \
    /mnt/disks/shadow-data/Shadow1/ $VM2_IP:/home/User/Shadow1/

echo "=== Step 5: Verification of installed frameworks on VM 2 ==="
ssh -o StrictHostKeyChecking=no $VM2_IP 'echo "=== /usr/local/bin on VM 2 ==="; ls -l /usr/local/bin; echo "=== Tool Checks ==="; sui --version || true; z3 --version || true; cvc5 --version || true'

echo "=== Transfer and Setup on VM 2 Completed Successfully ==="

