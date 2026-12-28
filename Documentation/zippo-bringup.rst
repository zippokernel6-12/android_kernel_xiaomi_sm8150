Lenovo Z6 Pro (zippo) bring-up
==============================

Status: source audit only; not bootable or build validated.

Reference: LineageOS/android_kernel_lenovo_sm8150, lineage-24.0.
Paths below are relative to arch/arm64/boot/dts/qcom/.

* lenovo-zippo-sm8150-v2.dts (blob d85e8eee7295a049d9dff0ef1374505d32c76a70): base board-id 0,0.
* lenovo-zippo-sm8150-mtp-overlay.dts (blob afb904ff14bff0ac6c984df3248fd300f598bb2a): overlay board-id 8,0; SMD639 panel selected.
* lenovo-sm8150/common/sm8150.dtsi (blob db6fcdee8445a9e71853f850a91817e7ee638a5c): downstream reserved memory overrides.
* lenovo-sm8150-overlay/zippo/lenovo-zippo.dtsi (blob 6798115848e3a0e3879c793fb4c3f061c44d8efc): NFC disabled; SDHC2 enabled; FocalTech and Synaptics touchscreen nodes on SE17; STMVL53L1.

Reserved memory audit (downstream start / size, hexadecimal)
----------------------------------------------------------

* ADSP: 8be00000 / 1e00000
* MPSS: 8dc00000 / 9600000
* Venus: 97200000 / 500000
* SLPI: 97700000 / 1400000
* IPA firmware: 98b00000 / 10000
* IPA GSI: 98b10000 / 5000
* GPU: 98b15000 / 2000
* SPSS: 98c00000 / 100000
* CDSP: 98d00000 / 1400000
* QSEE shared pool: 9e400000 / 1400000
* CDSP secure: a4c00000 / 3c00000
* Pstore: aff00000 / 100000

These are source values, not a validated complete memory map. Check the
merged downstream DT and firmware reservations before enabling any device.
Do not reuse Raphael board IDs, firmware regions, GPIOs or battery profile.
Preserve Lenovo boot header v1 and partition sizes until verified otherwise.
First bring-up must avoid enabling storage writes, charger or unverified rails.
No KernelSU or optional ROM features are required for initial bring-up.
