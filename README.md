# strix_halo_smu

**A safe, verified channel to the power-management firmware of the AMD Ryzen AI MAX+ 395 "Strix Halo".**

Read live power, limits, temperatures, clocks and voltages. Undervolt your cores. Cap package power. Do it through a kernel module that knows exactly which machine it is on, knows what every message it forwards does, never collides with the BIOS, and stays out of the way of suspend.

Supported machines:

    ✅ ASUS ROG Flow Z13 (2025) [AMD `0x1A`, model `0x70`, `GZ302EA`, `1022:1507`]

## Why it exists

Tuning AMD laptops on Linux usually goes through `ryzen_smu`, a generic driver for 28 chip codenames, or through RyzenAdj on top of it. On this machine that path has four problems:

1. **It races the BIOS.** This laptop's firmware talks to the same SMU mailbox from ACPI code, on its own schedule (profile changes, AC plug, EC events), with no idle check and no timeout. `ryzen_smu` does not take the firmware's lock, so a message can be overwritten mid-flight, or the BIOS can spin forever and hang the machine.
2. **It truncates the telemetry table** to 3664 bytes (`0xE50`). The firmware reports 4136 (`0x1028`).
3. **It forwards any message number** to the firmware, and any raw register write, including ones that disable thermal protection or hand the SMU a memory address.
4. **It breaks suspend reporting.** The telemetry table shares a memory page with the s0i3 statistics `amd_pmc` keeps. Mapped cacheable, as `ryzen_smu` does, it blocks `amd_pmc` from reading them, and every suspend is reported as 0% hardware sleep although the chip sleeps normally. This module first had the same bug; it was measured, traced to the kernel's page-attribute rules and fixed by mapping the table uncached: 88% hardware sleep with the module loaded, as without it. [More](https://seamanticus.github.io/strix_halo_smu/07-findings.html#711-suspend-statistics-and-the-shared-table-page)

`strix_halo_smu` takes the Unix route: **do one thing, do it well.** It supports exactly one architecture and refuses to load anywhere else. In exchange, every behaviour was read from this machine's own BIOS or measured on it. It is a transport, not a tuner: it decides no values and holds no policy.

### How it compares

Every Linux tool that reaches the SMU on this machine does it through one of four transports. Clients such as z13ctl, z13ctl-plus and g-helper-linux use `ryzen_smu`, so they inherit its column.

| On a GZ302EA | **strix_halo_smu** | ryzen_smu | ryzen_smu (CkNoSFeRaTU fork) | RyzenAdj |
|---|---|---|---|---|
| Kind | kernel module | kernel module | kernel module | userspace library + CLI |
| Hardware accepted | **this machine only** | 28 CPU codenames | 28+ codenames | many families |
| Checks the firmware before use | **interface, table, ALIB revision** | no | no | table version |
| **Mailbox** | | | | |
| Holds the BIOS lock `\_SB.AM00` | **yes** | no | no | no |
| Waits for an idle mailbox | **refuses if busy** | waits | waits | no: clears and posts |
| Answer timeout | **50 ms, then drain and stop** | 8192 polls | 8192 polls | none: spins forever |
| Serialises all senders | **one path, one mutex** | not its raw `smn` file | not its raw `smn` file | bypasses ryzen_smu's lock through `smn` |
| **Control** | | | | |
| Unknown message numbers | **refused** | sent | sent | not offered |
| Thermal, current, voltage protections | **separate gate, off by default** | open to root | open to root | offered as options |
| Raw register writes for users | **none** | any SMN address | any SMN address | needs them |
| Kernel lockdown | **respected** | ignored | ignored | `/dev/mem` blocked |
| Rate limit | **16, then 1/s** | none | none | none |
| Audit (log, taint, counters) | **every state change** | none | none | none |
| **Telemetry** | | | | |
| Table size used | **`0x1028`, from firmware** | `0xE50` | `0x1028` | `0xE50` |
| Refresh floor | **55 ms, shared** | 1 ms | 1 ms | per call |
| Suspend statistics still work | **yes, measured** | expected no | expected no | depends on backend |
| Layout sanity check | **Tctl canary, disables on mismatch** | none | none | none |
| Labels for this table | **measured** | none | none | two wrong here |
| **Strix Halo knowledge** | | | | |
| Per-core CO on cores 8-15 | **verified encoding** | client's choice | client's choice | raw value; the common encoding is refused |
| STAPM limit | **documented as ignored** | sends it | sends it | sold as "sustained power" |

