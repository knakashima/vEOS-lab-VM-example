#!/bin/bash

# Detect platform and KVM
if [ -e /dev/kvm ]; then
  # Linux/Azure with KVM
  KVM_FLAGS="-enable-kvm"
  CPU_MODEL="host"
  QEMU_BIN="/usr/bin/qemu-system-x86_64"
  WORK_DIR="veos-vms-test"
  IMAGE_PATH="/home/azureuser/veos/vEOS64-lab-4.35.1F.qcow2"
else
  # macOS
  KVM_FLAGS=""
  CPU_MODEL="Nehalem"
  QEMU_BIN="/usr/local/bin/qemu-system-x86_64"
  WORK_DIR="/Users/kaz/Documents/vEOS-scripts/veos-vms-test"
  IMAGE_PATH="/Users/kaz/Documents/vEOS-scripts/vEOS64-lab-4.35.1F.qcow2"
fi

cd "$(dirname "$0")"
mkdir -p "$WORK_DIR"

echo "Platform: $(uname -s)"
echo "KVM: ${KVM_FLAGS:+enabled}"
echo "CPU: $CPU_MODEL"
echo ""

# Create disks
for vm in CE1 TOR1; do
  if [ ! -f "${WORK_DIR}/${vm}.qcow2" ]; then
    qemu-img create -f qcow2 -b "$IMAGE_PATH" -F qcow2 "${WORK_DIR}/${vm}.qcow2"
    echo "Created ${vm} disk"
  fi
done

# Start CE1
nohup $QEMU_BIN -name CE1 -m 4G -smp 2 -cpu $CPU_MODEL $KVM_FLAGS \
  -drive file=${WORK_DIR}/CE1.qcow2,if=virtio,format=qcow2,cache=none,aio=native \
  -nographic -serial telnet:127.0.0.1:5001,server,nowait \
  -netdev user,id=mgmt,hostfwd=tcp::3001-:22 -device virtio-net-pci,netdev=mgmt,mac=52:54:00:00:00:01 \
  -netdev socket,id=net1,udp=127.0.0.1:21010,localaddr=127.0.0.1:26010 \
  -device virtio-net-pci,netdev=net1,mac=52:54:00:01:01:01 \
  -vnc :1 > ${WORK_DIR}/CE1.log 2>&1 &
echo "Started CE1 (PID $!)"
sleep 2

# Start TOR1
nohup $QEMU_BIN -name TOR1 -m 4G -smp 2 -cpu $CPU_MODEL $KVM_FLAGS \
  -drive file=${WORK_DIR}/TOR1.qcow2,if=virtio,format=qcow2,cache=none,aio=native \
  -nographic -serial telnet:127.0.0.1:5011,server,nowait \
  -netdev user,id=mgmt,hostfwd=tcp::3011-:22 -device virtio-net-pci,netdev=mgmt,mac=52:54:00:00:00:11 \
  -netdev socket,id=net1,udp=127.0.0.1:26010,localaddr=127.0.0.1:21010 \
  -device virtio-net-pci,netdev=net1,mac=52:54:00:01:01:01 \
  -vnc :11 > ${WORK_DIR}/TOR1.log 2>&1 &
echo "Started TOR1 (PID $!)"

echo ""
echo "Test deployment complete!"
echo "  CE1:  telnet localhost 5001"
echo "  TOR1: telnet localhost 5011"
