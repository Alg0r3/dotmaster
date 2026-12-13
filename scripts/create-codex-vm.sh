#!/usr/bin/env bash
# Create a fresh guest from a reviewed local installer and a dedicated libvirt network.
set -euo pipefail

if [[ $# != 2 || ! -f "$1" || "$1" == *,* || ! "$2" =~ ^[a-zA-Z0-9_-]+$ ]]; then
    echo 'Usage: scripts/create-codex-vm.sh FEDORA_ISO RESTRICTED_NETWORK' >&2
    exit 2
fi
iso="$(realpath -e -- "$1")"
[[ "$iso" != *,* && -c /dev/kvm ]] || { echo 'Check ISO path and KVM support' >&2; exit 1; }
exec virt-install --connect qemu:///system --virt-type kvm --name dotmaster-codex \
    --memory 8192 --vcpus 4 --disk size=60,format=qcow2 \
    --network "network=$2,model=virtio" --graphics spice,listen=none --channel none \
    --osinfo detect=on,require=on --cdrom "$iso"
