#!/usr/bin/env python3
"""
Arista vEOS Fabric Deployment using QEMU directly
Creates a spine-leaf topology with 2 CEs and 4 TORs
Uses socket-based networking for macOS compatibility
"""

import argparse
import os
import signal
import subprocess
import sys
import time
from pathlib import Path
import json

# Topology definition
TOPOLOGY = {
    'CE1': {
        'type': 'spine',
        'mgmt_port': 3001,  # SSH forwarding port
        'telnet_port': 5001,  # Console access
        'vnc_port': 5901,
        'memory': '4G',
        'vcpus': 2,
        'connections': [
            ('TOR1', 1),  # Connect to TOR1's interface 1
            ('TOR2', 1),
            # ('TOR3', 1),
            # ('TOR4', 1),
            ('CE2', 1),   # First link to CE2
            ('CE2', 2)    # Second link to CE2
        ]
    },
    'CE2': {
        'type': 'spine',
        'mgmt_port': 3002,
        'telnet_port': 5002,
        'vnc_port': 5902,
        'memory': '4G',
        'vcpus': 2,
        'connections': [
            ('TOR1', 2),  # Connect to TOR1's interface 2
            ('TOR2', 2),
            # ('TOR3', 2),
            # ('TOR4', 2),
            ('CE1', 1),   # First link to CE1
            ('CE1', 2)    # Second link to CE1
        ]
    },
    'TOR1': {
        'type': 'leaf',
        'mgmt_port': 3011,
        'telnet_port': 5011,
        'vnc_port': 5911,
        'memory': '4G',
        'vcpus': 2,
        'connections': [
            ('TOR2', 1),  # First link to TOR2
            ('TOR2', 2)   # Second link to TOR2
        ]
    },
    'TOR2': {
        'type': 'leaf',
        'mgmt_port': 3012,
        'telnet_port': 5012,
        'vnc_port': 5912,
        'memory': '4G',
        'vcpus': 2,
        'connections': [
            ('TOR1', 1),  # First link to TOR1
            ('TOR1', 2)   # Second link to TOR1
        ]
    },
    # 'TOR3': {
    #     'type': 'leaf',
    #     'mgmt_port': 3013,
    #     'telnet_port': 5013,
    #     'vnc_port': 5913,
    #     'memory': '4G',
    #     'vcpus': 2,
    #     'connections': [
    #         ('TOR4', 1),  # First link to TOR4
    #         ('TOR4', 2)   # Second link to TOR4
    #     ]
    # },
    # 'TOR4': {
    #     'type': 'leaf',
    #     'mgmt_port': 3014,
    #     'telnet_port': 5014,
    #     'vnc_port': 5914,
    #     'memory': '4G',
    #     'vcpus': 2,
    #     'connections': [
    #         ('TOR3', 1),  # First link to TOR3
    #         ('TOR3', 2)   # Second link to TOR3
    #     ]
    # }
}