Fair to say: the other three run on many CPUs and machines, and RyzenAdj needs no kernel module at all. That breadth is exactly what this module gives up. "Expected no" is inferred from their cacheable mapping of the same page, not tested. Every other cell was read from their source (`ryzen_smu` at `d298366`, the fork at `2ffbd7b`, RyzenAdj at `master`, all late 2026) or measured on this machine; details in [Findings](https://seamanticus.github.io/strix_halo_smu/07-findings.html#710-other-tools-on-this-machine).

## Features

- **Identity guard.** Loads only on AMD family 0x1A model 0x70 (Strix Halo), with the verified boards and root complexes listed above.
- **Firmware contract.** Loads only if the SMU interface version, PM table version and size, and ALIB revision match a verified set.
- **BIOS-safe MP1 access.** Every MP1 transaction holds the firmware's own AML mutex `\_SB.AM00`, with 50 ms bounds, and refuses to send into a busy mailbox.
- **Message catalogue.** Every message number is classed read, set, safeguard, table or deny, from BIOS evidence and hardware tests. Unknown numbers are refused.
- **Two independent load-time gates**, closed by default: `allow_safeguard_writes` (thermal, current and protection limits) and `allow_unlisted` (uncatalogued numbers). They cannot be changed while the module runs.
- **Full PM table** (0x1028 bytes), size taken from the firmware, refreshed at most every 55 ms, shared by all readers, with a `CLOCK_MONOTONIC` timestamp.
- **Temperature canary.** After each refresh, table Tctl is checked against the hardware sensor `k10temp` reads. A mismatch over 3 C disables the table instead of serving misread data.
- **Fault containment.** On an SMU timeout, the module drains under the lock, then refuses all further sends until reloaded.
- **Send budget.** 16 messages per burst, then 1 per second, per mailbox, so no program can starve the BIOS.
- **Audit trail.** Every state-changing send is logged in full (all arguments, sender, pid), taints the kernel `CPU_OUT_OF_SPEC`, and is counted in a root-only `send_stats` file.
- **Lockdown aware.** State-changing messages obey `LOCKDOWN_MSR`, like the kernel's MSR driver.
- **`shsctl`**: a command-line tool with readable output, live monitoring, undervolt and power-limit commands, dry-run, and plain-English errors.
- **`libshs`**: a small C library with named, verified table fields and encoders for verified messages.

## Technical insights

Measured on this machine, and detailed in [the manual](https://seamanticus.github.io/strix_halo_smu/):

- **Sustained power is governed by Skin Temperature Tracking**, not STAPM. Table word `0x000` is the STT power cap: 71 W with skin headroom, settling at 48 W as the skin estimate reaches its 46 C limit. [More](https://seamanticus.github.io/strix_halo_smu/07-findings.html#72-what-limits-sustained-power-stt)
- **STAPM (MP1 0x14) is accepted and ignored** on this firmware, across profiles and without `amd_pmf`. [More](https://seamanticus.github.io/strix_halo_smu/07-findings.html#73-stapm-is-accepted-but-has-no-effect)
- **`amd_pmf` overwrites fast and slow limits** on every power-profile change. [More](https://seamanticus.github.io/strix_halo_smu/07-findings.html#74-amd_pmf-owns-the-fast-and-slow-limits)
- **Per-core Curve Optimizer needs the CCD-split encoding** `(core / 8) << 28 | (core % 8) << 20 | steps`. The flat `core << 20` used by G-Helper and UXTU is refused for cores 8-15. [More](https://seamanticus.github.io/strix_halo_smu/07-findings.html#75-curve-optimizer)
- **The PM table averages** over the time since the previous read. Poll steadily when measuring. [More](https://seamanticus.github.io/strix_halo_smu/05-pm-table.html#52-timing-read-this-before-measuring-anything)
- **The BIOS's `ppt_pl1_spl` sets the STT power limit** (MP1 0x4A), not STAPM. [More](https://seamanticus.github.io/strix_halo_smu/07-findings.html#77-bios-power-and-thermal-values-per-profile)
- **RyzenAdj's Tctl offset (0x5C) is a filtered value** lagging up to 14 C; real Tctl is at `0xB38`. [More](https://seamanticus.github.io/strix_halo_smu/05-pm-table.html#53-offset-map)
- **The telemetry table shares a page with `amd_pmc`'s suspend statistics**, so it must be mapped uncached. [More](https://seamanticus.github.io/strix_halo_smu/07-findings.html#711-suspend-statistics-and-the-shared-table-page)

## Supported hardware

| Component | Value |
| --- | --- |
| Machine | ASUS ROG Flow Z13 (2025), board `GZ302EA` |
| CPU | AMD Ryzen AI MAX+ 395, family 0x1A model 0x70 |
| BIOS interface (MP1 0x03) | 25 |
| PM table (RSMU 0x06) | version `0x0064020C`, size `0x1028` |
| ALIB SSDT `AmdTable` revision | 2 |

Verified on BIOS GZ302EA.311 (PMFW 10.100.2.0). A BIOS that changes any contract value makes the module refuse to load until it is verified. See [new BIOS versions](https://seamanticus.github.io/strix_halo_smu/08-unknowns.html#85-new-bios-versions) for what to report.

## Installation

You need kernel 6.15 or newer with its headers, a compiler, and `make`. For the permanent install you also need `dkms`; `make install` tells you the exact package to install on Arch, Fedora or Debian/Ubuntu if anything is missing. Full details, Secure Boot notes and troubleshooting: [Installation](https://seamanticus.github.io/strix_halo_smu/03-install.html).

`make` puts everything it builds in `build/`; the source tree stays clean.

### Try it (lost on reboot)

```sh
git clone https://github.com/seamanticus/strix_halo_smu
cd strix_halo_smu
make
sudo insmod build/module/strix_halo_smu.ko
sudo build/user/shsctl info
```

> **Nothing persists with `insmod`.** After a reboot the module is not loaded, and every value you set is gone. Unload with `sudo rmmod strix_halo_smu`. Unloading does not undo values already sent; reboot or send the default (for example `shsctl co-all 0`).

### Install for good (one command, loads at every boot)

```sh
make
sudo make install
```

This registers the module with DKMS (rebuilt automatically on every kernel update), installs `shsctl`, `libshs` and the headers under `/usr/local`, enables loading at boot, and loads it now.

### Remove

```sh
sudo make uninstall
```

Do not run it alongside `ryzen_smu`.

## Usage

```sh
sudo shsctl info                 # firmware, gates, taint
sudo shsctl table                # labelled snapshot: power, limits, temperatures, per-core
sudo shsctl watch                # live, one line per second
sudo shsctl co-all -10           # undervolt all cores by 10 steps; 0 = factory
sudo shsctl co-core 3 -15        # one core
sudo shsctl fast-limit 45        # burst power ceiling, W
sudo shsctl slow-limit 30        # sustained power ceiling, W
sudo shsctl -n co-all -10        # dry run: show what would be sent
shsctl help co-all               # details and safe-use notes per command
```

Everything is lost on reboot. Curve Optimizer is also lost on suspend, and power limits on a power-profile change. Start undervolting at -5 and go down in steps of 5, testing each.

- **New to this?** Read the [shsctl user guide](https://seamanticus.github.io/strix_halo_smu/shsctl.html).
- **Writing a client?** See the [programming interface](https://seamanticus.github.io/strix_halo_smu/04-interface.html) and the [message glossary](https://seamanticus.github.io/strix_halo_smu/06-glossary.html).

## Documentation

The [manual](https://seamanticus.github.io/strix_halo_smu/) covers concepts from scratch, with diagrams of the mailbox, the safety model, the interface, the PM table layout, every catalogued message with its risks and sources, all measurements, open questions, the test suite, and sources. Its source is the Markdown in [`docs/`](docs/), which also reads fine on GitHub.

The diagrams are generated: `python3 tools/diagrams.py` rewrites `docs/assets/diagrams/*.svg`, and fails if any label would overflow its block.

## Contributions

Patches are very welcome. Bug reports, measurements and corrections to the documentation count as much as code.

- **A newer BIOS?** The most valuable contribution right now. Open an issue with the module's load line from `sudo dmesg | grep strix_halo_smu` and `cat /sys/class/dmi/id/bios_version`; [new BIOS versions](https://seamanticus.github.io/strix_halo_smu/08-unknowns.html#85-new-bios-versions) lists what else helps.
- **Another Strix Halo machine?** Support means reading its BIOS and measuring it as this one was, then adding it as a separate verified entry. Start with an issue.
- **An unknown message or table offset?** The [open questions](https://seamanticus.github.io/strix_halo_smu/08-unknowns.html) list them. A message enters the catalogue only with BIOS evidence, or two independent sources plus a hardware measurement, so include the evidence.
- **Code:** keep `make W=1` and CI clean, match the surrounding style, and say in the commit message what was measured and how. Changes that send new messages need a test under `tests/` with a no-send control run.

## Credits

This module stands on the work of the projects that mapped AMD's SMU in the open: [RyzenAdj](https://github.com/FlyGoat/RyzenAdj), [ryzen_smu](https://github.com/amkillam/ryzen_smu) and the [CkNoSFeRaTU fork](https://github.com/CkNoSFeRaTU/ryzen_smu), [Universal x86 Tuning Utility](https://github.com/JamesCJ60/Universal-x86-Tuning-Utility), [ZenStates-Core](https://github.com/irusanov/ZenStates-Core), [G-Helper](https://github.com/seerge/g-helper), [ZenMaster](https://github.com/HorizonUnix/ZenMaster), [PawnIO](https://github.com/namazso/PawnIO.Modules) and [z13ctl](https://github.com/dahui/z13ctl). The comparison above lists where this module differs; it would not exist without them. Thanks also to the GZ302EA owner who posted a full table dump in [RyzenAdj #363](https://github.com/FlyGoat/RyzenAdj/issues/363), and to AMD for the SMU headers published in the Linux kernel. What was taken from each, and what held up, is in [Sources](https://seamanticus.github.io/strix_halo_smu/10-sources.html).

## Disclosure

- **Not affiliated with, endorsed by, or supported by AMD or ASUS.** Names are used only to identify the hardware.
- **Use at your own risk.** Undervolting and changing power limits run hardware outside its factory settings. A too-negative undervolt crashes the machine and can corrupt unsaved data. The safeguard gate exists because some messages can cause lasting damage if misused. No warranty of any kind, as stated in the licences.
- **The kernel is tainted** (`O` for the out-of-tree module, `S` after the first state-changing message) until reboot. Mention it in any kernel bug report.
- **SMU messages and table offsets are undocumented by AMD.** Everything here was reverse-engineered or measured. "Verified" means measured on one GZ302EA, BIOS 311.

## License

MIT (see [`LICENSE`](LICENSE)), except the kernel module source, `strix_halo_smu.c`, which is dual `GPL-2.0 OR MIT`. The module calls kernel functions exported to GPL-compatible modules only (`amd_smn_read/write`, `dmi_match`, `region_intersects`), and the kernel accepts MIT only as `Dual MIT/GPL`. It may still be used under MIT.

The documentation site and diagrams use [JetBrains Mono](https://github.com/JetBrains/JetBrainsMono), Copyright 2020 The JetBrains Mono Project Authors, under the SIL Open Font License 1.1 ([`docs/assets/fonts/OFL.txt`](docs/assets/fonts/OFL.txt)). The diagrams embed a subset of it.
