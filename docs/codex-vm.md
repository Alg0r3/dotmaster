# Autonomous Codex in a KVM guest

**Experimental.** The launcher has automated tests for its startup checks.
VM provisioning, guest networking and isolation still need end-to-end
verification on a KVM host. Complete the [acceptance checks](#acceptance-and-handover)
under supervision before leaving a task running.

Run `codex auto` **inside a dedicated disposable guest**. It starts Codex
with full guest access and no approval prompts. It does not connect to a
remote machine or fall back to local development. The VM, its network and
its data are the security boundary. A guest marker prevents accidental
launches. It cannot certify isolation or prevent an administrator overriding
the launcher.

## Provision the guest

Use a Fedora host with KVM, libvirt, virt-install and a verified local Fedora
installer. Prepare a dedicated network with host-enforced rules that block
access to the host, private networks and metadata services, including IPv6.
Allow only the outbound destinations needed for Codex and the task. Default
NAT alone does not provide these restrictions. Review the network separately.
The helper uses the named network as supplied.

After approving VM creation, run the following from the development checkout.
This creates a persistent system libvirt domain named `dotmaster-codex`
with four vCPUs, 8 GiB RAM and a 60 GiB qcow2 disk. Adjust these defaults
to available resources before creation.

```bash
scripts/create-codex-vm.sh /path/to/Fedora.iso codex-restricted
```

Complete installation in the console. Use an independent administrator and
a dedicated non-administrator account. Disable clipboard, file sharing and
agent forwarding. Review the guest devices and network before use. Never
attach host project directories, home directories, Docker sockets, credential
stores or SSH agents. Confirm the guest cannot reach host or LAN services
using controlled test endpoints. A successful outbound connection can still
leak everything available to the guest.

## Prepare and enable the guest

1. Install Git, Docker Engine with Compose, Python 3.11 or later and the
   native Codex CLI in the guest. Use a disposable guest-local daemon.
   Treat membership of the guest's Docker group as guest root access.
   Confirm `systemd-detect-virt --vm` returns `kvm`.
2. From a reviewed copy of Dotmaster inside the guest, install the launcher
   and global instructions as the development account. Keep the executable
   at `~/.local/bin/codex` and place `~/.local/shims` first on PATH.

   ```bash
   install -Dm755 home/.local/shims/codex ~/.local/shims/codex
   install -Dm644 home/.local/shims/codex-auto.py ~/.local/shims/codex-auto.py
   install -Dm644 home/.codex/AGENTS.md ~/.codex/AGENTS.md
   mkdir -p ~/workspace
   ```

3. Prepare an independent checkout beneath `~/workspace` using an approved
   source or a reviewed Git bundle. Use disposable data, scoped guest-only
   authentication and synthetic application settings. Verify the daemon
   endpoint, Compose mounts and guest tests. Take a clean baseline snapshot
   before adding credentials. Sign in separately with `codex login`.
4. Only after verifying isolation, have the guest administrator put the
   decimal UID of the development account on one line in
   `/etc/dotmaster-codex-guest`. Use a regular root-owned file with mode
   0644. The account itself must be non-root. Keep this file off the host.

## Acceptance and handover

On the host, `codex auto --help` must exit 126. In the enabled guest, check
the same command inside the checkout. Start `codex auto` there and verify
the working directory, approval mode and permissions with `/status`. Confirm
that `codex auto --cd /tmp --help` and `codex auto --cloud --help` exit 126.
The launcher rejects explicit remote, cloud, directory and configuration
overrides. Use `--` before a literal prompt that resembles an option.
Processes still have full access inside the guest. Use
a disposable Compose project to exercise a failing test, an edit and a
passing rerun. Check the daemon and mounts from inside the session.
Confirm that an unmarked guest and a directory outside `~/workspace` fail.
The launcher sets the default daemon to the guest socket. Guest processes
can change it, so network isolation remains necessary.

For longer runs keep the guest and terminal running, agree the scope and
verification commands, and use `codex auto "TASK"` or `codex auto exec "TASK"`.
Use a separate checkout per task. Review the diff, new files, dependencies
and test output before exporting a patch or fetching an authorised branch.
Treat all output as untrusted until reviewed. Revoke temporary credentials
and restore a clean guest between unrelated tasks. Avoid restoring stale
credentials from snapshots.