class VeosFabricQemu:
    def __init__(self, base_image_path, working_dir):
        self.base_image_path = Path(base_image_path)
        self.working_dir = Path(working_dir)
        self.working_dir.mkdir(exist_ok=True, parents=True)
        self.pids_file = self.working_dir / 'veos.pids'
        self.sockets_dir = self.working_dir / 'sockets'
        self.sockets_dir.mkdir(exist_ok=True)
        
        # Find qemu-system-x86_64
        self.qemu_bin = self._find_qemu()
        
        # Detect if KVM is available (Linux/Azure)
        self.has_kvm = Path('/dev/kvm').exists()
        
    def _find_qemu(self):
        """Find QEMU binary"""
        possible_paths = [
            '/usr/local/bin/qemu-system-x86_64',
            '/opt/homebrew/bin/qemu-system-x86_64',
            '/usr/bin/qemu-system-x86_64'
        ]
        
        for path in possible_paths:
            if Path(path).exists():
                return path
        
        # Try which command
        try:
            result = subprocess.run(['which', 'qemu-system-x86_64'], 
                                  capture_output=True, text=True)
            if result.returncode == 0:
                return result.stdout.strip()
        except:
            pass
        
        print("Error: qemu-system-x86_64 not found")
        print("Install with: brew install qemu")
        sys.exit(1)
    
    def _get_socket_path(self, vm1, vm2, interface_num):
        """Generate socket path for a link"""
        # Sort to ensure consistent naming
        nodes = sorted([vm1, vm2])
        return str(self.sockets_dir / f"{nodes[0]}-{nodes[1]}-{interface_num}.sock")
    
    def create_disk_image(self, vm_name):
        """Create a copy of the base image for this VM"""
        disk_path = self.working_dir / f"{vm_name}.qcow2"
        
        if disk_path.exists():
            print(f"  Disk already exists: {disk_path}")
            return str(disk_path)
        
        # Create a backing image
        cmd = [
            'qemu-img', 'create',
            '-f', 'qcow2',
            '-b', str(self.base_image_path),
            '-F', 'qcow2',
            str(disk_path)
        ]
        
        try:
            subprocess.run(cmd, check=True, capture_output=True)
            print(f"  Created disk: {disk_path}")
        except subprocess.CalledProcessError as e:
            print(f"  Error creating disk: {e.stderr.decode()}")
            sys.exit(1)
        
        return str(disk_path)
    
    def build_qemu_command(self, vm_name, config, disk_path):
        """Build QEMU command line"""
        cmd = [
            self.qemu_bin,
            '-name', vm_name,
            '-m', config['memory'],
            '-smp', str(config['vcpus']),
            '-cpu', 'host' if self.has_kvm else 'Nehalem',  # Use host CPU with KVM for best performance
            '-drive', f"file={disk_path},if=virtio,format=qcow2,cache=none,aio=native",
            '-nographic',
            '-serial', f"telnet:127.0.0.1:{config['telnet_port']},server,nowait",
        ]
        
        # Enable KVM acceleration on Linux
        if self.has_kvm:
            cmd.extend(['-enable-kvm'])
        
        # Management network with port forwarding
        cmd.extend([
            '-netdev', f"user,id=mgmt,hostfwd=tcp::{config['mgmt_port']}-:22",
            '-device', f'virtio-net-pci,netdev=mgmt,mac=52:54:00:00:00:{config["mgmt_port"]-3000:02x}'
        ])
        
        # Data plane interfaces
        # Use UDP-based networking for simplicity
        # Each link uses a unique port pair to avoid conflicts
        base_port = 20000
        nic_id = 1
        
        if config['type'] == 'spine':
            ce_num = 1 if vm_name == 'CE1' else 2
            for idx, (peer, peer_interface_num) in enumerate(config['connections']):
                if peer.startswith('TOR'):
                    # CE to TOR connection
                    tor_num = int(peer.replace('TOR', ''))
                    link_id = ce_num * 1000 + tor_num * 10
                    send_port = base_port + link_id
                    recv_port = base_port + link_id + 5000
                    mac_suffix = f'{tor_num:02x}'
                elif peer.startswith('CE'):
                    # CE to CE peer connection
                    peer_num = int(peer.replace('CE', ''))
                    link_id = 9000 + ce_num * 100 + peer_num * 10 + peer_interface_num
                    send_port = base_port + link_id
                    recv_port = base_port + link_id + 5000
                    mac_suffix = f'{peer_num:02x}'
                
                cmd.extend([
                    '-netdev', f'socket,id=net{nic_id},udp=127.0.0.1:{send_port},localaddr=127.0.0.1:{recv_port}',
                    '-device', f'virtio-net-pci,netdev=net{nic_id},mac=52:54:00:{nic_id:02x}:0{ce_num}:{mac_suffix}'
                ])
                nic_id += 1
        elif config['type'] == 'leaf':
            tor_num = int(vm_name.replace('TOR', ''))
            # First add connections to CEs
            for ce_num in [1, 2]:
                link_id = ce_num * 1000 + tor_num * 10
                send_port = base_port + link_id + 5000
                recv_port = base_port + link_id
                cmd.extend([
                    '-netdev', f'socket,id=net{nic_id},udp=127.0.0.1:{send_port},localaddr=127.0.0.1:{recv_port}',
                    '-device', f'virtio-net-pci,netdev=net{nic_id},mac=52:54:00:{nic_id:02x}:{tor_num:02x}:0{ce_num}'
                ])
                nic_id += 1
            
            # Then add peer connections to other TORs
            for peer, peer_interface_num in config['connections']:
                if peer.startswith('TOR'):
                    peer_num = int(peer.replace('TOR', ''))
                    link_id = 8000 + tor_num * 100 + peer_num * 10 + peer_interface_num
                    send_port = base_port + link_id
                    recv_port = base_port + link_id + 5000
                    cmd.extend([
                        '-netdev', f'socket,id=net{nic_id},udp=127.0.0.1:{send_port},localaddr=127.0.0.1:{recv_port}',
                        '-device', f'virtio-net-pci,netdev=net{nic_id},mac=52:54:00:{nic_id:02x}:{tor_num:02x}:{peer_num:02x}'
                    ])
                    nic_id += 1
        
        # VNC display
        vnc_display = config['vnc_port'] - 5900
        cmd.extend(['-vnc', f":{vnc_display}"])
        
        return cmd
    
    def start_vm(self, vm_name, config):
        """Start a single VM"""
        print(f"\nStarting VM: {vm_name}")
        
        # Create disk
        disk_path = self.create_disk_image(vm_name)
        
        # Build command
        cmd = self.build_qemu_command(vm_name, config, disk_path)
        
        # Create log file
        log_file = self.working_dir / f"{vm_name}.log"
        
        # Start QEMU in background
        with open(log_file, 'w') as f:
            process = subprocess.Popen(
                cmd,
                stdout=f,
                stderr=subprocess.STDOUT,
                start_new_session=True
            )
        
        # Save PID
        pids = self.load_pids()
        pids[vm_name] = {
            'pid': process.pid,
            'mgmt_port': config['mgmt_port'],
            'telnet_port': config['telnet_port'],
            'vnc_port': config['vnc_port']
        }
        self.save_pids(pids)
        
        print(f"  VM {vm_name} started (PID: {process.pid})")
        print(f"    Console: telnet localhost {config['telnet_port']}")
        print(f"    SSH: ssh admin@localhost -p {config['mgmt_port']} (after boot)")
        print(f"    VNC: localhost:{config['vnc_port']}")
        
        return process.pid
    
    def load_pids(self):
        """Load PIDs from file"""
        if self.pids_file.exists():
            with open(self.pids_file, 'r') as f:
                return json.load(f)
        return {}
    
    def save_pids(self, pids):
        """Save PIDs to file"""
        with open(self.pids_file, 'w') as f:
            json.dump(pids, f, indent=2)
    
    def deploy(self):
        """Deploy the entire fabric"""
        print("=" * 60)
        print("Deploying vEOS Fabric with QEMU")
        print("=" * 60)
        print(f"QEMU binary: {self.qemu_bin}")
        print(f"Working directory: {self.working_dir}")
        
        # Check if already running
        pids = self.load_pids()
        if pids:
            print("\nWarning: Found existing PIDs. Run 'destroy' first or check status.")
            response = input("Continue anyway? (y/n): ")
            if response.lower() != 'y':
                return
        
        # Start CEs first (they create the server sockets)
        print("\nStarting Spine nodes (CEs)...")
        for vm_name, config in TOPOLOGY.items():
            if config['type'] == 'spine':
                self.start_vm(vm_name, config)
                time.sleep(2)  # Give sockets time to be created
        
        # Then start TORs (they connect to the sockets)
        print("\nStarting Leaf nodes (TORs)...")
        for vm_name, config in TOPOLOGY.items():
            if config['type'] == 'leaf':
                self.start_vm(vm_name, config)
                time.sleep(1)
        
        print("\n" + "=" * 60)
        print("Deployment Complete!")
        print("=" * 60)
        print("\nVMs are booting (takes 2-3 minutes)...")
        self.print_status()
    
    def print_status(self):
        """Print status of all VMs"""
        pids = self.load_pids()
        
        if not pids:
            print("\nNo VMs running")
            return
        
        print("\nVM Status:")
        print("-" * 80)
        print(f"{'Name':<8} {'PID':<8} {'Status':<10} {'Console':<20} {'SSH':<15}")
        print("-" * 80)
        
        for vm_name, info in pids.items():
            pid = info['pid']
            # Check if process is running
            try:
                os.kill(pid, 0)
                status = "Running"
            except OSError:
                status = "Stopped"
            
            console = f"telnet localhost {info['telnet_port']}"
            ssh = f"localhost:{info['mgmt_port']}"
            
            print(f"{vm_name:<8} {pid:<8} {status:<10} {console:<20} {ssh:<15}")
        
        print("\nAccess Instructions:")
        print("  Console: telnet localhost <port>")
        print("  SSH:     ssh admin@localhost -p <port> (after boot & config)")
        print("  VNC:     Connect to localhost:<vnc_port>")
        print("\nDefault vEOS credentials: admin / admin (or blank)")
    
    def destroy(self):
        """Destroy all VMs"""
        print("Destroying vEOS Fabric...")
        
        pids = self.load_pids()
        
        if not pids:
            print("No VMs to destroy")
            return
        
        for vm_name, info in pids.items():
            pid = info['pid']
            print(f"  Stopping {vm_name} (PID: {pid})...")
            try:
                os.kill(pid, signal.SIGTERM)
                time.sleep(1)
                # Force kill if still running
                try:
                    os.kill(pid, signal.SIGKILL)
                except OSError:
                    pass
            except OSError:
                print(f"    Process {pid} not found")
        
        # Remove PID file
        if self.pids_file.exists():
            self.pids_file.unlink()
        
        # Clean up sockets
        if self.sockets_dir.exists():
            for sock in self.sockets_dir.glob("*.sock"):
                try:
                    sock.unlink()
                except:
                    pass
        
        print("Fabric destroyed")
    
    def status(self):
        """Show status of the fabric"""
        self.print_status()


def main():
    parser = argparse.ArgumentParser(
        description='Deploy Arista vEOS fabric using QEMU directly',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  %(prog)s deploy --image /path/to/vEOS.qcow2
  %(prog)s status
  %(prog)s destroy
        """)
    
    parser.add_argument('action', choices=['deploy', 'destroy', 'status'],
                        help='Action to perform')
    parser.add_argument('--image', help='Path to vEOS qcow2 image (required for deploy)')
    parser.add_argument('--working-dir', default='./veos-vms',
                        help='Directory to store VM disk images (default: ./veos-vms)')
    
    args = parser.parse_args()
    
    if args.action == 'deploy' and not args.image:
        parser.error("--image is required for deploy action")
    
    if args.action == 'deploy':
        if not Path(args.image).exists():
            print(f"Error: Image file not found: {args.image}")
            sys.exit(1)
    
    # Create fabric manager
    fabric = VeosFabricQemu(
        base_image_path=args.image if args.action == 'deploy' else '',
        working_dir=args.working_dir
    )
    
    if args.action == 'deploy':
        fabric.deploy()
    elif args.action == 'destroy':
        fabric.destroy()
    elif args.action == 'status':
        fabric.status()


if __name__ == '__main__':
    main()
