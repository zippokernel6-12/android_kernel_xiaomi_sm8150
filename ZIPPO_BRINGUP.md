# Lenovo Z6 Pro (zippo): experimental Linux 6.12 bring-up

**Do not boot or flash the current experimental artifacts.** A successful
Image/DTB compilation does not establish hardware or Android compatibility.

## Boot image contract from the existing LineageOS device tree

References (pinned source revisions):

- [Zippo BoardConfig.mk](https://github.com/LineageOS/android_device_lenovo_zippo/blob/e641870ae711cc18fbaac7403a55ebfb47b777a9/BoardConfig.mk)
- [SM8150 common BoardConfigCommon.mk](https://github.com/LineageOS/android_device_lenovo_sm8150-common/blob/ad80a6f5272d843ced8c4cd734b35e2ea3a28cac/BoardConfigCommon.mk)
- [Android v1 boot header structure](https://github.com/aosp-mirror/platform_system_core/blob/android-10.0.0_r47/mkbootimg/include/bootimg/bootimg.h)

| Setting | Downstream value |
| --- | --- |
| Boot header | 1 |
| Kernel payload name | Image-dtb |
| Page size | 4096 |
| Kernel base | 0x00000000 |
| Tags offset | 0x00000100 |
| Ramdisk offset | 0x01000000 |
| Boot partition | 100663296 bytes (96 MiB) |
| Separate DTBO | yes |
| DTBO partition | 25165824 bytes (24 MiB) |
| AVB | enabled |

A read-only inspection of a supplied Zippo boot/DTBO pair confirms the
header version, page and partition sizes. The kernel load address is 0x8000,
the ramdisk load address is 0x01000000 and tags address is 0x100.

The original kernel payload is not simply Image + DTB. It begins with
the 16-byte ASCII signature `UNCOMPRESSED_IMG` and a 4-byte little-endian
Image length, followed by the raw ARM64 Image and appended DTB. This matches
the [downstream Image-dtb build rule](https://github.com/LineageOS/android_kernel_lenovo_sm8150/blob/5ec6f5cefe75eb3983a8413cb63a2718f64f4c20/arch/arm64/boot/Makefile).
The supplied image contains one base DTB with msm-id (339, 0x20000) and
board-id (0, 0). The separate DTBO v0 table contains one overlay with
board-id (8, 0) and 85 fragments. Its external fixups refer to the old
downstream DTB symbols, including the UFS and regulator labels. These
are not interchangeable with the Linux 6.12 labels and bindings.
The original overlay confirms UFS VCC=L10A, VCCQ=L9A, VCCQ2=S4A and
VCCQ parent=S8C, but does not establish that the 6.12 drivers can safely
control the entire power chain.

Header v1 has no dedicated DTB fields. Retain the base board-id as a
candidate until bootloader selection of a unified 6.12 board DTB versus
a separate DTBO is established. Do not reuse the original DTBO blindly.
Both supplied images have AVB footer magic; cryptographic verification,
firmware ownership and bootability remain unverified. No original binary
is included in this repository.

## Read-only inspection of an original boot image

On a development machine, the following helper reads an already obtained
original Zippo boot image and prints JSON metadata. It does not write or unpack
the image, access the device, or generate a new boot image.

    python3 scripts/zippo/inspect_boot_header.py /path/to/original/boot.img --dtbo /path/to/original/dtbo.img

It is intentionally limited to header v1 and checks declared payload bounds,
page size and the configured boot partition size. It reports the kernel magic
and the presence of AVB footer magic, which is not signature verification.
It identifies the Lenovo wrapper and root identifiers of appended DTBs and
DTBO entries, but does not apply overlays or validate the ramdisk or AVB
signature.

## Remaining prerequisites before any start attempt

- Preserve the supplied original boot and DTBO backups; validate how the
  actual bootloader selects the board and applies overlays.
- Compare the original reserved memory and final DTB, including any overlays.
- Confirm the PMIC/RPMh supply topology, firmware ownership and UFS enablement.
- Verify charger and USB-C ownership, role switching and VBUS behavior.
- Confirm a reliable recovery path and available logging. The downstream
  command line uses `earlycon=msm_geni_serial,0xa90000`; physical UART access
  and operation with the 6.12 driver are not yet established. Ramoops is
  prepared but persistence across reboot has not been tested.
- Check Android vendor module/ABI, boot ramdisk and verified-boot compatibility.

The CI output is deliberately limited to experimental Image and DTB plus
diagnostics and checksums; it is not an Android boot image.

## Watchdog, reset and fixed memory checks

The supplied downstream base DTB locates the AP watchdog at 0x17c10000
(length 0x1000), matching the existing SM8150 Linux 6.12 watchdog node.
The Zippo defconfig already requests QCOM_WDT. Do not copy the legacy
watchdog pet/bark timings or enable a new reset policy simply from the
old binding.

The downstream PS_HOLD resource is at 0x0c264000. The legacy IMEM restart
reason is a different mechanism from the 6.12 PON reboot-mode driver.
The current port keeps PSCI reset handling and does not opt into the
Raphael-specific warm-reset properties. Ramoops persistence and recovery
restart behavior require a physical test.

The image workflow checks all 20 fixed intervals from the supplied base
DTB with `scripts/zippo/check_reserved_memory.py`. Splits are allowed,
missing required coverage and overlapping fixed reservations fail CI. The
xbl/AOP range may include additional reserved memory in the 6.12 tree;
the check does not shrink it. Dynamic DMA pools, firmware ownership and
runtime memory mapping are not certified by the check.

## Built-in UFS dependencies

The SM8150 global clock controller (`SM_GCC_8150`) supplies clocks and
resets used by the UFS host and PHY as well as many other peripherals.
The Zippo defconfig now requests this driver and `PHY_QCOM_QMP_UFS`
explicitly. CI verifies the resolved built-in driver selections, including
RPMh/Command DB, regulators, interconnect, SMMU, UFS core/platform/host and
inline encryption, before compiling the Image.

The original VCCQ parent S8C is represented via the PM8150 regulator input
group (vdd-l6-l9-supply), not an unsupported downstream UFS-specific
property. The PHY power domain is already provided by the SM8150 SoC
description. Upstream battery input and firmware ownership remain open.
The UFS controller and PHY still have status disabled; a passing config
check does not establish device runtime support.

## Experimental power isolation gate

CI checks explicit disabled status in the compiled DTB for the UFS host and
PHY, both USB controllers, USB1 PHYs, candidate RPMh regulator groups and
fixed S4A supply, both PM8150B SPMI nodes, Type-C and VBUS. This prevents
accidental activation of these draft nodes while supply ownership is open.
It does not verify physical isolation or runtime firmware behavior.

## Android ramdisk, storage configuration and legacy encryption

Pinned downstream references:

- [Common fstab](https://github.com/LineageOS/android_device_lenovo_sm8150-common/blob/ad80a6f5272d843ced8c4cd734b35e2ea3a28cac/init/fstab.qcom)
- [Common init script](https://github.com/LineageOS/android_device_lenovo_sm8150-common/blob/ad80a6f5272d843ced8c4cd734b35e2ea3a28cac/init/init.target.rc)
- [SM8150 perf defconfig](https://github.com/LineageOS/android_kernel_lenovo_sm8150/blob/5ec6f5cefe75eb3983a8413cb63a2718f64f4c20/arch/arm64/configs/vendor/sm8150-perf_defconfig)
- [LineageOS libfscrypt options](https://github.com/LineageOS/android_system_extras/blob/378b92d7f4511cb3f23a34fecc694b9704530374/libfscrypt/fscrypt.cpp)
- [Downstream fscrypt policy validation](https://github.com/LineageOS/android_kernel_lenovo_sm8150/blob/5ec6f5cefe75eb3983a8413cb63a2718f64f4c20/fs/crypto/policy.c)

The existing Android boot image contains a separate ramdisk. Request
`BLK_DEV_INITRD=y` explicitly, as in the downstream defconfig;
`BOOT_CONFIG` already selects it when bootconfig is not embedded.
The Image CI now checks the resolved built-in Android Binder/Binderfs,
SELinux, ramdisk, device-mapper, filesystem and encryption options.
The fstab uses logical ext4 partitions during first-stage mount and
ext4 or F2FS with inline encryption and quota for userdata, plus vfat
for firmware partitions. These config checks are prerequisites only.

There is a concrete userdata compatibility gap. Both userdata fstab
entries set `fileencryption=ice` and a metadata-encryption key directory.
The referenced LineageOS libfscrypt maps `ice` to the downstream private
contents mode 127; the downstream kernel accepts that mode. The 6.12
`include/uapi/linux/fscrypt.h` and `fs/crypto/policy.c` do not define or
accept it. Enabling inline encryption or dm-default-key does not make
an existing mode-127 filesystem readable. Do not silently substitute
another mode, change fstab, bypass encryption or reformat userdata.
The actual installed userspace, on-disk fscrypt policies, key handling
and a data-preserving migration/compatibility plan must be established
before any userdata mount attempt.

The common init script also waits for
`/dev/block/platform/soc/1d84000.ufshc` and references downstream vendor
audio and WLAN modules. Neither the actual UFS sysfs/by-name layout nor
the old module ABI is certified by an Image build; both need independent
validation. Ramdisk compression, AVB and the bootloader DTB selection
remain unverified. Storage and USB stay disabled.

## Draft UFS supply reference checks

The Image CI now checks nine compiled DTB supply phandles against their
intended provider nodes. The host VCC/L10A, VCCQ/L9A, VCCQ2/S4A and
L9A parent S8C follow the original overlay evidence recorded above.
The PHY L5A/L3C and intermediate BOB/S6A/S8C mappings are still draft
mappings from the board fragment, not independently verified wiring.
The PHY binding (Documentation/devicetree/bindings/phy/qcom,sc8280xp-qmp-ufs-phy.yaml)
requires both analog supply references. Checking their identity prevents
silent drift but does not establish correct voltages, sequencing, upstream
battery input or firmware ownership. No hardware status is changed.

## Ramdisk signature and decoder checks

The read-only v1 inspector reports the first ramdisk signature in
`ramdisk.format`. It reads up to six bytes within the declared payload.
It does not decompress or verify archives, or identify subsequent members.
The Image workflow checks RD_GZIP and RD_LZ4 in the resolved configuration
(both default to y in usr/Kconfig). The legacy LZ4 archive magic in
lib/decompress_unlz4.c differs from the modern LZ4 frame signature.
Do not infer frame support from RD_LZ4. The original ramdisk format
still needs confirmation against the actual boot partition image.

## UFS PHY voltage constraints

The [Zippo overlay source](https://github.com/LineageOS/android_kernel_lenovo_sm8150/blob/5ec6f5cefe75eb3983a8413cb63a2718f64f4c20/arch/arm64/boot/dts/qcom/lenovo-zippo-sm8150-mtp-overlay.dts)
includes [sm8150-mtp.dtsi](https://github.com/LineageOS/android_kernel_lenovo_sm8150/blob/5ec6f5cefe75eb3983a8413cb63a2718f64f4c20/arch/arm64/boot/dts/qcom/sm8150-mtp.dtsi#L271-L281),
which maps vdda-phy to [L5A](https://github.com/LineageOS/android_kernel_lenovo_sm8150/blob/5ec6f5cefe75eb3983a8413cb63a2718f64f4c20/arch/arm64/boot/dts/qcom/sm8150-regulator.dtsi#L199-L207)
and vdda-pll to [L3C](https://github.com/LineageOS/android_kernel_lenovo_sm8150/blob/5ec6f5cefe75eb3983a8413cb63a2718f64f4c20/arch/arm64/boot/dts/qcom/sm8150-regulator.dtsi#L753-L761).
The standalone DTB workflow checks both minimum and maximum constraints
against those downstream definitions (880000 and 1200000 microvolts,
respectively). The Image workflow checks the consumer references.

The downstream PHY also declares vdda-phy-always-on and maximum loads
of 90200 and 19000 microamps. These are legacy driver settings. The
voltage checks do not establish equivalent runtime votes, safe power
sequencing, or physical wiring. Keep the PHY and suppliers disabled
pending verification of these assumptions and firmware ownership.

## UFS PHY regulator lifetime

The [downstream PHY driver](https://github.com/LineageOS/android_kernel_lenovo_sm8150/blob/5ec6f5cefe75eb3983a8413cb63a2718f64f4c20/drivers/phy/qualcomm/phy-qcom-ufs.c#L461-L498)
keeps its enable reference for an always-on supply and requests zero
load on disable. This applies to L5A in the MTP fragment above. L3C
follows the ordinary disable path.

In [the 6.12 QMP driver](drivers/phy/qualcomm/phy-qcom-qmp-ufs.c),
`qmp_ufs_com_exit()` releases both regulator votes after asserting reset
and disabling clocks. Other consumers and firmware can still hold a rail
on. This driver does not apply the legacy per-supply load settings.
The standalone DTB check rejects the old PHY consumer properties for
both rails, which the [binding](Documentation/devicetree/bindings/phy/qcom,sc8280xp-qmp-ufs-phy.yaml)
does not accept. A provider-wide always-on constraint would affect all
consumers. Before enabling UFS, verify shared consumers, RPMh votes and
L5A retention requirements across suspend and resume on Zippo.

## Shared L5A and UFS link state

The [downstream USB description](https://github.com/LineageOS/android_kernel_lenovo_sm8150/blob/5ec6f5cefe75eb3983a8413cb63a2718f64f4c20/arch/arm64/boot/dts/qcom/sm8150-usb.dtsi#L136-L154)
uses PM8150 L5A for usb2_phy0. The [Lenovo common override](https://github.com/LineageOS/android_kernel_lenovo_sm8150/blob/5ec6f5cefe75eb3983a8413cb63a2718f64f4c20/arch/arm64/boot/dts/qcom/lenovo-sm8150/common/sm8150-usb.dtsi)
selects that PHY for high-speed USB. In the 6.12 draft, USB1 HS
(vdda-pll) and UFS (vdda-phy) both reference L5A. Standalone DTB CI
checks these two references and disabled status for both PHYs and the
PM8150 regulator group. This covers the draft consumers only.

In [ufs_qcom_setup_clocks](drivers/ufs/host/ufs-qcom.c), clock gating
in Hibern8 skips PHY power-off. With the link off, the host requests
PHY power-off and the QMP disable path releases its regulator votes.
Clock enable requests PHY power-on if its power count is zero.
The [USB HS driver](drivers/phy/qualcomm/phy-qcom-snps-femto-v2.c)
takes and releases its own votes at PHY init and exit. A disabled USB
PHY cannot be relied on to retain L5A. For future hardware validation,
distinguish Hibern8 from link-off suspend and compare L5A votes before
suspend and after resume with USB inactive. Actual rail state and
firmware votes remain unknown.

## Parent rail audit and downstream snapshots

Compare the [Lenovo regulator definitions](https://github.com/LineageOS/android_kernel_lenovo_sm8150/blob/5ec6f5cefe75eb3983a8413cb63a2718f64f4c20/arch/arm64/boot/dts/qcom/sm8150-regulator.dtsi)
with the [RPMh driver](drivers/regulator/qcom-rpmh-regulator.c).
Values below are millivolts. The last column intersects the draft bounds
with the driver's discrete selectors, excluding bypass operation.

| Rail | RPMh resource | Draft and downstream bounds | Selectable range (step) |
| --- | --- | --- | --- |
| S6A | smpa6 | 920–1128 | 920–1128 (4) |
| S8C | smpc8 | 1352–1352 | 1352 (8) |
| BOB | bobc1 | 3008–4000 | 3032–3992 (32) |

The downstream BOB starts with a 3312 mV request and PASS mode.
3312 mV is not a 6.12 BOB selector. Do not copy that request or infer
the actual output in bypass. At the lowest selectable BOB setting
the proposed USB L2A output (3072 mV) exceeds its input by 40 mV.
Verify the operating mode, input and dropout margin before enabling
that path. The three upstream inputs remain unverified for Zippo.
Physical Zippo wiring and firmware ownership still need confirmation.

To inspect a pre-existing, complete text snapshot from the original
kernel's debugfs regulator/regulator_summary, run locally:

    python3 scripts/zippo/inspect_regulators.py /path/to/regulator_summary

The reader targets the [downstream column format](https://github.com/LineageOS/android_kernel_lenovo_sm8150/blob/5ec6f5cefe75eb3983a8413cb63a2718f64f4c20/drivers/regulator/core.c).
It reports selected rails, direct voltage consumers, kernel use counts,
reported voltage and parent nesting. A null parent means no parent was
shown. Missing names, zero readings and absent consumers do not prove
physical disconnection. A snapshot cannot establish suspend retention
or firmware votes. No device access or original image is required by
the reader. Review the filtered JSON before sharing it.

## UFS host load votes and VCC startup

The [LineageOS Lenovo regulator definitions](https://github.com/LineageOS/android_kernel_lenovo_sm8150/blob/5ec6f5cefe75eb3983a8413cb63a2718f64f4c20/arch/arm64/boot/dts/qcom/sm8150-regulator.dtsi#L285-L320)
and [host description](https://github.com/LineageOS/android_kernel_lenovo_sm8150/blob/5ec6f5cefe75eb3983a8413cb63a2718f64f4c20/arch/arm64/boot/dts/qcom/sm8150-mtp.dtsi#L283-L300)
give the following values in microamps:

| Supply | Provider | Host maximum | HPM threshold |
| --- | --- | ---: | ---: |
| VCCQ | L9A (PMIC5 NLDO) | 700000 | 30000 |
| VCC | L10A (PMIC5 PLDO) | 750000 | 10000 |

The [RPMh driver](drivers/regulator/qcom-rpmh-regulator.c) has matching
thresholds. Its optimum-mode callback uses aggregate load. Without load
permission and an allowed mode mask, [drms_uA_update](drivers/regulator/core.c)
can return success without changing mode. The draft now permits LPM and
HPM for these two rails. The group and host remain disabled. No initial
mode, proxy vote, or voltage change is implied.

The [downstream parser](https://github.com/LineageOS/android_kernel_lenovo_sm8150/blob/5ec6f5cefe75eb3983a8413cb63a2718f64f4c20/drivers/scsi/ufs/ufshcd-pltfrm.c#L195-L215)
reads 2504–2950 mV for VCC. With low-voltage support declared, the
[downstream core](https://github.com/LineageOS/android_kernel_lenovo_sm8150/blob/5ec6f5cefe75eb3983a8413cb63a2718f64f4c20/drivers/scsi/ufs/ufshcd.c#L9844-L9850)
requests 2950 mV before low-voltage mode. Its
[transition](https://github.com/LineageOS/android_kernel_lenovo_sm8150/blob/5ec6f5cefe75eb3983a8413cb63a2718f64f4c20/drivers/scsi/ufs/ufshcd.c#L8562-L8596)
requires a device reporting UFS 3.0 or newer and cycles VCC during
initialization. The 6.12 PLDO table offers 2944 and 2952 mV around that
request. Neither is an established substitute. Keep the provider bounds
unchanged and verify the actual device revision and startup requirements
before activation. The L9A reference-clock and S8C parent load votes
also remain unresolved. A supply phandle alone does not reproduce them.

## Touch and display inventory

The [Zippo overlay](https://github.com/LineageOS/android_kernel_lenovo_sm8150/blob/5ec6f5cefe75eb3983a8413cb63a2718f64f4c20/arch/arm64/boot/dts/qcom/lenovo-zippo-sm8150-mtp-overlay.dts)
includes both the common display list and the final board overrides.
Use the following paths at that same Lenovo kernel revision.

- `arch/arm64/boot/dts/qcom/lenovo-sm8150-overlay/zippo/lenovo-zippo.dtsi`
  lists Synaptics DSX at 0x20 and FocalTech FTS at 0x38 on SE17 I2C.
  Both reference TLMM 54 for reset and 122 for IRQ. Do not instantiate
  both clients. The Goodix fingerprint include is not evidence of GT9886 touch.
- `arch/arm64/configs/vendor/lenovo/zippo.config` selects both driver
  families. The downstream `drivers/input/touchscreen/synaptics_dsx/synaptics_dsx_core.c`
  handles RMI4 F11 and F12. Build the corresponding 6.12 input functions
  and I2C transport in [rmi4](drivers/input/rmi4/Makefile) without a DT client.
  This does not establish gesture, firmware or reset compatibility.
- The [6.12 binding](Documentation/devicetree/bindings/input/syna,rmi4.yaml)
  uses `syna,rmi4-i2c`. The transport requests vdd and vio, while DSX names
  avdd and vdd. Confirm rail mapping, sequencing, IRQ polarity and the fitted
  controller before binding. FTS alone does not identify an EDT-compatible chip.
- `arch/arm64/boot/dts/qcom/lenovo-sm8150/common/sm8150-sde-display.dtsi`
  adds SMD639 and Tianma NT37700 command-mode panels. The shared list does
  not establish which panel is fitted or validate the inherited EA8076
  command sequence. Verify panel selection, DSI timing, reset and supplies
  before adding a panel endpoint. No touch or display power changes here.

### FT3518 application-mode input

At the Lenovo revision linked above, see
[the FocalTech configuration](https://github.com/LineageOS/android_kernel_lenovo_sm8150/blob/5ec6f5cefe75eb3983a8413cb63a2718f64f4c20/drivers/input/touchscreen/focaltech_touch/focaltech_config.h)
and adjacent focaltech_common.h, focaltech_core.h and focaltech_core.c.
They select FT3518, check 0x54/0x52 at 0xa3/0x9f and read register zero
for a three-byte header plus six bytes per contact. Zippo specifies five
contacts. The [input driver](drivers/input/touchscreen/ft3518.c) rejects
invalid slots and inconsistent active counts before emitting a frame.
It assumes a complete contact snapshot and releases omitted slots.
Validate these assumptions against real frames, including a final lift.

Both Lenovo panel files in the common directory above describe 1080 x 2340
at 60 Hz. The Tianma firmware filename and downstream panel selection
check are clues only. Confirm the bootloader panel choice and touch ID
together. The touch driver imports no firmware or legacy overlay.

Only the I2C device ID is registered. There is no board client. Power,
reset, IRQ configuration, coordinate bounds and suspend/resume sequencing
must be established before instantiation. The 12-bit input range is the
wire format fallback. No controller writes for tuning or updates are used.

### Identify the running downstream display and input pair

On a known Zippo running the existing Lenovo LineageOS kernel, run from
the source root with an already authorized ADB connection:

```sh
adb shell sh < scripts/zippo/inspect_display.sh
```

Only share the single summary line. Do not send the command line or images.
No root, reboot, I2C probing or device file changes are required.
If Android denies read access, leave the result incomplete.

The [Lenovo selector](https://github.com/LineageOS/android_kernel_lenovo_sm8150/blob/5ec6f5cefe75eb3983a8413cb63a2718f64f4c20/drivers/gpu/drm/msm/dsi-staging/dsi_display.c)
tests for tianma in msm_drm.dsi_display0. In that revision the FocalTech
core requires 1 and registers fts_ts. The Synaptics DSX core requires 0
and uses synaptics_dsx from include/linux/input/synaptics_dsx.h.
An empty value can also yield 0. Require exact primary labels from
sm8150-sde-display.dtsi before inferring either pair. Ignore topology
suffixes. Conflicting readings override any apparent match.

A consistent result identifies the downstream software selection only.
Both panel sources specify reset levels 0 for 3 ms then 1 for 12 ms.
Verify the physical polarity and shared supply sequencing separately.
The 6.12 defconfig selects DRM_QCOM_SDE, whose msm-sde/msm/dsi/dsi_display.c
matches qcom,dsi-display. The disabled SM8150 MDSS tree alone does not
provide this display node. Resolve that interface before adding endpoints.

### Isolated command-mode timings

The [display fragment](arch/arm64/boot/dts/qcom/sm8150-lenovo-zippo-display.dtsi)
keeps both profiles under disabled MDSS. At Lenovo revision
5ec6f5cefe75eb3983a8413cb63a2718f64f4c20 in the common panel directory
above, dsi-panel-smd639-amoled-fhd-cmd.dtsi specifies 1107000000 Hz
and dsi-panel-tianma-nt37700-amoled-cmd.dtsi specifies 1094000000 Hz.
Keep the distinct horizontal and vertical intervals with their clocks.
These are the panel clockrate fields read by
[the SDE parser](drivers/gpu/drm/msm-sde/msm/dsi/dsi_panel.c).

The target dsi_display.c looks up a boot override by node name or
follows qcom,dsi-default-panel. Neither profile uses a legacy display
label as its node name. Neither is linked to a display. Resolve controller
and PHY routing, power, reset polarity, compression and panel commands
before integration. A DSC reference in a name is insufficient evidence.

### Command-mode panel initialization and shutdown

The isolated timing nodes now carry the normal LP on/off sequences
from the two pinned Lenovo panel files above. No HBM, fingerprint,
doze or firmware commands were added as separate modes. Keep both
profiles and MDSS disabled and unlinked.

The [Lenovo parser](https://github.com/LineageOS/android_kernel_lenovo_sm8150/blob/5ec6f5cefe75eb3983a8413cb63a2718f64f4c20/drivers/gpu/drm/msm/dsi-staging/dsi_panel.c)
uses byte 1 as the last-command marker and byte 3 to request ACK.
All four source sequences use channel zero and no ACK. The 6.12
[packet parser](drivers/gpu/drm/msm-sde/msm/dsi/dsi_panel.c) uses
the upper bits of byte 1 for routing and reads flags from byte 3.
Clear byte 1 and set MIPI_DSI_MSG_BATCH_COMMAND (bit 6) in byte 3
only on non-final packets. Preserve the delays, including the 120 ms
wait on the SMD639 batched 0x55 packet. Verify the actual host flush
and delay behavior before enabling either display.

DTB CI reverses this encoding and checks the four original byte streams
against pinned digests. SMD639 has 9 on and 2 off packets. NT37700 has
50 on and 2 off. This checks data fidelity only. Power sequencing,
controller routing and the fitted panel remain unverified.

### Disabled DSI0 routing and panel supply requirements

At the pinned Lenovo kernel revision above, under arch/arm64/boot/dts/qcom:

- lenovo-sm8150/common/sm8150-sde-display.dtsi selects controller 0,
  PHY 0 and the byte/pixel mux pair for both displays. It specifies
  one layer mixer, zero compression encoders and one interface.
  sm8150-sde.dtsi identifies controller v2.3 at 0xae94000 and PHY v4.0
  at 0xae94400. The 14 timing bytes match DSI_PHY_TIMING_V4_SIZE.
- sm8150-sde-display.dtsi defines the primary phandle arrays and
  dsi_panel_pwr_supply_vdd_no_labibb. lenovo-sm8150/common/sm8150-mtp.dtsi
  overrides entry 1 from 3.0 V to 1.8 V and supplies the panel GPIOs.
  Preserve the downstream zero GPIO flags. Confirm polarity on hardware.
  The vddio reference is PM8150 L14 and vdd uses an external GPIO 130
  regulator. Neither provider is connected here. Do not copy boot-on.

The [6.12 display parser](drivers/gpu/drm/msm-sde/msm/dsi/dsi_display.c)
reads indices and mux names from the panel, then resolves controller
and PHY phandles on the display. TE belongs on the display. Keep the
primary node unbound and both panels unselected. The upstream controller
and PHY compatibles differ from the SDE v2.3 and v4.0 match tables.
Audit register ranges, clock providers, pin states and power sequencing
before binding. The passive load table does not enable any supply.

### Disabled DSI0 SDE resources

At Lenovo revision 5ec6f5cefe75eb3983a8413cb63a2718f64f4c20 under
arch/arm64/boot/dts/qcom, sm8150-sde.dtsi defines the controller,
DISP_CC access window, six clocks and PHY lane data. sm8150-sde-pll.dtsi
adds the PLL and GDSC windows. sm8150-v2.dtsi overrides the PLL to
7nm v2. Keep the Zippo changes local to DSI0.

The [SDE controller](drivers/gpu/drm/msm-sde/msm/dsi/dsi_ctrl.c)
requires disp_cc_base and named byte/pixel root clocks. The
[PHY](drivers/gpu/drm/msm-sde/msm/dsi/dsi_phy.c) initializes the PLL
on the same node. The v4.0 parser consumes four configuration bytes
and two strength bytes per lane and no per-lane regulator bytes.
The PLL subrange overlaps the downstream 0x760 PHY window by design.
Verify mapping ownership before enabling the controller or PHY.

The [7nm provider](drivers/gpu/drm/msm-sde/msm/dsi/dsi_pll_7nm.c)
publishes byte and DSI outputs at indices 0 and 1. Use the pll_byte
and pll_dsi names recognized by the SDE display parser in place of
legacy mux names. Keep the primary node disabled without a compatible.

No dyn_refresh_base was identified in the checked Lenovo resource
tables. Do not attempt dynamic refresh. Confirm PLL spread-spectrum
settings, GDSC and rail sequencing, pinctrl and interrupt routing
before any activation. No regulator, panel or DSI host is enabled.

### Display pins, interrupt routing and shared PHY supplies

At Lenovo revision 5ec6f5cefe75eb3983a8413cb63a2718f64f4c20 in
arch/arm64/boot/dts/qcom, sm8150-sde-display.dtsi selects the two
panel states defined by sm8150-pinctrl.dtsi. The 6.12 panel driver
looks them up on the display parent. TLMM 6 and 7 use GPIO at 8 mA
without bias when active and 2 mA with pull-down during suspend.
Keep I2C6 and SPI6 disabled because their default states overlap.
Both TE states use GPIO 8 muxed to mdp_vsync with a 2 mA pull-down.
Do not enable TE-based ESD checks until IRQ handoff and mux restore
are verified on hardware.

The downstream sm8150-sde.dtsi controller interrupt starts with index
4. Retain the single cell in sm8150.dtsi for the MDSS interrupt domain.
The [SDE IRQ code](drivers/gpu/drm/msm-sde/msm/sde/sde_core_irq.c)
uses irq_domain_xlate_onecell. Confirm that the eventual SDE master
registers its domain on the actual parent before enabling DSI.

The same downstream controller and PHY entries request L3C at 1.2 V
and 21800 uA, and L5A at 880 mV and 36000 uA respectively. Reference
the existing disabled UFS regulator groups without changing provider
constraints. L5A is also shared with USB. Confirm aggregate load votes,
mode permissions, refgen, GDSC and sequencing before activation.
The panel's own VDD and VDDIO remain disconnected. No GPIO output
level, power-on vote or wake interrupt is requested by this change.

### Disabled FT3518 board integration

The pinned Lenovo Zippo overlay places FT3518 at 0x38 on QUP SE17
(0xc80000, IRQ 373, GCC QUPV3 wrap2 S0). The 6.12 SoC names this
bus i2c17. The source interrupt 0x2002 has falling-edge trigger bits;
the target uses IRQ_TYPE_EDGE_FALLING without the legacy IRQ flag
bits. Downstream focaltech_core.c drives reset 54 low for 20 ms then
high, waits 200 ms and polls the application ID at 100 ms intervals.
The new OF probe requests the two real regulators, asserts/deasserts
the active-low reset and checks both ID bytes without entering boot
or update mode. Devres unwinds the reset and supply votes on failure
or unbind. Non-DT clients still require external power/reset.
The pressure byte and zero-to-0x3f fallback follow the Lenovo report
code; no FOD touch-major or gesture semantics are emulated.

The downstream vdd and vcc_i2c references are PM8150L L9 (L9C)
and PM8150 L14 (L14A). Their regulator constraints are 2704000–2960000
and 1800000–1880000 uV, respectively. The driver requests 2600000–
3300000 uV plus 15000 uA for analog and 1800000 uV for I/O.
The 6.12 RPMh PLDO tables support these ranges and L9C's 10000 uA
HPM threshold. L9C's vdd-l9-l10 parent is not established by the
Lenovo source. L14A shares its input group with L12A and its output
with the display. Retain the disabled RPMh groups; do not copy the
legacy L14A proxy vote or assume panel/touch sequencing. The coordinate
sizes encode the inclusive 1080/2340 downstream maxima, not a measured
sensor coordinate range. Both the bus and controller remain disabled,
as do the QUP wrapper, GPI DMA and all display nodes. Do not enable a DSX
client until selection, IRQ handling and the RMI4 port are validated.
The inactive candidate and scoped reset support are described below.

Android: the pinned common init/init.lenovo.rc, sepolicy/vendor/
genfs_contexts and common.mk expect legacy touch gesture sysfs and
panel0-hbm, including vendor.lineage touch and fingerprint services.
Application-mode multitouch/pressure does not provide these interfaces.
No permissions or HAL workarounds are added. Suspend/resume, gesture
wake, FOD, panel pairing and firmware remain open.

Read-only interface comparison: raphael-6-12/android_hardware_qcom_display_sm8150
derp-17 at 0a3987cd7ed6173afccbba1f69356d5f27c66698 contains
015b3f78b41ce0698ae762add27de45571319eb2 (FOD z-order handling),
22bb67e9e302cf0aadcb51d239e34146d6bd2b92 (DRM post-processing
build flag), and 4b8e228dc9face12cdcbe26d845c37fc2742673e (linear
NV12 decoder output selection). Lenovo Common selects TARGET_USES_FOD_ZPOS
and the 6.12 SDE plane handler already interprets FOD_PRESSED_LAYER_ZORDER.
This is a potential HAL integration issue, not evidence of Zippo panel
or touch behavior. The target defconfig enables DMABUF_ION_COMPAT;
codec output format and DRM post-processing still need a full userspace
build comparison. No Raphael code, hardware data or blob was used.

### Inactive panel VDD/VDDIO topology and SDE power retry

The pinned Lenovo sm8150-sde-display.dtsi defines
display_panel_avdd_eldo as a fixed 1.8 V regulator, enable GPIO 130
active high, with regulator-enable-ramp-delay = 233 us. The Lenovo
common sm8150-mtp.dtsi overrides the panel VDD consumer to this
regulator and selects the 1.8 V constraint. The primary display
therefore references the disabled VDD provider and the already
described L14A VDDIO provider. The 6.12 dsi_panel_vreg_get() takes the
regulators from the display parent, not the individual panel node.
No default panel or compatible is added to the primary display.

6.12 regulator core reads regulator-enable-ramp-delay as enable_time.
Keep the documented value. The source pinctrl has output-high and
a misspelled pintctrl-0 reference; neither is reproduced. Use a
normal pin mux state without specifying an output level and let the
regulator own the GPIO output if it is eventually enabled. Do not copy
regulator-boot-on. The external regulator input (vin-supply) is unverified.
GPIO130 and both regulator groups remain inactive. VDDIO is shared with
touch; L14A permits the modes and load changes for the 62000 uA
panel vote. Both the downstream and 6.12 PLDO_LV thresholds are
10000 uA. The L3C and L5A downstream thresholds and proxy votes
differ from 6.12; no new load permissions or proxy votes are added
to those rails. A source voltage and load request is not a measured
current or evidence of safe shared-rail sequencing.

The existing 6.12 SDE dsi_pwr_enable_regulator() incremented its
reference count even when the first enable failed. That allowed a
later retry to falsely succeed without enabling VDD/VDDIO. Its
enable-error path also skipped restoring the failing rail's load
after regulator_enable() failed. Return before incrementing the
reference count; restore the configured off voltage/load for the
failed rail and for already-enabled rails during unwind. Normal
disable behavior is unchanged; errors during regulator disable and
the real hardware power transition remain to be validated.

The prior Raphael display comparison is unchanged at 0a3987cd7ed6173a.
No new board or HAL assumptions are taken from it, and Lenovo Android
integration remains at the pinned branches. Panel selection, HBM/FOD,
DRM post-processing, gralloc and full Android build validation are
not established by this power-path change.

### Inactive panel brightness and FOD alpha

The two pinned Lenovo panel files give the physical active area as
68 x 147 mm. SMD639 uses DBV and brightness maxima of 1023, NT37700
2047, with minimum 1 for both. The legacy drm_mipi_dsi.c sends the
high byte of the 16-bit DCS brightness first; 6.12 sends the low byte
first. Both legacy profiles lack the old driver's inversion flag.
Set the existing 6.12 qcom,mdss-dsi-bl-inverted-dbv flag to preserve
the Lenovo wire order without changing the common MIPI helper.
The identical 20-pair FOD brightness/alpha LUT is copied exactly,
including its final point at 1023 for NT37700. Both legacy and 6.12
interpolation clamp to that endpoint above it.

Do not infer HBM support from the LUT. The pinned Lenovo SMD639
HBM/FOD sequences change DCS 0x53; NT37700 also changes other
registers and writes 0x51 0x0fff. Legacy Zippo brightness handling
suppresses normal writes while HBM is enabled. The 6.12 DC/HBM
state machine differs; command and brightness restoration semantics,
panel selection and Android FOD remain unverified. No HBM, DC dimming
or doze packets are added here. The SDE FOD setter now rejects modes
without both on/off command sets before changing state or sending
commands, rather than reporting success for an empty command set.
Existing supported command paths are unchanged. The DTB display
check validates the exact brightness limits, physical dimensions,
alpha LUT, and DBV inversion flag for both disabled profiles.

### Inactive normal HBM and NT37700 DBV restore

The pinned Lenovo command-mode panel files supply normal HBM on/off
packets and their LP/HS states. Convert their last-command marker to
the 6.12 SDE batch flag as for the normal initialization commands.
The SMD639 commands only switch DCS control display (0x53). NT37700
switches its page and B4 table and writes maximum HBM DBV 0x0fff.
The normal HBM off table restores the page/B4 table only. The pinned
Lenovo drm_mipi_dsi.c brightness-HBM helper then restores the last
normal DBV, waits 25 ms and writes 0x53 = 0x28 to enable dimming.

Scope the NT37700 extension to lenovo,nt37700-hbm-restore-dbv on the
inactive Tianma panel. Use the existing per-panel scaled DBV cache
(initial 0xff as in Lenovo), keep updating it but suppress physical DBV
writes while normal HBM holds the register. After successful off
packets, send the cached DBV using the existing high-byte-first panel
option, wait 25 ms, then restore 0x53. Failures are returned and do not
mark normal HBM off; a subsequent off request can retry. Both normal
HBM command sets must exist before sending either. No generic DCS
helper or other panel's brightness behavior is changed.

The legacy panel0-hbm backlight supports distinct fingerprint and
sunlight requests (including a future-on request); its global
suppression flag is set for fingerprint requests, not sunlight.
The new scope protects the normal HBM register from a normal DBV
update; it does not claim compatibility with that legacy ABI. FOD
command sets, doze, DC and the Android fingerprint/HBM HAL mapping
remain unported. Panel selection, hardware sequencing, partial
command-write recovery and the actual display remain unverified.
Both profiles stay disabled and unlinked. The compiled DTB checker
compares the four additional normal HBM packet digests, LP/HS states
and the per-panel restore flag with the pinned source.

### Inactive FOD HBM and completion notification

The pinned Lenovo SMD639 and NT37700 profiles each provide separate
HBM-FOD on/off packets. Preserve the SMD639 unlock/register/lock batch
and the 0x10 ms waits, and the NT37700 page/B4/0x51 sequence. The
pinned legacy driver uses the LP on and HS off command states. The
compiled DTB checker verifies all twelve packet digests and states.
Both panels remain disabled and have no default selection.

The legacy sde_connector_update_fod_hbm() restores normal backlight
on dim-layer release after calling dsi_panel_set_fod_hbm(false).
The 6.12 NT37700 path now saves normal DBV during FOD as well as
normal HBM and sends that saved DBV after FOD off, unless normal HBM
is requested. Do not copy the 25 ms/0x53 normal-HBM-off tail into the
FOD-only release: it is not present in the legacy dim-layer path.
Combined HBM/FOD transitions and dimming remain to be tested on hardware.
Require paired command sets and retain the prior FOD software state
when a transfer or restore fails and mark the transition for retry,
even if the next requested state changes. We cannot infer physical
state after a partial transfer. Keep both
Zippo candidates normal-mode-only for FOD; block entry into LP1/LP2 while
FOD is active or needs retry and reject FOD requests in doze. Doze data is not added.
Clear the FOD software state on panel off. The SDE connector now
checks the per-display completion state and updates fod_ui only on a
successful transition, rather than consuming the transition via a
shared atomic flag before I/O. Panel disable clears the notification.

Android reference (LineageOS/android_device_lenovo_sm8150-common at
ad80a6f5272d843ced8c4cd734b35e2ea3a28cac): fingerprint/UdfpsExtension.cpp
sets FOD_PRESSED_LAYER_ZORDER on touch; kernel plane/CRTC code already
creates the FOD dim layer. BiometricsFingerprint.cpp sends 1/0 to the
legacy soc:qcom,dsi-display-primary/hbm to request dim-layer HBM, polls
fod_ui, then calls the Goodix extension COMMAND_NIT. The 6.12 hbm
attribute instead controls sunlight HBM, while fod_hbm directly sends
commands; neither is an identical replacement for the legacy request.
LiveDisplay separately expects panel0-hbm/brightness. Do not redirect
Android paths or add permissions until the real display device name,
request/commit timing, ABI and notification have been validated.
The two target Android branches and the previous read-only Raphael
interface comparison remain unchanged. No fingerprint vendor binary,
TEE interface, panel selection or runtime display function was tested.

### Inactive Lenovo FOD request/commit handshake

The pinned Lenovo common fingerprint service writes 1/0 to the display
hbm attribute from onFingerDown/onFingerUp and polls fod_ui before
calling the Goodix extension. The legacy dsi-staging dsi_display.c
hbm store only records is_dimlayer_hbm_enabled; the legacy SDE CRTC
and connector consume that request in the dim-layer/commit path.
Do not treat this write as a direct sunlight-HBM or FOD command.

Opt in only the two disabled Zippo panel profiles with
lenovo,zippo-fod-require-request. Their hbm attribute now reads/writes
the per-panel request (including staging before panel enable), and
the write-only fod_hbm attribute also stages rather than bypasses it.
Expose sunlight_hbm separately on the opt-in display; leave hbm and
fod_hbm behavior unchanged on other panels. Existing attribute modes
are not widened. The CRTC needs both a pressed FOD plane and the
request to construct the dim layer. The connector rechecks the
request under the panel lock before sending FOD HBM, so release
between atomic check and kickoff withdraws illumination. The panel
setter also rejects unrequested activation. Clear the request on
panel disable; fod_ui remains the successful-transition notification.
No forced atomic commits or asynchronous DSI transfers are added.
A request which arrives after atomic check or a release while no
commit occurs needs the next commit (or panel off), as in the
legacy choreography; exact Android timing remains untested.

The legacy hbm leaf semantics are now staged, but there is still no
verified runtime sysfs device path. The current primary display node
is disabled and unbound. Do not equate this with a working Goodix HAL
or a port of LiveDisplay panel0-hbm/brightness. DAC/SELinux access,
commit ordering, the visible dim layer and Goodix NIT notification
latency require device and full Android validation. No Android path,
HAL, permission, default panel or power-provider changes are made.
Both target Android branches and the previous read-only Raphael
interface comparison remain unchanged.

### Inactive Goodix fingerprint platform resources

The pinned Zippo overlay includes lenovo-sm8150-overlay/common/
lenovo-heart-goodixfp.dtsi. Despite its filename it is directly included
by Zippo. It describes a platform goodix,fingerprint node, PM8150 L17
supply, TLMM 118 IRQ and TLMM 119 reset. The pinned source
drivers/input/fingerprint/goodixfp/gf_spi.h selects USE_PLATFORM_BUS,
not USE_SPI_BUS or AP_CONTROL_CLK. gf_spi.c requests a rising-edge IRQ;
platform.c drives reset low then high, with 3 ms delays on open, and
waits 12 ms after enabling the fingerprint supply. Translate the reset
to the active-low GPIO descriptor; use the two pin states from Lenovo
(2 mA, reset pull-up, IRQ bias disabled). No AP SPI client is added. QUP5 SPI overlaps reset GPIO119 and touch
GPIO122; QUP5 I2C also overlaps touch GPIO122. Both remain disabled.

The pinned sm8150-regulator.dtsi gives L17A limits of 2856000–3008000 uV
and an old 2856000 uV initial setting. The 6.12 PM8150 PLDO table
supports those limits (1504000 + n * 8000 uV) and uses the
vdd-l13-l16-l17 input group. The Lenovo source does not establish that
input for Zippo. Keep L17A itself and its parent RPMh group disabled;
do not copy a boot vote, legacy mode threshold (1 uA vs 10000 uA in
6.12), or load request. The legacy gf_spi.c also attempts a vdd_io
3.1 V factory power vote, but the inspected Zippo overlay does not
supply that reference. Do not add a dummy or assumed second supply.

The new buildable Goodix platform resource driver opts in only the
Zippo-specific compatible. It requires the real regulator, active-low
GPIO and rising-edge IRQ mapping, and starts runtime-suspended with
no regulator enable, reset pulse or requested/wake IRQ. Its runtime
resume/suspend callbacks prepare the eventual control path: assert
reset, enable the rail once, wait for the observed 12 ms settle and
3 ms reset delays, release reset; assert reset and drop the vote on
suspend. Restore reset on failed disable while runtime PM remains
active, and register devres cleanup for unbind. Asserting reset before
power and holding it through stabilization is a conservative adaptation,
not a measured hardware sequence. No driver consumer starts the sensor.

The legacy userspace ABI uses /dev/goodix_fp, GF_IOC commands, and
private netlink protocol 25 for IRQ/blank notifications. Its netlink
callback copies 100 bytes without checking actual message length and
the send path initializes only one byte of a 32-byte payload. The old
probe, IRQ, regulator and notifier lifetimes are not suitable for a
blind port. This stage does not create a char device, netlink socket,
input events, wake source, sensor data or fake TEE results. The actual
Goodix event transport, HAL ABI and power/IRQ lifetime require a
separate port. No permission, Android, supplier activation or hardware
changes. DTB CI enforces the disabled node, rail, pins and absence of
unverified supply/wake/SPI properties; Image CI requires the driver.

### Inactive Goodix control ABI and authenticated IRQ notifications

At the same pinned Lenovo kernel revision, goodixfp/gf_spi.h defines
GF_IOC commands 0–14 with magic 'g', protocol 25, event byte 1 (IRQ)
and 2/3 (display blank/unblank). gf_spi.c enables IRQ on first open,
resets on open, and has no AP clock control in USE_PLATFORM_BUS.
The public Lenovo common fingerprint service runs as system, uses the
vendor HAL and has existing gx_fpd_device and netlink_socket policy.
The actual proprietary HAL binary and socket registration ordering
have not been inspected or executed. No Android policy is changed.

The disabled Zippo platform driver now prepares /dev/goodix_fp
(dynamic misc minor, root-only default mode) and a private init_net
protocol 25 endpoint if the device ever probes. Request the IRQ with
IRQF_NO_AUTOEN and IRQF_ONESHOT; never arm it or power the sensor at
probe. An exclusive open takes one runtime PM reference, enables IRQ,
and records the owning thread group and effective UID. The fixed-width
IOCTL subset handles INIT, EXIT, reset, IRQ enable/disable, repeated
power control, legacy AP-clock no-ops and chip metadata ingestion;
compat_ptr_ioctl uses identical fixed-width layouts for 32-bit callers.
Unknown commands return ENOTTY; firmware info, input/navigation, sleep
and REMOVE return EOPNOTSUPP instead of inventing a TEE response.
EXIT disarms IRQ and clears the subscriber; close/unbind disables IRQ
before dropping the PM vote. Suspend failure restores reset and
allows retry; a failed explicit power-off restores its PM reference.
A failed close drops its reference and logs the error; cleanup attempts
to remove a remaining supply vote on unbind. Existing open files retain
only a kref-owned object after unbind, and operations return ENODEV.

Netlink registration validates the message framing and trusts neither
header pid nor payload. The target af_netlink input callback executes
synchronously in the sending task; require the live opener thread-group
identity and effective UID, nonzero kernel-assigned portid, unicast
and init_net. Hold the actual registered sender socket; clear it on
that socket's release, session exit, close or unbind. Add a small
generic nonblocking netlink_unicast_peer wrapper which preserves the
existing lookup/filter/flow-control path but refuses a reused portid
whose looked-up socket differs from the held socket. The IRQ worker
initializes all 32 payload bytes, with event 1 in the first byte; no
IRQ handler takes the control mutex (disable_irq synchronizes it).
Delivery is best-effort, with no fabricated IRQs or subscriber data.

No wake IRQ, display blank events, input injection, firmware/TEE
implementation, screen state or Android permission changes are added.
The single-owner process and strict registration framing are
conservative adaptations; full vendor ABI compatibility, security
policy, suspend/wake and hardware timing remain untested. The sensor,
L17A and regulator group remain disabled. Image CI compiles and
executes a host fixed-width ABI assertion test, checks NET/COMPAT and
the built-in driver, and rebuilds the kernel. Kbuild CI also compiles
the companion and Netlink objects directly. No flashable boot image.

### Inactive Synaptics DSX/RMI4 board integration

The current official Lenovo kernel lineage-24.0 is still
5ec6f5cefe75eb3983a8413cb63a2718f64f4c20. Zippo's direct overlay
lenovo-sm8150-overlay/zippo/lenovo-zippo.dtsi declares DSX at SE17
I2C address 0x20 alongside FT3518 at 0x38. DSX's active-low attention
interrupt is encoded as 0x2008; the legacy synaptics_dsx_i2c.c actually
reads these flags from synaptics,irq-gpio and the core passes them to
request_threaded_irq. The old simple GPIO translation returns the
raw second cell; the old interrupt.h defines 0x8 as IRQF_TRIGGER_LOW
and 0x2000 as IRQF_ONESHOT. The separate synaptics,irq-flags = 2
property is not read by this parser. Use IRQ_TYPE_LEVEL_LOW, leaving
IRQF_ONESHOT to the RMI4 core. Electrical behavior still needs checking.

DSX maps bus vdd to L14A and analog avdd to L9C, the same supply
pair as the inactive FT3518 candidate but with a different enable
sequence. The old get_reg() voltage and load requests are compiled
out. enable_reg() enables the bus first, then analog, then waits
200 ms. set_gpio() pulses reset low for 20 ms and waits 200 ms
after release. The generic 6.12 regulator_bulk_enable() enables
rails asynchronously and rmi_i2c.c does not drive reset-gpios.
Scope a sequential two-supply enable and physical reset path to the
new Lenovo Zippo compatible. Require real supplies and active-low
reset, perform no voltage/load overrides, and unwind independent
votes in reverse order after unregistering the RMI transport. Assert
reset on teardown; this is a conservative adaptation, not a measured
off sequence. Preserve the existing RMI software reset and 200 ms
delay. Other RMI I2C clients retain their original code path.

The pinned DSX core compiles out the normal suspend power-off and
resume power-on/reset blocks. For the Zippo compatible, keep its
regulator votes during both system and runtime suspend and ask the
RMI core to sleep/wake functions without IRQ wake. On failed suspend,
attempt to restore the core/IRQ state and report the failure. No
hardware gesture or firmware update support is added. Pin sleep
mux and RMI configuration retention have not been tested.

The disabled board candidate uses the same source-described active pin state
as FT3518 (sm8150-pinctrl.dtsi ts_active), with F11 and F12 sensor-type
overrides for direct touchscreen input. Only whichever RMI function
is enumerated by the actual chip will be used. Both I2C candidates,
the SE17 bus, wrapper, GPI DMA and provider groups stay disabled.
Never enable both clients: they share reset and IRQ. DTB CI checks
both candidates, rail identities, IRQ, delay values and no wakeup
property; Kbuild compiles the transport and Image checks its config.

Official LineageOS device heads remain e641870ae711cc18 and
ad80a6f5272d843c; target Android heads remain a9d0a04 and 55dd233.
Common init/init.lenovo.rc and sepolicy/vendor/genfs_contexts still
use /devices/virtual/touch/tp_dev gesture attributes, not the RMI
input device. A normal multitouch input port does not implement these
attributes, secure touch or firmware/diagnostic tooling. No Android
path or policy changes are justified until the actual interfaces
are available. The previously compared Raphael display HAL remains
at 0a3987cd7ed6173a; no new interface diff relevant to this package.
Panel pairing, fitted controller, rail input topology, interrupt
polarity, firmware identification, gesture and suspend behavior
remain unverified. No board activation or boot image.

### Inactive legacy audio transport

Pinned official Lenovo kernel 5ec6f5cefe75eb3983a8413cb63a2718f64f4c20:
the zippo sm8150-audio-overlay.dtsi enables WCD934x (Tavil) and
disables WCD9360; the common overlay supplies the analog microphone,
bias and QUAT MI2S topology. techpack/audio/config/lenovo/zippo.conf
selects TFA9874 without the Raphael/Davi board flags. The old
sm8150auto.conf selects APRv2 RPMSG, SSR, notifier, PDR and ADSP loader.
The old msm-audio-lpass.dtsi declares qcom,msm-audio-apr with
qcom,subsys-name = apr_adsp and qcom,adsp-loader with qcom,adsp-state = 0.
The existing 6.12 shared legacy transport maps the upstream GLINK
lpass label to adsp and matches apr_audio_svc.

Build only APRv2/RPMSG, SSR/notifier and ADSP loader for Zippo,
with a separate configuration/header and no Raphael board flags.
Require existing remoteproc/subsystem compatibility and exclude the
mainline APR driver. Do not select PDR (service locator not ported),
QDSP6 PCM/ION, machine card, codecs or amplifier yet. Keep both
legacy platform nodes and the ADSP remoteproc disabled. The APR
platform probe is required before registering its RPMSG driver.
Fix a legacy apr_tal_open bug: wait_event_timeout returns a positive
remaining duration on success, which must not be interpreted as
an error after installing the callback. Channel lifetime and SSR
behavior still need runtime validation.

The Lenovo SLIM controller at 0x171c0000 and BAM at 0x17184000 use
legacy discovery of the message pipe indices from live registers.
The target already selects the NGD and BAM drivers; do not guess
pipe indices. The disabled provider preparation is described below. Audio ION/SMMU stream 0x1b21,
WCD934x S4A/BOB rails, cpe_9340 firmware and TFA9874 sequencing need
separate verified translations. No additional regulator vote or
firmware request is enabled.

Official device/common heads e641870ae711cc18/ad80a6f5272d843c:
common init/init.target.rc lists the legacy audio module stack;
common.mk selects audio 6.0 and soundtrigger 2.3. Lenovo proprietary
file lists and TheMuppets vendor makefile metadata identify the
prebuilt audio.primary.msmnile, mono.cnt, tfa98xx.cnt, and ACDB data.
No vendor blobs were read. The target Android heads a9d0a04/55dd233
are unchanged. Raphael audio HAL 7841978f044a9ef4 and ST HAL
3ba82fdbf88862bd show extern declaration fixes for -fno-common;
there is no confirmed analogous linker error in the Lenovo package,
so no HAL change is justified. No Raphael hardware data imported.

CI checks the inactive DT nodes and builds the isolated transport
with Kbuild and the full Image. No ALSA card, audio routing,
sound trigger, hardware activation or boot image is claimed.
Local checks: GNU make evaluated the Zippo profile to only dsp/ and
ipc/, resolving the six expected objects; the Raphael profile retained
its existing four directories. The extracted APR open routine passed
mock tests for invalid parameters, timeout, successful positive waits
and an existing handle. All three workflow YAML files and Bash run
blocks parsed successfully. Full ARM64 compilation/link is CI-only.

### Inactive audio SLIMbus NGD / BAM integration

The official Lenovo kernel remains 5ec6f5cefe75eb3983a8413cb63a2718f64f4c20.
sm8150.dtsi describes the audio NGD (cell-index 1) at 0x171c0000
and its BAM at 0x17184000, each with a 0x2c000 register range and
GIC SPI 163/164 respectively. The old slim-msm-ngd.c requests a
high-level NGD IRQ, assigns EE 1, and invokes msm_slim_sps_init()
with remote=true. slim-msm.c sets SPS_BAM_MGR_DEVICE_REMOTE and
SPS_BAM_MGR_MULTI_EE and skips security configuration in this case.
The old SPS sps_bam.c requests a high-level BAM IRQ when resource
confirmation is not requested; the SLIM BAM setup does not request
that mode. The shared 6.12 BAM binding lists SM8150 under v1.7.4
with v1.7.0 fallback; this layout still needs confirmation for the
actual audio BAM. Preserve remote ownership, no global reset or
invented local clock.

slim-msm-ngd.c uses NGD_BASE(cell-index, ver) + NGD_STATUS (0x4).
For index 1 and nonzero version this offset is 0x1000 + 0x4;
a zero version uses 0x800 instead. The old slim-msm.c decodes
RX message queue pipe = (status & 0x3fc) >> 2 and TX = RX + 1.
qcom,apps-ch-pipes = 0x780000 describes data ports, not a fixed
pair of message pipes. Do not copy the example static pipes from
the 6.12 binding or any other board. The new SM8150-only compatible
requires qcom,slim-bam (no static dmas); its NGD version-zero and
all-ones register readings are rejected and pipe 31 is reserved by
the target BAM global IRQ bit. Decode the pair once per DMA setup
after the QMI audio power response. Request actual channel numbers
through the OF DMA provider's xlate function under the registration
lock; the BAM provider validates the channel index against its
registered count. No mapping via dynamically allocated Linux channel
IDs. Legacy static dmas clients retain their original selection.

Allocate RX and TX resources before submitting the RX queue. On a
failed TX allocation or RX queue submission, unwind the completed
allocations and do not enable message queues. Check descriptor
submission results and remove the timed-out TX completion pointer
before returning. Add the BAM virt-dma synchronization callback
for terminate_sync. The dynamic profile propagates power-up errors
instead of registering an unusable controller; when a previously
registered instance fails the capability handshake, quiesce its
queues and retain DMA buffers for teardown rather than freeing them
under registered clients. Static client runtime-resume semantics
remain as before. Complete DMA ownership, late callbacks, worker/SSR
lifetime and recovery are not verified on hardware.

Both controller nodes and the NGD child remain disabled, as do
the ADSP and legacy APR platform nodes. The old SPS reads its
BAM pipe count and revision from live registers; the target remote
BAM driver requires num-channels and qcom,num-ees when there is no
local clock. Do not invent these values or a clock; the incomplete
BAM description intentionally cannot probe until this is resolved.
The old IOMMU child lists SID/mask 0x1b46/0x8, 0x1b4d/0x2,
0x1b50/0x1 and qcom,iommu-s1-bypass; these are not an established
6.12 DMA mapping, so no iommus or identity translation is selected.
No codec client, firmware request, rail voltage or amplifier
activation. Device/common and target Android heads remain unchanged
(e641870/ad80a6f, a9d0a04/55dd233); no additional vendor or HAL
change is needed for this inactive transport step.

Local host GCC mocks exercised all 256 encoded pipe values, static
channel selection, RX/TX allocation and RX submission failures,
and OF DMA spec translation (missing node/provider, rejected
channel, error propagation, success and lock balance). YAML and
Bash syntax and the new binding's conditional selection passed
standalone validation; full dt-schema, ARM64 build/link and actual
DTB compile are not locally available. CI explicitly compiles NGD,
OF DMA and BAM objects, checks the Image built-in objects, and checks
the disabled DT resources, dynamic phandle and absence of guessed
pipe indices, IOMMU configuration or BAM count/clock parameters.
No boot image or hardware enable.

### Inactive Tavil codec endpoints and legacy SLIMbus bridge

Official Lenovo kernel 5ec6f5cefe75eb3983a8413cb63a2718f64f4c20:
sm8150-audio-overlay.dtsi defines the Tavil PGD elemental address
00 01 50 02 17 02 and its IFD 00 00 50 02 17 02. Zippo's overlay
enables Tavil and disables Pahu. Translate the former addresses into
the upstream SLIMbus enumeration tuple (manufacturer 0x217, product
0x250, device index 1 or 0, instance 0). The target's existing
technical bridge translates the downstream SLIMbus API into upstream
NGD operations; the downstream core expects "tavil-slim-pgd" and
"tavil-slim-ifd". Do not select upstream MFD_WCD934X in parallel
(the same SLIM addresses would compete). Build only the two bridge
objects under ZIPPO_AUDIO_SLIM_COMPAT; not the BTFM, machine, WCD
codec core, SoundWire or DSP drivers. The old Raphael build selection
is unchanged. Limit the Zippo bridge to explicit available Tavil
endpoints, with a separate IFD marker. The generic SLIMbus DT child
walker previously ignored status; use available children only.
Put the bridge-owned PGD's name, OF reference and allocation in
its device release callback, not immediately after put_device;
the caller-owned IFD retains its existing ownership. This does
not resolve all legacy bridge worker/SSR lifetime questions.

The official common audio overlay changes the microphone routing
and removes WSA routing parameters; no machine-card or amplifier
changes here. The old Tavil node requests the following supplies
(all static while codec is powered):

| Legacy consumer | Supply | Exact voltage request | Load |
| --- | --- | --- | --- |
| cdc-vdd-buck | S4A | 1800000 uV | 650000 uA |
| cdc-buck-sido | S4A | 1800000 uV | 500000 uA |
| cdc-vdd-tx-h | S4A | 1800000 uV | 25000 uA |
| cdc-vdd-rx-h | S4A | 1800000 uV | 25000 uA |
| cdc-vddpx-1 | S4A | 1800000 uV | 10000 uA |
| cdc-vdd-3v3 | BOB | 3300000 uV | 16800 uA |

Reference the existing disabled fixed S4A provider and disabled
PM8150L BOB group, not fabricated individual rails. The five S4A
requests share a regulator; do not activate or assume the combined
load, and do not alter the existing provider constraints. S4A is a
firmware-maintained stub in Lenovo's sm8150-regulator.dtsi. BOB
ownership/input and the safe sequencing of both need hardware
verification. The static supply metadata is not an active vote.

The same official audio overlay gives GPIO123 for WCD IRQ and
GPIO143 for reset, with the original active/sleep pin states in
sm8150-pinctrl.dtsi (GPIO123 input/pull-down/2mA, reset active
high/8mA/pull-down, reset sleep low/2mA/no bias). Keep the original
legacy GPIO descriptor flag zero; the target reset pinctrl driver
uses physical output states. The target WCD IRQ driver requests
high-level parent interrupts. Preserve the 32 child IRQ numbers,
1-cell legacy interrupt controller, clock source 1 using RPMH
LN_BB_CLK2, and 9.6 MHz internal MCLK, 1.8 V mic biases, 4.8 MHz
DMIC and 600 kHz MAD clock metadata. The reset, IRQ and clock
provider nodes, PGD, IFD, SLIM controller and provider groups remain
disabled. No pin selection, clock vote or firmware call has been
enabled. No SPI, CPE, codec GPIO outputs or amplifier nodes yet.

Official device/common and target Android heads remain
e641870/ad80a6f and a9d0a04/55dd233; the earlier vendor audio
inventory still applies. No vendor blobs or Raphael hardware
descriptions used. The existing bridge is only a technical
compatibility layer; full Tavil codec/machine and HAL operation
has not been established. Next isolate the WCD codec core
dependencies and check DSP/ASoC linkage before enabling it.

Local GCC mock checked the Zippo endpoint gate (PGD and IFD
acceptance, disabled/missing node, wrong name, address, instance,
index or absent marker rejection). GNU make confirmed isolated
bridge objects even with SoundWire/pinctrl flags set, transport-only
and original Raphael directory selection. YAML, Bash syntax and
standalone legacy/mainline binding conditional checks passed.
Full kernel and real DTB compilation remain CI-only; dt-schema
and on-device testing are unavailable. No boot image.

### Inactive QDSP6 service and calibration interfaces

The pinned Lenovo kernel 5ec6f5cefe75eb3983a8413cb63a2718f64f4c20
selects SND_SOC_MSM_QDSP6V2_INTF in sm8150auto.conf. Its
msm-audio-lpass.dtsi places qcom,msm-audio-ion beneath the APR node,
with qcom,smmu-enabled, version 2 and apps_smmu stream 0x1b21,
mask 0. The target APR populates its children after ADSP readiness.
Preserve that topology and the two-cell stream specifier; the
target apps_smmu has #iommu-cells = 2. Both nodes remain disabled,
as do the ADSP, NGD, codec and supply groups. This is not a
verified runtime IOMMU attachment or firmware handshake.

ZIPPO_AUDIO_QDSP6 builds the 15 existing legacy DSP service objects
(ADM, AFE, ASM, voice, core, LSM, RTAC/calibration, event and memory
helpers) through the independent Zippo config/header. It requires the
existing ION compatibility layer, ARM SMMU and secure-buffer helper.
No legacy DSP compressed-codec subdirectory, ASoC frontend or
machine objects, WCD codec, optional timer, Dolby/DTS processing,
PDR, amplifier or Raphael/Davi board flags are selected. The
existing Raphael profile is untouched.

The legacy Q6 init routine otherwise registers msm_audio_cal,
msm_rtac and debug/uevent interfaces even with no working DSP.
For this built-in Zippo profile, skip the entire Q6 initialization
unless the machine is lenovo,zippo and an available APR node has
an available audio ION child. This is an activation gate, not a
runtime probe/SSR synchronization mechanism. Do not enable either
node until the complete card and transport lifetimes are reviewed.
For Zippo's ION probe, reject non-SMMU/identity domains and require
a 32-bit DMA mask, since the legacy wire address places SID bits
above the 32-bit IOVA. Reject missing/invalid two-cell SID metadata
rather than defaulting to zero, and balance the parsed OF reference.
The existing ION buffer mapping, SG contiguity, mmap/cache handling,
failed Q6 init unwind and ADSP restart lifetimes still require
review before any hardware activation. No DMA mapping is made by
this inactive configuration.

Local checks evaluated the Q6 make selection (exactly 15 service
objects, no PCM/card/codecs), old transport-only and Raphael
profiles, and all 128 availability/compatible permutations in a
host C mock of the Zippo init gate with balanced OF references.
All workflow YAML and Bash blocks parsed. CI compiles all 15
objects via Kbuild and full Image and checks the disabled ION
child and exact SMMU reference in the actual DTB. Full kernel and
DTB compile/link are CI-only; no hardware testing or flash image.
Official device/common and Android fork heads are unchanged
(e641870/ad80a6f, a9d0a04/55dd233); no Android/vendor changes.

### Inactive legacy WCD934x Tavil core and ASoC component

Official Lenovo kernel 5ec6f5cefe75eb3983a8413cb63a2718f64f4c20:
lenovo-sm8150-overlay/zippo/sm8150-audio-overlay.dtsi disables
wcd9360_cdc (Pahu) and enables wcd934x_cdc (Tavil). The original
sm8150auto.conf selects the WCD9XXX core, WCD934x and its MBHC/ADC,
DSD, external clock and MSM codec pinctrl support. The existing
6.12 legacy codec code is the technical implementation, not a
source of Lenovo hardware parameters. ZIPPO_AUDIO_TAVIL requires
the already-tested QDSP6 and SLIMbus profiles, I2C/regmap (shared
core compile dependency), clock/GPIO, MFD and ALSA hwdep. Explicitly
exclude upstream WCD934x/WCD9335 and MBHC/Class-H, which have
conflicting ownership or symbol names. The downstream flags are
local to techpack/audio, not global upstream codec selections.

Select only the codec subdirectory in ASoC for Zippo: the 12 core
objects (including the shared WCD9335 register definitions), eight
common/resource/clock/calibration/DSP-manager objects, two MBHC
objects and four Tavil component objects. Also build audio_slimslave
in the existing gated Q6 initialization. No PCM frontends, machine
card, legacy WCD9335 component, WSA, TFA9874, SoundWire controller,
WCD GPIO provider, SPI/CPE or Raphael/Davi board flags selected.
The common DSP manager/control code is linked as a dependency,
not a new DSP-manager DT device or firmware activation.

For Zippo, register only the downstream Tavil SLIMbus driver and
limit its ID table to tavil-slim-pgd; none of the four legacy I2C
codec drivers register. The Zippo core init registers reset
pinctrl, IRQ controller and SLIM driver in order, and unwinds the
previous registrations on failure. Select the existing 6.12 real
hwdep calibration ABI (including compat ioctl), rather than the
fallback that reports success without creating a device. No hwdep
is instantiated without a future ALSA card/component probe. There
is no change to Raphael's build profile, driver registration or
hwdep behavior.

All Tavil nodes, SLIMbus/ADSP controllers and regulators remain
disabled exactly as in the preceding DTB; no new board values,
firmware calls, voltage/load changes or pin/clock enables. Codec
GPIO/pin routing, SPI/CPE firmware interfaces, SoundWire, shared
supply sequencing, child-device work/SSR lifetime, MBHC behavior
and PCM/mixer routing still need review and actual hardware
testing. Do not equate built-in codec support with functioning
sound or a safe activation sequence.

Local GNU make evaluation produced 26 codec objects plus the
existing QDSP6 group with audio_slimslave, no machine/PCM or
amplifier, and unchanged transport-only and Raphael selections.
The extracted core init passed host C tests for success and all
three registration failures with reverse unwind. Workflow YAML
and Bash checks passed. CI verifies the built-in objects, excludes
unrelated groups and recompiles the existing inactive DTB; only
CI performs the real ARM64 compile/link. Official device/common
and Android fork heads remain e641870/ad80a6f and a9d0a04/55dd233.
No vendor blobs, Android changes, hardware testing or flash image.

### Tavil MBHC generic build repair

On 782268f07a1b6056064dc5cc80f7f9bfa065f1e1, DTB #52 passed
(52976515521); Kbuild #32 (52976515415) and Image #38 (52976515403)
both failed in wcd-mbhc-v2.c. The first Clang error was an undeclared
err label at line 2136, followed by top-level syntax errors from
line 2172 onward. The closing brace of the Xiaomi-only else block
in wcd_mbhc_start() was outside CONFIG_MACH_XIAOMI_SM8150. Move the
#endif below that brace; do not enable Xiaomi flags to bypass the
generic build. The pinned Lenovo source at 5ec6f5cefe75eb398
also uses a normal non-Xiaomi USB-C adapter path.

Host preprocessing of the extracted complete function reproduced
the premature function closure in the old generic branch; the
fixed generic branch differs only by removal of that extra brace
and has a balanced body. The Xiaomi preprocessed output is
byte-identical before and after the change. The previous build
logs show the compiler reached all Tavil object sources in Kbuild;
neither failed build reached a successful final link. This repair
requires new ARM64 Kbuild/Image CI; no new driver selection,
hardware activation, DT changes, Android changes or boot image.

### Inactive legacy ASoC PCM platform and logical frontends

The generic MBHC fix c8f59bb0e04218864c7f5618e548062445634019
passed Image #39 (52981185443), Kbuild #33 (52981185441) and DTB
#53 (52981185466). The pinned official Lenovo kernel
5ec6f5cefe75eb3983a8413cb63a2718f64f4c20 selects QDSP6V2, hostless
PCM, MSM stub and QTI PP in techpack/audio/config/sm8150auto.conf.
Its arch/arm64/boot/dts/qcom/msm-audio-lpass.dtsi defines the
logical PCM, routing, voice, compressed, loopback and stub endpoints.
The common and Zippo sm8150-audio-overlay.dtsi files do not override
these logical nodes. Copy 17 matching logical devices and their
properties (PCM IDs 0/1/2, regular/ultra latency, low-latency
loopback and destroy-cvd) with explicit disabled status. Do not copy
the separate unmatched msm-compr-dsp node or any physical DAI
backend, GPIO, clock, supply or amplifier mapping.

ZIPPO_AUDIO_PCM requires the built-in Tavil profile and ALSA SoC
and selects ALSA compressed support. Build exactly the 21 existing
legacy platform source objects including QTI PP, plus the existing
stub codec. Scope the SM8150 C flag to the ASoC platform objects
for the FE/routing definitions; do not export the SM8150 machine
Kbuild flag. No machine, amplifier, SoundWire, Dolby/DTS or optional
routing hwdep processing is selected. Raphael selection is unchanged.
The stub codec advertises capabilities, not a physical audio output.

Routing initialization registers calibration and AFE callbacks even
before a platform probe. Reuse the Q6 APR/ION availability gate and
require an available routing node before running Zippo's platform
initialization. With the current DTB this skips the entire platform
init. This is not a Q6 runtime-readiness or error-unwind mechanism;
the inherited active init sequence, calibration callbacks, SSR,
PCM memory and routing lifetimes must be validated before enabling
the nodes, together with the actual board backends and machine card.
No new physical hardware is enabled.

Local make evaluation selected exactly 21 platform objects and the
stub codec; Tavil-only omits the platform and the Raphael ASoC
selection is unchanged. Host C mock tests exercised 24 combinations
of Q6 availability and routing-node presence/status with balanced
references. All three workflow YAML and Bash blocks parsed. CI
checks the 21 individual objects, stub codec, excluded machine and
optional processing objects, and all 17 inactive logical DT nodes.
Only CI performs the actual ARM64 compile/link and DTB verification.
Android fork heads remain a9d0a04/55dd233; no Android or vendor blob
changes, hardware test or flash image.

### PCM-only LPASS clock-vote link repair

At 7dd2871f9143894b745d0a78a090c19c9fc95eab, DTB
(52989109392) and Kbuild (52989109427) succeeded. Image
(52989109331) compiled the sources but lld failed during the
.tmp_vmlinux1 link: three references from msm_dai_q6_tdm_prepare()
and msm_dai_q6_tdm_shutdown() to msm_lpass_audio_hw_vote_req().

The target's msm-common.c provides that newer helper using
snd_soc_card_get_drvdata() as struct msm_asoc_mach_data, a machine
clock and a vote count. The isolated Zippo PCM profile deliberately
does not include msm-common.o or a machine driver. The pinned Lenovo
5ec6f5cefe75eb3983a8413cb63a2718f64f4c20 msm-dai-q6-v2.c
has no such fractional LPASS vote in TDM prepare or shutdown. This
does not establish that the newer machine-owned clock is present
or dispensable on Zippo. Do not select the machine object, guess a
clock, or provide a successful no-op vote.

For CONFIG_ZIPPO_AUDIO_PCM only, reject the inherited fractional
TDM path that requires this vote with EOPNOTSUPP before AFE clock,
paired RX, group or port start. Do not issue release calls for a
vote the profile cannot acquire; exclude their unused declaration
and shutdown locals. Other sample-rate paths and the non-Zippo
source behavior are unchanged. This restriction is a conservative
bring-up decision, not a conclusion that Lenovo hardware lacks
fractional TDM support. Kbuild checks the actual object for the
absence of the unresolved machine symbol and excluded machine
objects before the full Image link; Image independently asserts it.
No audio DT node, regulator, physical route, Android tree or
hardware state is changed. Host preprocessing of the complete TDM prepare and shutdown bodies
is byte-identical for non-Zippo, and Zippo has no vote references.
Extracted C mocks pass twelve fractional-rate/capture/playback
rejections with no AFE operation, two ordinary 48 kHz paths and the
inherited non-TDM path. Workflow YAML and Bash blocks parse.
Full ARM64 link and active audio validation remain pending.

### Inactive Tavil Q6 backends and directional QUAT MI2S

The PCM link repair bd93a88f0aaea662deb8bd40ed70b6369c9b6ce9
passed DTB (52998185207), Kbuild (52998185168) and Image
(52998185174). The pinned official Lenovo sm8150-audio.dtsi Tavil
card lists 51 asoc-cpu phandles/names. Select only its 26 non-USB
qcom,msm-dai-q6-dev children from msm-audio-lpass.dtsi: 16 SLIMbus
ports, four AFE PCM/proxy DAIs, four voice record/music DAIs and
two proxy ports. Their numeric IDs agree with the 6.12 driver's
msm_dai_q6_dev_probe and DSP headers, including slim-dev-id 0
for SB7 TX/SB8 TX. No unreferenced SB9/BT/FM, USB, display,
AUXPCM or TDM devices, clock, GPIO or supply properties are added.
The parent and each child are explicitly disabled.

lenovo-zippo-sm8150-v2.dts includes lenovo-sm8150/common/
msm-audio-lpass.dtsi, which overrides dai_mi2s3 to RX mask 2
(SD1), TX mask 1 (SD0), contrary to the generic 1/2.
The 6.12 target has one qcom,msm-dai-q6-mi2s node per direction
and uses qcom,msm-mi2s-lines plus MSM_QUAT_MI2S_RX/TX IDs 6/7.
Translate the two masks to those split disabled children, not
legacy ID 3 or a combined rx/tx property. Target validation
selects direction from the child device name; RX/TX are explicit.
The Lenovo common card overlay references QUAT clock pins 137/138
and data pins 139/140 in its active/sleep states. Translate the
official sm8150-pinctrl.dtsi settings (qua_mi2s 8 mA no pull,
clock output-high; sleep gpio 2 mA pull-down input). Combine
the identical SD0/SD1 pin states only; the states have no
consumer, default pinctrl or clock provider. Do not apply a
state from either DAI. Later machine-card ownership must
coordinate the two directions and shared clocks.

For ZIPPO_AUDIO_PCM, the split MI2S DAI removal uses the actual
interface's AFE port ID via msm_mi2s_get_port_id (QUAT RX/TX
0x1006/0x1007) rather than the inherited generic MI2S_RX/TX
port IDs, and the MI2S container depopulates its children on
remove. Non-Zippo behavior is unchanged. This is not a full
active teardown or SSR rework. DTB CI enforces the exact 26 Q6
and two MI2S children, absence of physical resource properties,
disabled state and the four pin states. Host preprocessor comparison of the non-Zippo remove functions
is byte-identical; extracted C mocks pass inactive, RX, TX,
wrong-direction, AFE error and parent depopulation cases. The new
DTB shell assertions pass against a parsed-source mock and reject
four deliberately mutated ID, mask, status and drive-strength values.
Actual DTB compilation and ARM64 build are CI-only. No active machine
card, amplifier, Type-C accessory path, regulator or Android change.

### Inactive Tavil card metadata and component mappings

The Q6/MI2S backend patch 8a26dbf0f1d7fb78c2654ec67ab1ac0e47a03b5f
passed DTB (53025383117), Kbuild (53025383336) and Image
(53025383104). At the pinned Lenovo kernel
5ec6f5cefe75eb3983a8413cb63a2718f64f4c20, sm8150-audio.dtsi places
sound-tavil under audio_apr with model sm8150-tavil-snd-card.
Stage that disabled child under the existing disabled APR, with
12 of its 13 platform mappings (exclude the unmatched msm-compr-dsp)
and the 28 CPU mappings for the already-staged Q6 and QUAT MI2S
endpoints. Preserve each name/phandle pair and ordering within the
selected Q6 subset; translate combined Lenovo MI2S.3 into the target
msm-dai-q6-mi2s.6/.7 RX/TX names used by msm_sm8150_dailink.h.
No new CPU/PCM provider, USB, display, AUXPCM, TDM or BT route.

The effective lenovo-zippo-sm8150-mtp-overlay.dts includes
sm8150-mtp-audio-overlay.dtsi (which includes sm8150-audio-overlay.dtsi)
and the Lenovo common/Zippo audio overlays. From these preserve the
stub codec phandle/name, 9.6 MHz Tavil MCLK metadata, five MI2S master
flags and nine clock/microphone DAPM route pairs (AMIC2/BIAS2 headset,
AMIC4/BIAS4 ANC-left, AMIC1/BIAS1 handset). The target codec/machine
widget definitions contain those names. The Tavil component is an MFD
platform child registered as tavil_codec, not the SLIM PGD's OF
component; keep its name-based match and omit a fabricated phandle.
Do not set qcom,wcd-codec-absent or pretend the stub replaces Tavil.
Omit the four amplifier-related routing pairs, external display codec,
MBHC thresholds/GPIO, FSA4480 handle, WSA properties and the generic
optional link-selection flags. No new pin or electrical parameter:
the two existing QUAT active/sleep states are now referenced solely
by the disabled card under the exact Lenovo pinctrl names, without a
default state. No pin selection, clock or regulator vote is made.

The existing generic sm8150 machine driver is still excluded from
ZIPPO_AUDIO_PCM. Its array assembly includes unsupported links and
its pinctrl parser requires TDM states even for MI2S; do not enable
it or add invented TDM states to make probe succeed. Next isolate
a Zippo link profile (including name-only FE/codec matches) and its
mandatory dependencies; ensure mapping and shared pin/clock lifetimes
are safe before any card registration. This partial DT description is
not sufficient for probing the existing full machine driver or for
working audio. The CI retains the no-machine-object checks and adds
a separate actual-DTB check of all 41 positional mappings, exact NUL-
terminated routes, referenced pin states and card property whitelist.
Local source checks confirm the selected Lenovo mappings and target
link names, and that no pre-existing node property changes. Workflow
YAML and Bash parse; the new shell check passes a source-derived fdtget
mock and rejects seven mutations (swapped CPU phandles, changed platform
name, enabled endpoint/card, extra Type-C property, changed routing
string boundary and wrong pinctrl state). Real DTB and ARM64 build/link
remain CI-only; local dtc/fdtget are not installed.
Android fork heads remain a9d0a04/55dd233. No Android changes, vendor
blobs, hardware activation, hardware tests or flash image.

### Independent initial Tavil machine-link profile

The disabled card mapping patch 494ca5228a93b8471a5f083e832d3191f15e0dbd
passed DTB (53033578622), Kbuild (53033578596) and Image
(53033578573). The pinned official Lenovo kernel
5ec6f5cefe75eb3983a8413cb63a2718f64f4c20, techpack/audio/asoc/sm8150.c
(msm_common_dai_links and msm_tavil_be_dai_links), defines the initial
regular multimedia FEs SM8150 Media1/Media2, MultiMedia1/2, PCM DSP 0
with the ordinary DPCM dummy codec, and SLIMBUS_0_RX/TX with Q6 port
IDs 0x4000/0x4001, msm-pcm-routing and real Tavil tavil_rx1/tavil_tx1.
The target routing header, FE and Q6 driver, and Tavil codec expose
these names and IDs. Keep their playback/capture flags, FE trigger
order, no-PCM BE flags and the direct Tavil link; do not inherit the
newer machine's unrelated dynamic-BE, external amplifier or stub
replacement paths. This is a conservative four-link starting subset,
not the full Lenovo card or a claim of HAL/ALSA numbering parity.

ZIPPO_AUDIO_MACHINE_LINKS builds only zippo-tavil-links.o alongside
the already-tested PCM profile. The constructor creates private
mutable ASoC links, component arrays and a copy of the BE operations
per device. Preserve the FE DAI and Tavil MFD codec name matching,
resolve the PCM/routing platforms and one-DAI Q6 ports through the
staged positional DT phandles, and validate unique required names,
parallel array lengths, compatible, Q6 parent, exact numeric IDs
and availability of every ancestor. An available Zippo Tavil card
under an available APR is mandatory; the current DTB fails that
gate. Reject the wcd-codec-absent fallback. Balance OF references
with devres actions and release the entire group on any failed
allocation, property validation or reference action. On success
the later card driver owns the devres lifetime and must unregister
before release. No static link or component is mutated.

The caller must supply real RX init/exit, BE parameter fixup and
SLIMbus hw_params/channel-map operations; none are implemented as
no-ops. The constructor invokes no callback or firmware operation,
registers no device or ALSA card, and has no initcall. It does not
test ASoC component registration, DSP readiness or active signal
routing. The generic sm8150, msm-common, machine_815x_init,
machine_dlkm and unrelated board drivers remain excluded. All DT
nodes, including the card, supply, UFS and USB groups, are unchanged.
QUAT MI2S, other SLIMbus/voice links, MBHC/Type-C, amplifiers,
clock/pinctrl ownership, codec initialization, DSP channel mapping
and active teardown/SSR still require review; next implement the
direct Tavil SLIM0 backend callbacks before considering registration.

Host C mocks of the actual constructor passed 35 cases: valid
independent per-device allocation, unavailable and wrong board/card/
parent/provider, malformed/missing/duplicate mappings, wrong IDs,
fallback and missing callback rejection, and injected failures at
each devres allocation/action step. All references and resources
balance on failures and release. GNU make selects only the extra
constructor for this option, omits it from PCM-only and Tavil-only,
and produces unchanged legacy SM8150 object selection. Workflow
YAML/Bash parse and diff checks pass. Kbuild and Image CI assert
the constructor object/symbol and absence of initcall, registration
or physical resource dependencies, in addition to the prior excluded
machine and DTB checks. Actual ARM64 compile/link remains CI-only.
Android fork heads remain a9d0a04/55dd233; no Android changes, vendor
blobs, hardware tests, flash or boot image.

### Fixed, inactive Tavil SLIMbus 0 backend operations

The independent link constructor at 288d325140603d24447bdb8b9fe08c33e412d619
passed DTB (53040026187), Kbuild (53040026214) and Image
(53040026185). The pinned official Lenovo sm8150.c
(5ec6f5cefe75eb3983a8413cb63a2718f64f4c20) sets both SLIM_RX_0
and SLIM_TX_0 to 48000 Hz, S16_LE and one channel, fixes BE
parameters in msm_be_hw_params_fixup and reads the codec DAI
channel map before setting the Q6 CPU DAI in msm_snd_hw_params.
Implement those operations in the separate zippo-tavil-slim0.o
under the existing ZIPPO_AUDIO_MACHINE_LINKS option. Both BEs now
use the immutable local operations; the constructor still requires
real card-specific RX init and exit callbacks and invokes neither.

Check one CPU and codec DAI, the expected routing link ID, matching
Q6 port ID and codec driver DAI name, and the stream direction.
Fix the rate and channel intervals (including interval flags)
and format mask to the Lenovo initial values; there are no mixer
overrides yet. Allocate full-size TX16/RX8 map buffers according to
the Lenovo Tavil full map, query the real codec DAI and propagate
its error. Require exactly one DAPM-selected channel in the
correct direction, not a guessed slot or a truncated multichannel
list: the target Tavil hw_params consumes the whole selected list.
RX accepts 144-151. Restrict ordinary TX1 to 128-139 based on
the target wcd934x.c port definitions and tavil_set_decimator_rate
(ports 12 and 14-15 unsupported, port 13 reserved for MAD by
Lenovo msm_audrx_init/tavil_set_channel_map). This conservative
restriction is not new board routing evidence. Only a valid
mono map reaches the real Q6 DAI set_channel_map, whose error is
returned unchanged. No firmware, clock, GPIO, regulator or
card-registration callback is added.

Do not call the legacy codec set_channel_map as card RX init yet.
wcd9xxx_init_slimslave currently changes channel counts and frees
devm-owned RX/TX arrays (TX can be an interior pointer) on partial
claim failure, then can return success; Tavil ignores the return
and adds the MAD list entry without checking successful initialization.
The compatibility slim_query_ch/slim_dealloc_ch ownership and
codec removal paths also need transactional claim/unwind review.
Next fix this lifetime and error handling before implementing the
full Lenovo RX init, AFE codec/slave config, MCLK/DAPM, ADSP readiness,
SSR and teardown. No card registration or DT enablement is safe yet.

Host tests of the new C backend against mock ASoC APIs passed
136 assertions (both directions, fixed masks/intervals, selected
slot forwarding, invalid runtime/DAI/stream/parameters, empty,
oversize, wrong-direction and reserved-slot maps, and propagated
get/set errors). GNU make selection, YAML/Bash and patch whitespace
checks passed. Kbuild and Image CI verify both objects and their
cross-references, real ASoC get/set map symbols, and absence of
registration, initcall and direct physical-resource dependencies.
Actual ARM64 compilation/linking is CI-only. No DTS, Android,
vendor blob, hardware activation, hardware tests, flash or boot
image changes.

### Transactional Zippo Tavil SLIMbus channel claims

The fixed SLIM0 backend operations at
5436e7cbd7ca9f678216b0b160c5e9dc17f73e51 passed Image #45
(53053984479), Kbuild #39 (53053984366) and DTB #59 (53053984491).
The legacy wcd9xxx_init_slimslave reduced the array capacities,
freed component-owned storage on partial failure (TX is an interior
pointer), leaked claims, and could return success. Tavil also
ignored failures and appended the MAD list entry without checking
the claim result. Keep the Zippo RX/TX capacities separate from
the claim bitmaps. Require the complete map, valid pointers,
unique byte-sized channel numbers across RX and TX and no prior
claims. Record only successful port/query pairs; unwind in reverse
order, preserve the original error and leave the arrays owned by
the component. Retain any failed rollback claim bits for teardown.
Initialize list heads at component probe; serialize map creation
with codec_mutex and only append the reserved TX13 MAD entry after
success. No new channel assignments are introduced.

In the Zippo-only SLIM compatibility profile, each claimed channel
now has a downstream device owner. Reject duplicate claims,
foreign releases, unclaimed/foreign/duplicate group members, and
redefining a live group. Connect and disconnect only owned channels
(the connect port must have the PGD logical address). Removing a
group clears its connections, definition and group metadata but
preserves the individual claims. Deallocating a grouped channel
returns EBUSY; component teardown removes its group then releases
the claim. Release stray groups/claims before the downstream device
is destroyed or unbound or when its driver probe fails, outside
dslim_lock. Fix the Zippo RX/TX schedule error exits so a failed
definition cannot remove an unrelated old group and failed register
writes after definition release the newly defined group.

Release the codec claims before its devm channel storage is freed.
For Zippo, remove the component before destroying its private
mutexes, and remove child devices before releasing the PGD supplies
or IFD; wcd9xxx_device_exit owns IFD removal. The old Raphael code
paths and driver selection are retained. The channel table remains
global and conservatively rejects collisions across devices; only
the single identified Zippo Tavil PGD is supported. This does not
prove bus-stream shutdown: rslim_stream_stop still ignores upstream
disable/unprepare failures, and synchronization with active DAPM,
remote device removal, SSR work and IRQ lifetimes must be reviewed.
Never enable the card, APR, SLIMbus, regulators or codec based on
this software-only change.

The new host regression test scripts/zippo/test_slim_claims.py
compiles the actual claim/group routines with mocked APIs. All 48
injected port/query failure points over the full 8 RX/16 TX map
passed with unchanged capacity, pointer ownership, list state and
no leaked claims. It also checks duplicate/out-of-range/wrong-size
maps, an already-owned channel, repeated initialization, foreign
claims/group/connect/disconnect/release, group removal, teardown
and retry. The stream activation/stop are mocked; this is not
hardware testing. Kbuild and Image CI execute the host regression
and compile/link their usual ARM64 targets. YAML and Bash parse
checks passed. DTB, Android forks (a9d0a04/55dd233), vendor blobs,
physical topology, firmware, hardware activation and boot/flash
images are unchanged.

### Reset-scoped AFE configuration and strict CORE readiness

Transactional Tavil channel claims at
665ab68ee2bbd774d47f2bf6a56442bb3d328d11 passed Image #46
(53111073087), Kbuild #40 (53111073081) and DTB #60 (53111073070).
The pinned Lenovo sm8150.c (5ec6f5cefe75eb3983a8413cb63a2718f64f4c20)
msm_afe_set_config / msm_adsp_power_up_config / msm_audrx_init
sends the codec registers, register-page assignment, SLIMbus
slave configuration (including CDC_REG_CFG_INIT in the AFE
dispatcher) and AANC version. The original code can ignore page
or power-up errors; do not inherit that behavior. The target
Tavil exposes those four payloads via tavil_get_afe_config.
The future RX init must supply the actual codec payloads and own
their lifetime, not synthesize register data or configure MAD,
amplifier or per-port parameters at this stage.

For the Zippo QDSP6 profile, serialize config submission and keep
an IRQ-safe configuration epoch. CORE and AFE APR RESET_EVENTS
both invalidate the whole local mask and reject submissions until
their reset callbacks end; nested callbacks remain counted.
Explicit clear operations invalidate in-flight submissions too.
The AFE configuration path cannot run until its init completed,
including calibration allocation. Validate enum/pointer inputs;
only successful sends in the same epoch publish flags. The older
Raphael send dispatch and success accounting remain unchanged.

Add the typed zippo_afe_apply_tavil_config API under the existing
ZIPPO_AUDIO_MACHINE_LINKS option. Require all four payloads and
the CORE readiness reply, send in the Lenovo order and publish
all four local bits plus the batch-valid flag atomically only
after success. Any failed batch is locally invalid and a retry
must resend all four, not pretend the DSP rolled back. A single
config update cannot assert complete batch validity. Require the
valid batch before starting either SLIM0 AFE port through
__afe_port_start; explicit clear_tavil_config clears all four.
No caller is registered yet and the disabled DT is unchanged.

CORE GET_STATE previously accepted any nonzero state and used a
shared response flag also signalled by unrelated commands. On
Zippo, accept exactly ADSP_MODULES_READY_AVS_STATE (5), existing
target constant; separate the state-query token/reply from other
commands, ignore stale/duplicate/unmatched replies, and invalidate
the pending request and wake it on CORE reset. Do not query
uninitialized CORE synchronization objects; publish the init gate
before synchronous platform probe can query, after successful cal
and kset setup, and clear it if driver registration fails. Actual
firmware echoing of the APR request token and state transitions
remain hardware-unverified.

The new host test scripts/zippo/test_afe_config.py compiles actual
AFE bookkeeping/config wrappers and CORE reply-state helpers
with mocked transport/locks. It passes 12 injected failures
(four each of send error, reset and explicit invalidation), reset
during readiness query, nested resets, invalid inputs, full retry,
individual updates, reset/exit invalidation, old or unrelated
CORE replies, duplicate reply, not-ready state and reset/timeout.
YAML/Bash checks passed. Both Image and Kbuild CI run the host
regression and assert the AFE batch symbols and CORE reset
cross-references. The actual ARM64 build/link remains CI-only.

This is local validity accounting, not an APR or firmware-wide
transaction. In-flight port start and reset may still race, and
APR handle lifetime, late AFE ACK matching, actual SLIMbus stream
shutdown, complete Q6 init unwind and ADSP SSR/card removal still
require review. A future real RX init must claim the verified
Tavil map, obtain the four actual payloads, apply the batch,
implement DAPM/MCLK, and synchronize SSR and teardown before
card registration or hardware activation. No DT changes, Android
changes (fork heads a9d0a04/55dd233), vendor blobs, hardware
testing, boot image or flashing.

### Inactive Tavil RX initialization and owned unwind

The reset-scoped AFE batch at f8c1eb7ed6c8f72c6266759998a4f904f69610a2
passed Image #47 (53117234897), Kbuild #41 (53117234925) and
DTB #61 (53117234942). Rechecked pinned Lenovo sm8150.c
(5ec6f5cefe75eb3983a8413cb63a2718f64f4c20), msm_audrx_init:
the full codec map is TX 128-143, RX 144-151. Use these exact slots,
including TX13 reserved for MAD, without enabling a MAD route.

Add zippo_tavil_rx_init and zippo_tavil_rx_exit under the existing
ZIPPO_AUDIO_MACHINE_LINKS option, in the real WCD934X component.
Reuse the SLIM0 runtime validation and require the actual Tavil
component driver, AIF1 playback DAI, successfully probed component,
matching parent core, SLIMbus transport and the identified PGD
address 00 01 50 02 17 02. Do not initialize a foreign component,
an existing map or a second RX owner. The new path and existing
Tavil set_channel_map DAI operation call the same locked codec
claim implementation; this avoids a check/claim race and does not
introduce a second SLIMbus allocation path. Serialize RX init,
exit, ordinary map entry and codec removal with a dedicated mutex.
Snapshot the codec's actual slave configuration under codec_mutex,
checking minor=1, TX offset=0, RX offset=16, enum LSW=0x02500100,
MSW=0x0217. Obtain the actual register, page and AANC payload
pointers through tavil_get_afe_config; no fabricated AFE payload.
Hold no codec_mutex across the synchronous reset-scoped AFE batch.

Track the initiating runtime and reject duplicate initialization.
An error before new claims must not release an existing map or
clear another owner's AFE state. On claim failure with residual
owned bits, retry release; on AFE error or immediate invalidation,
clear the batch's local validity and unwind the acquired map.
Return the original failure even if cleanup fails. Keep failed
release bits owned for retry or component removal. A foreign or
repeated exit cannot release someone else's channels. Component
removal closes the RX gate and attempts owned cleanup before its
existing general claim teardown. This is not a DSP transaction or
proof of physical stream shutdown; failed remote deallocation and
reset races remain hardware-unverified.

The host regression scripts/zippo/test_tavil_rx.py compiles actual
runtime validation, shared codec claim function, DAI map callback
and RX init/exit/cleanup with mocked bus/DSP APIs. It covers the
exact full map and borrowed/copied payloads, wrong provider/DAI/
address/component, unready codec, missing payload, conflicting
existing map, claim rollback including residual bits, AFE failure,
immediate reset invalidation, retry, duplicate init/foreign exit,
failed release retry and no APR under codec_mutex. Local host
regression and workflow YAML/Bash checks passed. Both ARM64
workflows run the new host test and verify the real callback,
SLIM0 direction and AFE/claim symbol dependencies. Actual ARM64
build/link remains CI-only.

The callbacks are deliberately not installed by the constructor.
A future card must compose them with proper DAPM/MCLK and other
board-specific lifecycle steps, preserve the ASoC runtime and
component lifetime, and quiesce active streams and SSR before
exit. No automatic ADSP SSR reapply, card registration, DT status
change, new routing, clock, GPIO or regulator activation is added.
APR ACK/handle lifetime and hardware stream shutdown still need
review. Android fork HEADs remain a9d0a04/55dd233; no Android
changes, vendor blobs, hardware tests, boot image or flashing.

### Inactive Tavil DAPM graph and staged external MCLK votes

The owned Tavil RX/AFE setup at 75a6016ed9bf65a8b152e23858bac91e1c6c221b
passed Image #48 (53128864211), Kbuild #42 (53128864204) and
DTB #62 (53128864210). Rechecked pinned Lenovo sm8150.c
(5ec6f5cefe75eb3983a8413cb63a2718f64f4c20), msm_dapm_widgets_tavil,
wcd_audio_paths_tavil and msm_mclk{,_tx}_event, as well as the
effective lenovo-sm8150-overlay/common/sm8150-audio-overlay.dtsi
and Zippo's overlay selection. The target's disabled audio DTS
already stages nine exact route pairs and internal MCLK metadata
9600000. Do not equate that internal MCLK rate to the physical
LN_BB_CLK2 provider rate or add new clock/GPIO properties.

Add zippo_tavil_prepare_dapm under ZIPPO_AUDIO_MACHINE_LINKS.
It requires the owned RX/AFE batch, uninstantiated ASoC card,
actual codec context (no name prefix), identified machine/card,
exact staged DT route strings and the matching 9.6 MHz codec
rate. Check all existing endpoints and supply types in the
codec's DAPM context; do not resolve missing endpoints on other
components. Prepare two event-driven supplies (MCLK and MCLK TX),
three verified microphone endpoints and thirteen routes, including
the four MCLK TX -> MIC BIAS dependencies from Lenovo's machine
code. Linux 6.12 snd_soc_dapm_add_path rejects non-supply ->
supply routes, unlike the legacy graph used by Lenovo. Translate
the three MIC BIAS <- external Mic pairs to direct AMIC <-
external Mic signal paths on the same AMIC1/2/4 pins, retaining
the exact AMIC <- MIC BIAS dependencies. Preserve the staged
legacy DT strings as evidence; do not parse them a second time
as literal ASoC routes. No amplifier, additional endpoint,
suspend policy, mixer control, MAD/VI frontend or pin selection
is introduced.

Use the actual external-clock, power, SVS, master-bias and
resource-manager clock operations of the Tavil MCLK sequence.
The old Tavil helper can leave SVS/power references on external
clock failure and does not check all resource-manager returns.
For the new DAPM supplies only, record the five acquired stages
per supply and unwind in reverse order. A failed stage never
drops its prerequisite references; a failed rollback retains
its owned stages for retry and reports the original error.
Hold the existing BG_CLK lock across each clock sequence and
zippo_rx_lock across the owner's local bookkeeping, but do not
hold zippo_rx_lock while creating DAPM widgets/routes. Reject
duplicate acquisition, invalid AFE readiness and optional TX
internal RCO mode; POST_PMD releases the acquired external
vote even after a mode change or AFE invalidation. Do not
change the other legacy codec clock paths. The resource manager
and power/SVS helpers still ignore some actual register I/O
errors; this is reference/error accounting, not an electrical
or firmware transaction.

Graph preparation is bind-only and not called by the link
constructor. If ASoC partially adds widgets/routes and returns
an error, the caller must abort the complete card bind, unwind RX
and free the component graph, not retry it in place. Do not
call snd_soc_dapm_sync in this helper. RX exit closes the DAPM
gate and clears AFE validity; after streams and DAPM are
quiesced it retries any remaining clock references before
releasing channel claims. On failure it retains the RX owner
and map until retry or component removal. Component removal
still has a general fallback teardown and cannot guarantee
physical clock/stream shutdown on persistent errors; rebind
is rejected if votes remain. ADSP SSR reapply, shared resource
manager register-error and lifetime review, existing codec DAPM
registration error handling, ASoC error propagation during actual
DAPM sequencing, and card-level bind/unbind remain
necessary before registration or hardware activation.

Extend scripts/zippo/test_tavil_rx.py with actual graph validation,
routing and clock helper code compiled against mocked host APIs.
It checks missing/wrong endpoints, invalid DT metadata, partial
graph failure and no in-place retry, direct signal path translation
against the 6.12 supply rule, duplicate/foreign preparation, four
injected acquisition failures, rollback failure, independent RX/TX
votes and release after mode/AFE changes, retained prerequisites
during three release failures and retry of owned cleanup. Both host
RX and DAPM/clock tests pass. Workflow YAML/Bash and patch whitespace
checks passed; both ARM64 workflows verify the DAPM entry point and
real ASoC/resource-manager dependencies. ARM64 compile/link remains
CI-only. Android fork HEADs remain a9d0a04/55dd233. No Android changes,
vendor blobs, DT changes, card driver, hardware testing, boot image or
flashing.

### Inactive, generation-scoped APR-only Tavil recovery

The staged DAPM/MCLK graph at a0465b006be4128c14bb9951a7e0ffb89c803549
passed Image #49 (53139633864), Kbuild #43 (53139633845) and
DTB #63 (53139633851). Rechecked pinned Lenovo sm8150.c
(5ec6f5cefe75eb3983a8413cb63a2718f64f4c20): the old card notifier
clears a subset of AFE configuration on DOWN and queues a global
codec pointer for UP. Do not copy its unchecked replay or lifetime
assumptions into the new card.

Add capture/reapply/validity helpers for an AFE recovery epoch.
Capture requires a live, non-resetting AFE and an invalid Tavil
batch. The same ordered four-payload/CORE readiness transaction
accepts a recovery ticket only under its submission/epoch lock;
stale and duplicate requests fail without clearing a newer valid
configuration. An initial Tavil apply supersedes old tickets.
A failed replay stays invalid, and retry is allowed only within
the same generation. Reset, explicit clear and normal apply
invalidate older tickets. This is local validity accounting, not
an atomic firmware transaction or a new APR notifier.

Add the inactive process-context zippo_tavil_recover_afe callback
for the original instantiated RX runtime only. Require a live
component, prepared graph, owned batch, no active codec streams
or MCLK votes, exact PGD and IFD enum addresses and unchanged
logical addresses, all 24 original codec port/channel/handle
entries, full claim bits, and exact inactive SLIM compatibility
ownership (no extra owned channels, definitions, connections or
groups). Check both cached upstream logical addresses without
enumerating or sending bus traffic. Replay the actual register,
page, slave and AANC payloads; do not claim new channels or hold
codec_mutex across synchronous APR. Check the same epoch again
after the batch. The caller must quiesce streams/DAPM, keep the
runtime, component and bus devices alive and cancel pending work
before teardown; the cached SLIM checks are not a physical bus
health guarantee.

A real codec/SLIMbus DOWN permanently fences this component bind
and invalidates its owned AFE batch, without taking the RX mutex
from the legacy reset callback. Reject subsequent new RX/DAPM
power-up and replay even if legacy post-reset reports UP; only
fresh component probe can clear the fence. Physical reset
recovery needs its own validated rebind/state reconstruction and
is intentionally not attempted. Initial RX also checks the fence
around AFE submission; existing APR handle/ACK lifetime and
in-flight port/register/stream shutdown races are not solved.
Do not mark a card online, restart streams, or register an
SSR notifier/worker yet.

Expanded actual-source host regressions pass: AFE stale/duplicate
tickets, retry and invalidation during replay; SLIM cached address
and missing/foreign/extra/active claims; Tavil uninstantiated or
foreign runtime, active component/clock, corrupt maps, stale
addresses, retry, reset and permanent physical-loss fence.
Both ARM64 workflows run these tests and check the new entry
points and required dependencies. Local YAML/Bash and patch
whitespace checks passed; ARM64 build/link remains CI-only.
Next: validate suitable SSR event source, card lifetime and
quiescence, followed by separate physical reset/rebind handling.
No card registration, DT status changes, Android changes,
vendor blobs, hardware tests, boot image or flashing.

### APR transport event and retirement fences for inactive recovery

The generation-scoped Tavil recovery at
189b03bd955115bd94653bdb6a1d517bc4251dad passed Image #50
(53146970662), Kbuild #44 (53146970674) and DTB #64 (53146970676).
The Zippo transport config builds APRv2/RPMSG, SSR and the
legacy audio_notifier, but not PDR or SND_EVENT. In the actual
6.12 SM8150 PAS driver, the ADSP SSR name is lpass; the audio
compatibility shim maps adsp to lpass. Existing SSR callbacks
deliver legacy DOWN on AFTER_SHUTDOWN and UP on AFTER_POWERUP.
The APR ADSP DOWN path dispatches service reset callbacks
synchronously under per-service mutexes; each apr_reset queues
a separate asynchronous deregistration. Therefore an AFE epoch
captured between callbacks or immediately on UP was not enough.

Under ZIPPO_AUDIO_MACHINE_LINKS, fence the AFE state at the
existing raw ADSP BEFORE_SHUTDOWN callback, again before APR
DOWN dispatch, and at APR removal. Use the existing ADSP UP
path only, after APR sets its loaded state; do not infer UP
from the loader, a modem event, or a new RPMSG endpoint. The
ADSP apr_audio_svc RPMSG probe/remove publish a separate cached
channel gate. Loss invalidates the batch and closes ADSP UP;
a new channel alone cannot reopen it. The next reported ADSP
UP plus a channel are necessary, not proof of AVS readiness.

Track queued ADSP APR reset deregistrations from before their
allocation through return from apr_deregister. While any are
pending, deny config submission, validity and ticket capture
under the same AFE spinlock; invalidate tickets at work begin.
A missing queue, allocation failure, or failed deregistration
permanently fences this boot rather than pretending retirement
succeeded on a subsequent UP. The worker does not call the
card and neither notification path waits for the worker or
takes the AFE submit mutex. The existing per-service reset
depth, epoch checks and real CORE readiness query still apply.
Non-Zippo and non-machine-link profiles retain the prior
bookkeeping; modem notifications and retirement do not change
this ADSP gate. This is intentionally conservative: loss of
an endpoint without a following UP, or a persistent failed
retirement, requires investigation rather than automatic replay.

Expanded scripts/zippo/test_afe_config.py compiles the actual
AFE bookkeeping, APR UP/DOWN and reset-work integration,
ADSP RPMSG probe/remove and raw ADSP notifier callback against
host mocks. Test initial gates in either order, modem isolation,
early DOWN before dispatch, inter-service gap, UP with pending
workers, channel loss/reprobe without UP, stale tickets,
missing workqueue/allocation/deregistration failures and retry
after successful retirement. Local source regression, workflow
YAML/Bash and patch whitespace checks passed. Both ARM64
workflows verify the actual APR, RPMSG and raw notifier symbol
dependencies. ARM64 compile/link remains CI-only.

The gates do not establish physical channel health, guarantee
complete service deregistration or solve late ACK/handle
lifetime and concurrent APR/RPMSG removal. No new notifier
registration, card pointer, card recovery worker, online
notification or stream restart. A future card still needs
lifetime-safe work cancellation, quiescence and separate
physical codec reset/rebind handling. No card registration,
DT changes, Android changes, vendor blobs, hardware tests,
boot image or flashing.

### Composed Tavil link init and card-wide idle recovery gate

The APR transport fences at 0ced8a3f4973bb9e118f02cfe84121c87a51f383
passed Image #51 (53164742187), Kbuild #45 (53164742201) and DTB #65
(53164742203). The push changed both ARM64 workflow files and
techpack/audio/**, so both filtered builds were expected; DTB is
unfiltered on this branch.

Rechecked Lenovo LineageOS sm8150.c at
5ec6f5cefe75eb3983a8413cb63a2718f64f4c20 (msm_audrx_init and
sm8150_notifier_service_cb). In the target 6.12 soc-core.c,
soc_init_pcm_runtime does not call link exit when link init itself
fails. Instead of leaving arbitrary RX callback selection to a future
caller, the inactive Zippo link constructor now installs a composed
RX init that claims the map/applies the AFE batch and prepares the
DAPM graph. If graph preparation fails, invoke owned RX exit and return
the original error so ASoC tears down the entire bind; do not retry
a partially added graph. Do not separately parse the legacy routes.
The constructor still does not register a card or enable resources.

Install an admission check on both Media FEs and SLIM0 BEs at startup,
hw_params, prepare and start/resume/pause-release trigger. The check uses
only instantiated-card state and the existing IRQ-safe AFE validity
query, not a synchronous DSP call. Reject new activity on invalid AFE;
never reject STOP, SUSPEND, PAUSE_PUSH or cleanup because of reset.
Do not claim these checks eliminate an in-flight reset race: the
underlying transport/AFE port start and individual PCM callbacks still
need lifetime and late ACK review. No automatic stream restart or XRUN
notification is implemented here.

Explicit APR-only replay now holds the 6.12 card DPCM mutex across
inspection and replay, before taking the existing RX/codec locks.
Check every runtime's active DAIs and pending playback powerdown, not
just the codec's active count: an open FE without a SLIM route must
also prevent replay. The existing codec MCLK, physical-loss and SLIM
claim checks remain mandatory. DPCM startup/close are serialized by
that same card mutex in soc-pcm.c. Caller still owns runtime, component,
card and bus lifetime, must exclude unbind and quiesce independent
DAPM activity before replay; the DPCM mutex does not replace lifetime
management. Next connect an event-driven worker with early cancellation
before graph/DAI teardown and define the userspace card state / active
stream shutdown policy. No card registration or DT enablement yet.

Read-only Android interface comparison: official Lenovo common
lineage-24.0 BoardConfigCommon.mk and common.mk retain audio/effect
HAL 6.0 and sound trigger 2.3; the authorized common fork has the same
audio-related build lines. Raphael audio HAL
lineage-23.2-caf-sm8150-raphael HEAD 7841978f044a9ef42d25ae986ae6e57e98e16f1a
fixes duplicate use_case_table/vendor_config_path definitions, and
893e3581d2dc68cd3e8fe2f3a90d4c2780821654 explicitly includes <mutex>
for Android 17 QPR2. These are HAL compiler/linker fixes, not Lenovo
routing, kernel SSR, or board evidence; no demonstrated need for a
Lenovo device-tree or kernel change from these diffs. The actual
lineage-24.0 Android build has not been run.

Extended actual-source host regressions pass for composed RX/DAPM
failure cleanup, duplicate owners, FE/BE admission and STOP while
offline, active FE with no SLIM path, pending pop_wait, and the original
clock/AFE/physical-reset cases. The separate AFE/CORE/APR transport
host regression also passes. Both ARM64 workflows retain the
registration and physical-resource dependency checks, explicitly
allowing only the read-only AFE gate dependency and checking the
new callback references. ARM64 compile/link remains CI-only.
No Android repository changes, DT changes, vendor blobs, physical
hardware activation/test, boot image or flashing.

### Inactive-card ADSP readiness worker and early unbind fence

The composed link init and stream admission at
06a9c09eaebfc4a37c7f98ddaba16914a17813d2 passed Image
(53176570085), Kbuild (53176570089) and DTB (53176570134).
All three were expected from the changed techpack/audio paths,
both filtered workflows and the unfiltered DTB workflow.

Rechecked Lenovo LineageOS sm8150.c
(5ec6f5cefe75eb3983a8413cb63a2718f64f4c20),
sm8150_notifier_service_cb and msm_adsp_power_up_config_work.
The old UP callback queues replay using a global platform/codec
pointer; it does not establish a safe 6.12 runtime lifetime.
Use the target's existing ADSP/APR and RPMSG events instead.
The AFE-side atomic notifier only emits a wakeup when the local AFE
gate is live, not resetting, ADSP UP, the channel present and every
reset retirement successful and finished, with the batch invalid.
Call listeners outside the AFE spinlock; the notification is not a
recovery ticket or proof of CORE readiness. No physical codec DOWN
event or explicit AFE clear directly queues replay.

The constructed link array owns a freezable delayed worker and
notifier. Register only after the actual RX map/AFE and DAPM graph
are ready, and unwind RX on registration failure. After registration,
check for an intervening invalidation. The worker uses the original
RX runtime, requires an instantiated D0 card, captures a fresh AFE
epoch and invokes the existing APR-only replay. DPCM and DAPM
mutexes serialize new PCM activity and graph power changes with
replay (DPCM -> DAPM -> RX -> codec); no active DAI, pending
playback powerdown, MCLK vote, stale SLIM map or physical loss may
be accepted. Readiness or idle failures get at most eight attempts
per wakeup (100 ms initial delay, 250 ms retry). A new readiness
event or an FE/BE close while invalid can replenish this budget;
offline, stale epoch or physical-loss results do not self-poll.
No stream is forcibly stopped, reopened, or restarted. An open
stream may prevent replay until userspace closes it; no online
state notification or XRUN policy is implemented yet.

The target 6.12 soc_cleanup_card_resources normally disconnects
the card and shuts DAPM down before link exit. Provide a
ZIPPO_AUDIO_MACHINE_LINKS-only optional pre_exit callback in the
existing snd_soc_dai_link Android KABI reserved slot, invoked on
initialized links before disconnect and graph shutdown. This
preserves the ARM64 field size/alignment; no general Android ABI
certification is implied. Close the per-link queue gate, unregister
the atomic observer (joins callbacks) and cancel_delayed_work_sync
before releasing the graph or owned RX resources. Ordinary link
exit repeats the stop check idempotently and also handles the
soc_init_pcm_runtime failure path before initialized is set.
ASoC client serialization owns bind/unbind; the worker never
acquires client_mutex or the card bind mutex. The future card
must use the original constructed links, not copy them. Keep
the worker inactive until the card is instantiated. Independent
physical codec/remove and APR ACK/handle lifetime hazards still
require separate review; no physical stream shutdown is proven.

Read-only comparison: Raphael Audio HAL remains
7841978f044a9ef42d25ae986ae6e57e98e16f1a; no repeat diff needed.
Raphael sound-trigger raphael-gcs HEAD
3ba82fdbf88862bdb813ffdbee9d32c57dfeb302 defines
dbg_trace_max_lab_reads once for -fno-common; its
f29b6c2aa550e7cedf623c4d2dd8ba333d08c70b removes raw KERNEL_OBJ/usr
include paths/dependencies in favor of generated UAPI header
libraries. The official Lenovo common lineage-24.0 and authorized
common branch remain ad80a6f5272d843ced8c4cd734b35e2ea3a28cac
and 55dd23350454df67b24af5e2e4d9f3759bd046e6, with the same
audio BoardConfig lines. Flag the ST HAL generated-header/library
dependency for the later full Android build; these specific Raphael
diffs do not establish that the Lenovo build has the same failure
or justify importing a foreign HAL/board patch.

Both actual-source host regressions pass, including readiness
notification only after final retirement, modem isolation,
notification removal, retry exhaustion, idle-after-close,
notifier init failure and queued/late work cancellation before
RX exit. YAML/Bash checks passed. Both ARM64 workflows check
the new notifier, epoch and cancellation dependencies and
retain the [no card registration/physical resource calls] guard;
Kbuild now also compiles soc-core.o. ARM64 compile/link remains
CI-only. No Android repository writes, vendor blobs, DT status
changes, new card registration, physical hardware tests, boot
image or flashing. Next: review safe userspace card state and
active-stream shutdown/late ACK behavior, then prepare a
registration path still gated by disabled Zippo DT.


### PCM ASM reset latch and process-context XRUN notification

The inactive-card recovery worker at
fecde0476ded4231853bd74ce8525004a25419a2 passed Image
(53182172206), Kbuild (53182172152) and DTB (53182172241).
The techpack/audio and workflow paths require all three checks.

Official Lenovo LineageOS kernel
5ec6f5cefe75eb3983a8413cb63a2718f64f4c20,
techpack/audio/asoc/msm-pcm-q6-v2.c RESET_EVENTS, advances the
hardware position by a period, credits read/write buffers and reports
period elapsed even though the ASM session was lost. The target's
q6asm_callback invokes the application callback with its per-session
spinlock held, then retires the APR handle and wakes its command waits.
Do not take the ALSA stream lock or run a stop trigger synchronously
from RESET_EVENTS. The new PCM latch preserves the actual position,
clears the running flag and pending EOS and wakes read/write/EOS
waiters using explicit reset predicates instead of fake buffer credits.
It stays invalid for that ASM client; only a newly allocated PCM
session can be used after recovery. Late data and RUN ACKs cannot
revive the latched client or resubmit mmap buffers.

Arm per-session work before issuing RUN, including reset before its ACK.
Initialize it before registering the ASM callback; a reset before
the first RUN never queues work on a partially opened runtime.
The worker uses snd_pcm_stop_xrun in process context for the running
substream (normal ALSA linked-stream semantics apply). The reset lock
serializes enqueue against close; close clears the published substream
and joins work before freeing buffers and the ASM client, outside
the platform data mutex. ALSA's release path unlinks/drops the stream
before invoking ASoC close. No automatic stream reopen/restart.
The PCM pointer reports XRUN; prepare, hw_params, mmap, copy and
restart reject already-reset clients, while STOP/SUSPEND/PAUSE_PUSH
succeed locally without sending EOS/PAUSE to a dead ASM session.
Close still releases the buffers, routing and client; it skips the
remote CLOSE if reset was observed. This is the standard ASM PCM
driver only, not a proof for compressed, noirq, voice, hostless,
or other PCM implementations.

The actual-source host test compiles the reset helpers, trigger,
prepare and pointer with mocked ASM/ALSA APIs. It checks early reset,
RUN and EOS races, sticky invalidation, deferred XRUN, unchanged
position, cleanup and duplicate/late reset after close. Source-order
checks cover callback suppression, wait predicates and close fences;
they are not real concurrency tests. Both ARM64 workflows run it
and check the XRUN/cancel dependencies of the PCM object.
No full ALSA/DPCM concurrency or physical SSR test is possible yet;
an already in-flight APR send can still race reset. q6asm allocation
and APR handle/ACK lifetime, ADM routing events and the remaining
stream variants need separate review before card activation.
No DT, board hardware, Android repositories, blobs, boot image or
flashing changes. Next inspect lower-layer ASM command/ACK retirement
and unmap path, then keep the proposed card registration disabled
until the remaining dependencies have been verified.

### ASM client publication and contiguous PCM buffer retirement

PCM reset commit e08f6ceb3f09a06d1d6704c1b771c9006d281dd6 passed
Image 53188195970, Kbuild 53188195888 and DTB 53188195875.
The existing Image and Kbuild filters cover techpack/audio and
scripts/zippo/test_pcm_reset.py. DTB runs on every branch push.

The LineageOS Lenovo sm8150 kernel at
5ec6f5cefe75eb3983a8413cb63a2718f64f4c20 registers both ASM APR
ports before initializing the command, time and memory wait queues.
The target also previously cleared reset after registration.
Initialize queues, port lists, locks and state before publishing
the session under the shared callback's per-session lock. Fail
allocation through the existing teardown if reset is observed
during registration or topology setup. Ignore further responses
on a reset client while allowing both ports to retire on RESET_EVENTS.

Contiguous unmap clears its previous success flag, checks reset
before sending and after waiting, and retires its local mapping
node on reset even when the shared APR port is already gone.
The caller already releases the DMA buffer on confirmed ASM reset.
The extended PCM host regression compiles the actual ASM allocation
and unmap functions with mock callbacks. Registration failure, reset
during registration or topology, stale success, reset before or
during unmap and normal completion passed alongside the PCM tests.

This change affects shared q6asm users. Remaining review includes
in-flight sends, shared mmap APR reference ownership across restart,
session ID reuse and late responses to a different client, and the
separate non-contiguous unmap path. The mock tests do not exercise
real IRQ concurrency. Card registration and DT remain unchanged.

### ASM region mapping and multi-buffer teardown

Commit 0c86c969c4f1f557539105a0ce831051d74183da passed Image
53192467480, Kbuild 53192467520 and DTB 53192467574. The existing
Image and Kbuild filters include techpack/audio and test_pcm_reset.py.
DTB is unfiltered for this branch.

The Lenovo LineageOS kernel at 5ec6f5cefe75eb3983a8413cb63a2718f64f4c20
uses the first buffer address and a shared completion flag in
q6asm_memory_unmap_regions. Clear the previous success indication
before issuing a region unmap. Observe session reset before submission
and when waking, including when the remote mapping port is gone.
Retire local mapping metadata on missing transport. A confirmed reset
still allows the caller to release DMA buffers. Missing transport
alone does not authorize DMA release.

Mapping now exits on reset or DSP error even without a returned
handle. Only publish period nodes on successful completion. The
contiguous free path also reinitializes the port list after unmap
because all period nodes share the first node's allocation.

The PCM host test compiles both region functions and contiguous
buffer free. It covers two-period teardown, failed map, timeout,
reset while mapping, reset before and during region unmap, stale
success and normal completion. Local runs passed with warnings as
errors and with ASan/UBSan (LeakSanitizer unavailable under ptrace).
These mocks cannot validate APR handle lifetime, real IRQ races or
reuse of session IDs. Shared mapping port ownership across DSP
restart remains open. No card registration or DT changes.

### Shared ASM mapping port ownership across reset

Commit 9f09053f715e75bdf92ef6f9e54b9ef91c7dade9 passed Image
53199848738, Kbuild 53199848690 and DTB 53199848693.
Both filtered builds cover techpack/audio and test_pcm_reset.py.
DTB runs on branch pushes.

The Lenovo LineageOS kernel at 5ec6f5cefe75eb3983a8413cb63a2718f64f4c20
and the previous port clear a global reference count on reset. An old
session closing after recovery could decrement the new count. APR
returns a shared service address, so comparing handles is insufficient.

Track the client owning each numbered session and separate calibration
and RTAC slots. Repeated acquisition of a slot by the same client is
idempotent. Calibration retains one registration until reset or exit.
Reset clears owners and advances the epoch. Check the epoch across
registration and RTAC unmap. Serialize register and last release with
a mutex. The reset callback under the APR service mutex takes only
the short spinlock for ownership updates. APR calls run outside it.
On ordinary last release, check the wildcard callback owner under the
APR service mutex and remove only that registration, preserving the
numbered port count. Generic apr_deregister callers retain their
existing behavior.

Host tests exercise actual ownership and APR release helpers with
registration failure, reset during registration, same-address reuse,
duplicate release, stale RTAC completion, a mismatched owner and
a still-active numbered port. PCM and ASM tests passed under ASan
and UBSan with leak detection disabled. AFE/CORE/APR tests passed.
Real callback concurrency, stale replies after session ID reuse,
numbered callback removal and in-flight APR sends still need review.
No card registration, DT or Android changes, boot image or flashing.

### Correlate numbered ASM memory replies across session reuse

Commit 0fc84b84a76427cabf4b859d57c6aab6062592ac passed Image
53259098849, Kbuild 53259098847 and DTB 53259098925. Both filtered
builds cover techpack/audio and test_pcm_reset.py. DTB runs on push.

In Lenovo LineageOS sm8150 kernel 5ec6f5cefe75eb3983a8413cb63a2718f64f4c20,
q6asm_add_mmaphdr sets the unused stream and buffer bytes to zero.
Reuse those bytes for a nonzero 16-bit sequence on numbered memory
requests. Keep the counter in the session slot across opens. Preserve
session and direction. The active client records the exact token and
operation under the same session lock used by the shared callback.
Only one numbered mapping transaction may be outstanding per client.
Retire the expectation on send failure, timeout, reset or completion.
A basic map success alone lacks the mapping handle. Wait for the
matching map response or a matching error. Require a full basic
status for unmap. The lock is released before APR send and wait.

The extended actual-source host test checks session reuse, byte carry,
wrap past zero, duplicate replies, missing payload, short status,
wrong command and a basic map ACK before the handle. PCM, ASM mapping
and ownership tests passed normally and with ASan/UBSan (leak detection
disabled). The sequence repeats after 65535 requests per session.
Firmware echo of both bytes still requires device verification.
This only correlates numbered memory operations on the shared port.
Session zero, topology commands, audio data notifications, numbered
port teardown and physical reset concurrency need independent checks.
No card registration, DT, Android, boot image or flashing changes.

### Numbered ASM callback teardown

Commit 9727f88a5ef498fda1b7cfe24887ab9428f980c1 passed Image
53263906195, Kbuild 53263906184 and DTB 53263906180. The existing
Image and Kbuild filters cover techpack/audio and test_pcm_reset.py.
DTB runs on branch pushes.

The Lenovo LineageOS kernel at 5ec6f5cefe75eb3983a8413cb63a2718f64f4c20
releases both session registrations by shared service handle. In
the target APR implementation this decremented counts but left
callback and private pointers reachable while other ports were open.

Mark registrations for ASM streams 1 and 2 as managed. Reject
overwriting a live managed slot. Clear only entries belonging to
the closing client under the service mutex. Numbered ASM delivery
runs inside an RCU read section and drops detached-port packets
instead of forwarding them to the shared mapping callback. Close
and partial registration unwind wait for a grace period outside
the service mutex before releasing the client. Keep the static
service address in apr2 for teardown even after reset clears apr.
During reset the service mutex serializes dispatch and detach.
APR queues one existing retirement worker per managed registration
after the callback. A later close cannot drop the same count again.
The internal apr_svc structure grows, so rebuild the audio stack
together. No binary module ABI compatibility claim is made.

The extended actual-source host test covers wrong owners, slot
reuse, partial registration, common registration failure, normal
close, sibling delivery, reset and duplicate teardown. PCM/ASM
tests passed with warnings as errors and ASan/UBSan with leak
detection disabled. AFE/CORE/APR regressions passed. Host mocks
check ordering and counts but cannot prove real RCU scheduling,
buffer lifetime before client close or firmware behavior. A late
wire packet received after a port has been reassigned still needs
command-specific matching. No card registration, DT changes,
Android writes, boot image or flashing.

### ASM buffer teardown and bounded PCM capture

Commit 812f2f019c642b97c896c6daa38fc4ea8c492317 passed Image
53294610785, Kbuild 53294610792 and DTB 53294610805. Both filtered
workflows cover techpack/audio and test_pcm_reset.py. DTB runs on push.

The Lenovo LineageOS kernel at 5ec6f5cefe75eb3983a8413cb63a2718f64f4c20
frees the contiguous array under cmd_lock. The target's numbered
callbacks instead hold the session spinlock through the application
callback. Publish initialized arrays and detach them under that same
spinlock. Clear both ring indices and count at detach. Keep cmd_lock
through mapping and pass the detached array to region unmap. APR waits
and DMA release stay outside the spinlock. Keep partially allocated
buffers private and unwind locally on allocation failure.

Reject truncated write completions and validate capture address,
offset and size before returning a synchronous buffer to the CPU.
For a short PCM capture with nonzero offset, pad only the requested
destination range up to one period. The previous DMA-side memset
could run past the end of the period by the offset. Reject invalid
capture indices and guard callback requeue against a detached array.

Actual-source PCM and ASM tests passed normally and with ASan/UBSan
(leak detection disabled). Added allocation failure, both free paths,
detach before unmap and DMA release, repeated close, invalid address
and range, short capture padding, guard bytes and copy fault tests.
Host mocks check ordering, not real IRQ concurrency. Callers must
still quiesce independent CPU users holding previously returned
pointers. Firmware packet reuse and real device behavior remain
unverified. No DT, card registration, Android, boot image or flashing
changes.

### Inactive Tavil card construction and CPU ring checks

Commit 7a88777fdc283b5564dcb2d47d8eccff9ed716bf passed Image
53298666633, Kbuild 53298666621 and DTB 53298666729. Changes under
techpack/audio and both workflow filters require all three checks.

The official LineageOS Lenovo sm8150-audio.dtsi at
5ec6f5cefe75eb3983a8413cb63a2718f64f4c20 and the disabled Zippo
sound-tavil node agree on qcom,sm8150-asoc-snd-tavil and
sm8150-tavil-snd-card. Prepare a device-managed snd_soc_card for
that single model only. Require available ancestors, retain all
existing machine and provider checks, keep the original four links
with their embedded recovery state, and unwind the complete devres
group on failure. RX bind still validates the 9.6 MHz clock and
routing and installs the translated graph. Do not duplicate routes.
No probe, registration, module init or DT enablement is added.
Both ARM64 workflows require the constructor and keep the existing
checks against card registration and physical resource calls.

Synchronize buffer publication and detach with the port mutex as
well as the numbered callback lock. Check the full CPU index before
selection, reject detached rings on release and DSP availability,
and check ring bounds, map presence and transfer lengths before
synchronous data submission. Reject reads without a matching mapping.
Keep debug access to buffer metadata inside the mutex. The async
write path no longer forms an unused synchronous buffer pointer.

Host tests exercised detached and out-of-range indices (including
256), valid acquire/release, model and availability rejection, link
failure, incomplete counts, original array identity and devres unwind.
PCM/ASM and Tavil tests passed normally and with ASan/UBSan (leak
detection disabled). YAML and shell syntax checks passed. Mocks
do not validate real device concurrency. CPU pointers already handed
to callers still require caller quiescence. APR sends can race reset.
Before registration verify provider readiness, unbind ordering and
ASoC card state reporting. No Android changes, boot image or flashing.
