#!/usr/bin/env bash
# The newest Fedora (podman of today, SELinux enforcing) in a virtual machine of the runner. Not committed.
# fedora.sh <this program> <the program before>
set -euo pipefail
sudo apt-get update -qq; sudo apt-get install -y -qq qemu-system-x86 qemu-utils cloud-image-utils > /dev/null
sudo chmod 666 /dev/kvm
R=https://dl.fedoraproject.org/pub/fedora/linux/releases
n=$(curl -fsSL $R/ | grep -oE 'href="[0-9]+/' | grep -oE '[0-9]+' | sort -n | tail -1)
i=$(curl -fsSL $R/$n/Cloud/x86_64/images/ | grep -oE 'Fedora-Cloud-Base-Generic-[^"<>]*\.qcow2' | head -1)
echo "Fedora $n: $i"
mkdir -p ../vm; cd ../vm
curl -fsSL --retry 5 --retry-delay 10 --retry-all-errors -o disk.qcow2 "$R/$n/Cloud/x86_64/images/$i"; qemu-img resize -q disk.qcow2 40G
ssh-keygen -q -t ed25519 -N '' -f key
printf '#cloud-config\nusers:\n  - name: ann\n    sudo: ALL=(ALL) NOPASSWD:ALL\n    ssh_authorized_keys: ["%s"]\n' "$(cat key.pub)" > user-data
cloud-localds seed.img user-data
qemu-system-x86_64 -enable-kvm -cpu host -m 4608 -smp 2 -drive file=disk.qcow2,if=virtio -drive file=seed.img,if=virtio,format=raw -nic user,model=virtio,hostfwd=tcp:127.0.0.1:2222-:22 -display none -daemonize
O="-i key -p 2222 -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -o LogLevel=ERROR"
in_vm() { timeout "$1" ssh $O ann@127.0.0.1 "${@:2}"; }
for _ in $(seq 60); do in_vm 10 true 2>/dev/null && break; sleep 5; done
in_vm 900 'sudo dnf install -y -q podman git python3-websockets policycoreutils audit procps-ng > /dev/null 2>&1; . /etc/os-release; echo "$PRETTY_NAME"; podman --version; getenforce; id; mkdir -p .local/bin'
podman save chepherd-agent:latest | in_vm 900 podman load -q
scp -q -i key -P 2222 -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null "$1" ann@127.0.0.1:.local/bin/chepherd
scp -q -i key -P 2222 -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null "$2" ann@127.0.0.1:.local/bin/chepherd-old
scp -q -i key -P 2222 -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null "$GITHUB_WORKSPACE/.github/try/plain_run.py" ann@127.0.0.1:
in_vm 60 'restorecon -R .local/bin; ls -Z .local/bin'
run='STRICT=yes OLD=.local/bin/chepherd-old MODEL_HOST=host.containers.internal python3 plain_run.py podman'
in_vm 4200 "$run .local/bin/chepherd 'this on Fedora' ${PARTS:-plain}; e=\$?; df -h . | tail -1; sudo ausearch -m avc -ts recent 2>/dev/null | grep denied | cut -c1-300 | tail -5; exit \$e"
