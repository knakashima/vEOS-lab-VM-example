# vEOS Fabric Deployment with QEMU

Scripts to deploy and manage Arista vEOS virtual fabric using QEMU virtualization.

## Architecture

**Full 6-Node Topology:**
- 2 Spine nodes (CE1, CE2) with peer links
- 4 Leaf nodes (TOR1-4) with peer links between pairs
- Each spine connects to all leafs
- Redundant peer connections between spine pair and leaf pairs

**Connectivity:**
- CE1 ↔ CE2: 2 links
- CE1/CE2 → Each TOR: 1 link per CE
- TOR1 ↔ TOR2: 2 links
- TOR3 ↔ TOR4: 2 links

## Requirements

### Software
- QEMU 7.0+ (qemu-system-x86_64)
- Python 3.7+
- vEOS 4.35.1F or later

### Hardware Recommendations

| VMs | vCPUs | Memory | Azure VM Size | Est. Cost/hr |
|-----|-------|--------|---------------|--------------|
| 2   | 4     | 8GB    | Standard_D4s_v5 | $0.19 |
| 4   | 8     | 16GB   | Standard_D8s_v5 | $0.38 |
| 6   | 12    | 24GB   | Standard_D16s_v5 | $0.77 |

**Note:** Each vEOS VM requires 2 vCPUs and 4GB RAM minimum.

## Installation

### Linux/Azure Setup

```bash
# Install QEMU
sudo apt update
sudo apt install -y qemu-system-x86 qemu-utils

# Add user to KVM group for hardware acceleration
sudo usermod -aG kvm $USER
newgrp kvm  # Or logout/login

# Verify KVM access
ls -l /dev/kvm
```

### macOS Setup

```bash
# Install QEMU via Homebrew
brew install qemu
```

## Quick Start

### Option 1: 2-Node Test Deployment (Recommended for PoC)

```bash
# Copy vEOS image to working directory
cp /path/to/vEOS64-lab-4.35.1F.qcow2 .

# Deploy CE1 and TOR1 only
./quick-test.sh

# Connect to consoles
telnet localhost 5001  # CE1
telnet localhost 5011  # TOR1
```

### Option 2: Full 6-Node Fabric

```bash
# Deploy all nodes
./deploy-veos-qemu.py deploy --image /path/to/vEOS64-lab-4.35.1F.qcow2

# Check status
./deploy-veos-qemu.py status
```

## Managing VMs

### Control Script (2-Node Test)

```bash
# Start/stop individual VMs
./vm-ctl.sh CE1 start
./vm-ctl.sh TOR1 stop
./vm-ctl.sh CE1 restart
```

### Full Fabric Control

```bash
# View all VMs
./deploy-veos-qemu.py status

# Stop all VMs
./deploy-veos-qemu.py stop

# Restart specific node
pkill -f "qemu.*-name CE1"  # Then redeploy
```

## Accessing VMs

### Console Access (Telnet)

| Node | Console Port | SSH Port |
|------|-------------|----------|
| CE1  | 5001        | 3001     |
| CE2  | 5002        | 3002     |
| TOR1 | 5011        | 3011     |
| TOR2 | 5012        | 3012     |
| TOR3 | 5013        | 3013     |
| TOR4 | 5014        | 3014     |

```bash
telnet localhost 5001  # Connect to CE1 console
```

### SSH Access

After initial boot and configuration:
```bash
ssh admin@localhost -p 3001  # CE1
```

## Customizing the Topology

### Reducing VM Count

To run fewer VMs (e.g., for resource-constrained testing), edit `deploy-veos-qemu.py`:

```python
# Line ~18: TOPOLOGY dictionary
TOPOLOGY = {
    'CE1': { ... },
    'CE2': { ... },
    'TOR1': { ... },
    'TOR2': { ... },
    
    # Comment out TOR3 and TOR4 to run only 4 VMs
    # 'TOR3': { ... },
    # 'TOR4': { ... },
}
```

**Also update connections** to remove references to disabled nodes:

```python
'CE1': {
    'connections': [
        ('TOR1', 1),
        ('TOR2', 1),
        # ('TOR3', 1),  # Comment out
        # ('TOR4', 1),  # Comment out
        ('CE2', 1),
        ('CE2', 2)
    ]
},
'CE2': {
    'connections': [
        ('TOR1', 2),
        ('TOR2', 2),
        # ('TOR3', 2),  # Comment out
        # ('TOR4', 2),  # Comment out
        ('CE1', 1),
        ('CE1', 2)
    ]
},
```

### Adjusting Memory

For smaller deployments, reduce memory per VM:

```python
'CE1': {
    'memory': '2G',  # Change from '4G' to '2G'
    'vcpus': 2,
    ...
}
```

**Note:** vEOS minimum is 2GB, but 4GB recommended for production.

## Performance Optimization

### KVM Acceleration (Linux/Azure)

Scripts automatically detect and enable KVM when `/dev/kvm` is available. Verify with:

```bash
ps aux | grep qemu-system-x86_64 | grep -e "-enable-kvm" -e "-cpu host"
```

You should see:
- `-enable-kvm`: Hardware acceleration enabled
- `-cpu host`: Using host CPU features

### Disk I/O Optimization

Scripts use `cache=none,aio=native` for direct I/O bypass and native async operations.

### Boot Time Optimization

For faster deployment:
1. Start VMs sequentially with delays instead of parallel
2. Use smaller topology (2-4 VMs instead of 6)
3. Ensure adequate host resources (see Hardware Recommendations)

## Troubleshooting

### VMs Boot Slowly

**Check resources:**
```bash
# CPU usage
mpstat 1 2

# Memory pressure
free -h

# Check if swapping (should be zero)
vmstat 1 3
```

**Solution:** Upgrade host or reduce VM count/memory.

### KVM Not Detected

```bash
# Verify KVM device exists
ls -l /dev/kvm

# Check permissions
groups | grep kvm

# Add user to kvm group if missing
sudo usermod -aG kvm $USER
newgrp kvm
```

### Port Conflicts

If ports are in use:
```bash
# Find process using port
sudo lsof -i :5001

# Kill conflicting QEMU
pkill -f qemu-system-x86_64
```

### vEOS Fails to Boot

Check console logs:
```bash
tail -f veos-vms/CE1.log
```

Common issues:
- CPU instruction set incompatible (should use Nehalem or host)
- Insufficient memory
- Corrupted disk image (recreate from base)

## Network Architecture

### Management Network
- Type: User-mode networking (SLIRP)
- SSH forwarded from localhost:300X to VM:22
- VMs can reach internet via NAT

### Data Plane Network
- Type: UDP socket pairs (point-to-point)
- Port allocation scheme:
  - CE-to-TOR: 21000-24999
  - TOR-to-TOR peer: 28000-28999
  - CE-to-CE peer: 29000-29999

## File Structure

```
vEOS-scripts/
├── deploy-veos-qemu.py       # Main deployment script
├── quick-test.sh             # 2-VM test deployment
├── vm-ctl.sh                 # Individual VM control
├── show-fabric-status.sh     # Status checker
├── vEOS64-lab-4.35.1F.qcow2  # Base vEOS image
├── veos-vms/                 # VM disks (auto-created)
│   ├── CE1.qcow2
│   ├── CE2.qcow2
│   └── ...
└── README.md                 # This file
```

## Examples

### Scenario 1: Azure PoC with 2 VMs

```bash
# On Standard_D4s_v5 (4 vCPU, 16GB RAM)
./quick-test.sh

# Wait 2-3 minutes for boot
telnet localhost 5001  # CE1 console

# Configure CE1
enable
configure
hostname CE1-Spine
interface Ethernet1
  description "Link to TOR1"
  no switchport
  ip address 10.1.1.1/30
end
```

### Scenario 2: Full Fabric on D16s_v5

```bash
# Deploy all 6 VMs
./deploy-veos-qemu.py deploy --image vEOS64-lab-4.35.1F.qcow2

# Wait 5-10 minutes for all to boot
./show-fabric-status.sh

# Connect to each node
for port in 5001 5002 5011 5012 5013 5014; do
  echo "Connecting to port $port..."
  telnet localhost $port
done
```

### Scenario 3: 4-VM Mid-Size Deployment

```bash
# Edit deploy-veos-qemu.py to comment out TOR3/TOR4
# Then deploy
./deploy-veos-qemu.py deploy --image vEOS64-lab-4.35.1F.qcow2
```

## Cost Optimization Tips

1. **Start small:** Use `quick-test.sh` for initial testing
2. **Right-size VMs:** Match Azure VM size to topology (see Hardware Recommendations)
3. **Stop when idle:** VMs consume resources even when idle
4. **Use Azure Reserved Instances** for long-term deployments (up to 72% savings)
5. **Consider Azure Spot VMs** for non-production (up to 90% savings)

## Support

For issues or questions, check:
- Console logs in `veos-vms/*.log`
- QEMU process list: `ps aux | grep qemu-system`
- System resources: `free -h`, `mpstat`, `iostat`

## License

Scripts provided as-is for vEOS deployment. vEOS requires valid Arista license.
