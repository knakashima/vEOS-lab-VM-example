#!/bin/bash
# Start/stop/restart individual VMs

VM=$1
ACTION=${2:-start}

# Detect if KVM is available
if [ -e /dev/kvm ]; then
  KVM_ACCEL="-enable-kvm"
  CPU_MODEL="host"
  QEMU_BIN="/usr/bin/qemu-system-x86_64"
else
  KVM_ACCEL=""
  CPU_MODEL="Nehalem"
  QEMU_BIN="/usr/local/bin/qemu-system-x86_64"
fi

case $VM in
  CE1)
    PORT=5001
    MGMT_PORT=3001
    VNC=1
    MAC_SUFFIX=01
    UDP_SEND=21010
    UDP_RECV=26010
    ;;
  TOR1)
    PORT=5011
    MGMT_PORT=3011
    VNC=11
    MAC_SUFFIX=11
    UDP_SEND=26010
    UDP_RECV=21010
    ;;
  *)
    echo "Usage: $0 {CE1|TOR1} {start|stop|restart}"
    exit 1
    ;;
esac

case $ACTION in
  stop)
    echo "Stopping $VM..."
    pkill -f "qemu.*-name $VM"
    sleep 1
    echo "Stopped"
    ;;
  
  start)
    # Check if already running
    if pgrep -f "qemu.*-name $VM" > /dev/null; then
      echo "$VM is already running"
      exit 1
    fi
    
    echo "Starting $VM..."
    $QEMU_BIN \
      -name $VM \
      -m 4G -smp 2 -cpu $CPU_MODEL $KVM_ACCEL \
      -drive file=veos-vms-test/${VM}.qcow2,if=virtio,format=qcow2,cache=none,aio=native \
      -nographic \
      -serial telnet:127.0.0.1:${PORT},server,nowait \
      -netdev user,id=mgmt,hostfwd=tcp::${MGMT_PORT}-:22 \
      -device virtio-net-pci,netdev=mgmt,mac=52:54:00:00:00:${MAC_SUFFIX} \
      -netdev socket,id=net1,udp=127.0.0.1:${UDP_SEND},localaddr=127.0.0.1:${UDP_RECV} \
      -device virtio-net-pci,netdev=net1,mac=52:54:00:01:01:${MAC_SUFFIX} \
      -vnc :${VNC} \
      > veos-vms-test/${VM}.log 2>&1 &
    
    PID=$!
    echo "Started $VM (PID: $PID) with ${CPU_MODEL} CPU ${KVM_ACCEL:+and KVM acceleration}"
    echo "Console: telnet localhost $PORT"
    ;;
  
  restart)
    $0 $VM stop
    sleep 2
    $0 $VM start
    ;;
  
  *)
    echo "Unknown action: $ACTION"
    echo "Usage: $0 {CE1|TOR1} {start|stop|restart}"
    exit 1
    ;;
esac
